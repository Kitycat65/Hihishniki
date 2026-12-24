import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from test_site_archive import build_zip


class RollbackApiTests(unittest.TestCase):
    def test_task_workflows_for_seed_and_uploaded_projects(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"STORAGE_DIR": folder}):
            from app.config import STORAGE_DIR
            from app.database import engine
            from app.main import app

            self.assertEqual(str(STORAGE_DIR), os.path.realpath(folder))
            try:
                with TestClient(app) as client:
                    self.check_history(client)
                    self.check_uploaded_project(client)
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

    def check_uploaded_project(self, client):
        def mutate(url, payload=None):
            response = client.post(url, json=payload)
            self.assertIn(response.status_code, (200, 201), response.text)
            return response.json()

        slug = "imported-site"
        project_path = f"/api/projects/{slug}"
        asset = b'<svg xmlns="http://www.w3.org/2000/svg"/>'
        original = {"home.html": "<h1>Home before</h1>", "articles/news.html": "<h1>News before</h1>"}
        archive = build_zip([*(("example/" + path, content) for path, content in original.items()),
                             ("example/images/logo.svg", asset)])
        upload = "/api/projects/upload"
        legacy = build_zip([("park.html", "<h1>Парк</h1>")]).replace(b"park.html", "парк.html".encode("cp866"))
        payload = {"file": ("legacy.zip", legacy)}
        prompt = client.post(upload, data={"slug": slug}, files=payload)
        self.assertEqual(prompt.status_code, 409)
        self.assertEqual(prompt.json()["detail"]["cp866"], "парк.html")
        invalid = client.post(upload, data={"slug": slug, "legacy_encoding":"invalid"}, files=payload)
        self.assertEqual(invalid.status_code, 422)
        self.assertEqual(client.get(project_path).status_code, 404)
        bad = build_zip([("index.html", "<p>test</p>"), ("../outside.html", "unsafe")])
        rejected = client.post(upload, data={"slug": slug}, files={"file": ("bad.zip", bad)})
        self.assertEqual(rejected.status_code, 400, rejected.text)
        self.assertEqual(client.get(project_path).status_code, 404)
        response = client.post(upload, data={"slug": slug, "name": "Импорт"},
                               files={"file": ("site.zip", archive, "application/zip")})
        self.assertEqual(response.status_code, 201, response.text)
        project = response.json()
        self.assertEqual(project["files"], ["articles/news.html", "home.html", "images/logo.svg"])
        self.assertTrue(project["live_preview_url"].endswith("/articles/news.html"))
        conflict = client.post(upload, data={"slug": slug}, files={"file": ("site.zip", archive)})
        self.assertEqual(conflict.status_code, 409)

        live = f"/preview/live/{slug}/"
        self.assertEqual(client.get(live + "images/logo.svg").content, asset)
        self.assertEqual(client.get(live + "images/logo.svg").headers["content-security-policy"],
                         "sandbox; default-src 'none'")
        self.assertEqual(client.get(live + ".git/config").status_code, 404)
        log = client.get(project_path + "/git-log").json()
        self.assertEqual([(row["hash"], row["subject"]) for row in log],
                         [(project["head_commit"], "Initial site")])

        task = mutate("/api/tasks", {
            "project_id": project["id"], "source_message": "Update titles", "title": "Two pages",
            "page": "articles/news.html", "files": list(original),
            "change": "Change the titles", "expected_result": "Both pages updated",
            "acceptance_checks": ["Both titles changed"],
        })
        task_path = f"/api/tasks/{task['id']}"
        mutate(task_path + "/confirm")
        changed = {path: content.replace("before", "after") for path, content in original.items()}
        review_body = {"mode": "manual", "manual_files": [
            {"path": path, "content": content} for path, content in changed.items()
        ]}
        attempt = mutate(task_path + "/run", review_body)["attempts"][-1]
        self.assertEqual(set(attempt["changed_files"]), set(original))
        self.assertEqual(client.get(live + "home.html").text, original["home.html"])
        stage = attempt["staging_preview_url"].removesuffix("articles/news.html")
        self.assertEqual(client.get(stage + "home.html").text, changed["home.html"])
        self.assertEqual(client.get(stage + "images/logo.svg").content, asset)
        mutate(task_path + f"/attempts/{attempt['id']}/reject", {"comment": "Уточнить заголовки"})
        self.assertEqual(client.get(project_path + "/stats").json()["rejected"], 1)
        attempt = mutate(task_path + "/run", review_body)["attempts"][-1]
        mutate(task_path + f"/attempts/{attempt['id']}/accept")
        self.assertEqual(client.get(project_path + "/stats").json()["accepted"], 1)
        for operation, expected, status in [
            ("rollback", original, "rolled_back"), ("rollback/undo", changed, "accepted"),
        ]:
            preview = mutate(f"{task_path}/{operation}/preview")
            self.assertEqual(set(preview["changed_files"]), set(original))
            self.assertFalse(preview["has_conflicts"])
            mutate(f"{task_path}/{operation}/confirm", {"stage_id": preview["stage_id"]})
            self.assertEqual({name: client.get(live + name).text for name in expected}, expected)
            self.assertEqual(client.get(project_path + "/stats").json()[status], 1)

        decline = mutate("/api/tasks", {"project_id": project["id"], "source_message": "Out of scope"})
        mutate(f"/api/tasks/{decline['id']}/decline", {"reason": "уточнить   заголовки"})
        self.assertEqual(client.get(project_path + "/stats").json(), {
            "project_slug": slug, "total_tasks": 2, "accepted": 1, "rejected": 1, "rolled_back": 0,
            "first_try": 0, "average_attempts": 2.0, "awaiting_answers": 0,
            "top_rejection_reasons": [{"reason": "Уточнить заголовки", "count": 2}],
        })
        self.assertEqual(client.get("/api/projects/open-city/stats").json()["top_rejection_reasons"], [])
        journal = client.get(project_path + "/journal").json()
        self.assertEqual([row["event"] for row in journal], ["accepted", "rolled_back", "rollback_undone"])
        self.assertEqual(journal[2]["reverted_commit"], journal[1]["commit_hash"])
        mutate(project_path + "/reset")
        self.assertEqual({path: client.get(live + path).text for path in original}, original)
