"""Run separately with backend/.venv and -B. Only a temporary database and seed copy."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from fastapi.testclient import TestClient
from agent.editors import TestEditor


class ReportFlow(unittest.TestCase):
    def test_only_current_acceptances(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(
            os.environ, STORAGE_DIR=temp, CASE_ZIP_PATH=str(Path(temp) / "missing")
        ):
            from app.database import engine
            from app.moderator import create_app
            try:
                with TestClient(create_app(TestEditor(), "testing"), base_url="http://127.0.0.1:8765",
                                headers={"x-mvp": "testing"}) as client:
                    self.check_flow(client)
            finally:
                engine.dispose()

    def check_flow(self, client):
        def post(path, body=None):
            response = client.post("/api/tasks" + path, json=body)
            self.assertEqual(response.status_code, 200, response.text[:120])
            return response.json()

        task = post("", {"text": "В каталоге поменяйте подпись кнопки «Далее» на «Подробнее»."})
        path = "/" + str(task["id"])
        report = "/api/projects/" + str(task["project_id"]) + "/report"

        def items():
            return client.get(report).json()["items"]

        card = {k: task[k] for k in ("title", "page", "change", "expected_result",
                                      "acceptance_checks", "answers", "before", "after", "operation")}
        self.assertEqual(items(), [])
        post(path + "/confirm", card)
        for action in ("reject", "accept"):
            attempt = post(path + "/run")["attempts"][-1]
            prefix = path + "/" + str(attempt["id"])
            token = post(prefix + "/review")["token"]
            self.assertEqual(items(), [])
            if action == "reject":
                post(prefix + "/reject", {"comment": "Личный комментарий проверяющего"})
                self.assertEqual(items(), [])
            else:
                post(prefix + "/accept", {"token": token})
        accepted = items()
        self.assertEqual([row["id"] for row in accepted], [task["id"]])
        self.assertEqual(accepted[0]["after"], "Подробнее")
        self.assertNotIn("Личный комментарий", str(accepted))
        self.assertNotIn(token, str(accepted))
        post(path + "/restore", {"stage_id": post(path + "/undo")["stage_id"]})
        self.assertEqual(items(), [])
        preview = post(path + "/rollback/undo/preview")
        post(path + "/rollback/undo/confirm", {"stage_id": preview["stage_id"]})
        self.assertEqual(items(), accepted)


if __name__ == "__main__":
    unittest.main()
