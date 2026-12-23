import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient


class RollbackApiTests(unittest.TestCase):
    def test_restore_with_audit_and_repeat_rollback(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"STORAGE_DIR": folder}):
            from app.config import STORAGE_DIR
            from app.database import engine
            from app.main import app

            self.assertEqual(str(STORAGE_DIR), os.path.realpath(folder))
            try:
                with TestClient(app) as client:
                    self.check_history(client)
            finally:
                engine.dispose()

    def check_history(self, client):
        def post(url, payload=None):
            response = client.post(url, json=payload, headers={"X-Actor": "reviewer"})
            self.assertIn(response.status_code, (200, 201), response.text)
            return response.json()

        task = post("/api/tasks", {
            "title": "Изменить подпись", "source_message": "Обновить кнопку",
            "page": "index.html", "files": ["index.html"], "change": "Далее → Подробнее",
            "expected_result": "Новая подпись", "acceptance_checks": ["Ссылка прежняя"],
        })
        path = f"/api/tasks/{task['id']}"
        live = task["live_preview_url"]
        before = client.get(live).text
        after = before.replace("Далее", "Подробнее")
        post(path + "/confirm")
        review = post(path + "/run", {
            "mode": "manual", "manual_files": [{"path": "index.html", "content": after}],
        })
        attempt = review["attempts"][0]["id"]
        accepted = post(f"{path}/attempts/{attempt}/accept")
        original_hash = accepted["active_commit_hash"]
        self.assertEqual(client.get(live).text, after)
        rollback = path + "/rollback"
        undo = rollback + "/undo"
        self.assertEqual(client.post(undo + "/preview").status_code, 409)
        preview = post(rollback + "/preview")
        reverted = post(rollback + "/confirm", {"stage_id": preview["stage_id"]})
        self.assertEqual(reverted["status"], "rolled_back")
        revert_hash = reverted["rollback_commit_hash"]
        restore = post(undo + "/preview")
        self.assertEqual(restore["target_commit_hash"], revert_hash)
        self.assertEqual(client.get(restore["rollback_preview_url"]).text, after)
        self.assertEqual(client.get(live).text, before)
        self.assertEqual(client.post(undo + "/confirm", json={"stage_id": preview["stage_id"]}).status_code, 409)
        confirmation = {"stage_id": restore["stage_id"], "comment": "Вернуть правку"}
        # Simulate failure after Git committed, before the audit transaction completed.
        with patch("app.routers.tasks.log_audit", side_effect=RuntimeError("audit failure")):
            with self.assertRaisesRegex(RuntimeError, "audit failure"):
                post(undo + "/confirm", confirmation)
        restored = post(undo + "/confirm", confirmation)
        self.assertEqual(restored["status"], "accepted")
        self.assertEqual(restored["attempts"][0]["commit_hash"], original_hash)
        self.assertEqual(client.get(live).text, after)
        self.assertEqual(client.post(undo + "/confirm", json=confirmation).status_code, 409)
        restore_hash = restored["active_commit_hash"]
        self.assertEqual(len({original_hash, revert_hash, restore_hash}), 3)
        audit = client.get(path + "/audit").json()
        decisions = [entry for entry in audit if "commit_hash" in entry["details"]]
        self.assertEqual([entry["event_type"] for entry in decisions],
                         ["attempt_accepted", "task_rolled_back", "task_rollback_undone"])
        self.assertEqual([entry["details"]["commit_hash"] for entry in decisions],
                         [original_hash, revert_hash, restore_hash])
        self.assertEqual(decisions[1]["details"]["reverted_commit"], original_hash)
        self.assertEqual(decisions[2]["details"]["reverted_commit"], revert_hash)
        self.assertEqual(decisions[2]["details"]["comment"], "Вернуть правку")
        self.assertEqual(decisions[2]["actor"], "reviewer")
        journal = client.get("/api/projects/open-city/journal").json()
        self.assertEqual([row["label"] for row in journal], ["Принято", "Откачено", "Откат отменён"])
        self.assertEqual([row["commit_hash"] for row in journal], [original_hash, revert_hash, restore_hash])
        again = post(rollback + "/preview")
        self.assertEqual(again["target_commit_hash"], restore_hash)
        post(rollback + "/confirm", {"stage_id": again["stage_id"]})
        self.assertEqual(client.get(live).text, before)
