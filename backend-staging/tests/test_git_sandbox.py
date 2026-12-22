import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from backend.git_sandbox import GitSandbox, SandboxError, git
from backend.server import create_server


class GitSandboxTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.engine = GitSandbox(self.root)
        self.initial = self.engine.init_project("demo")["commit_hash"]
        self.repo = self.root / "projects" / "demo" / "site"

    def text(self, name):
        return (self.repo / name).read_bytes().decode("utf-8")

    def attempt(self, task_id="t1", old="Далее", new="Открыть карточку"):
        return self.engine.create_staging(
            "demo", task_id, "Текст кнопки", "index.html", ["index.html"],
            {"index.html": self.text("index.html").replace(old, new)},
        )

    def test_preview_apply_and_selective_rollback(self):
        self.assertEqual(git(self.repo, "log", "-1", "--format=%s").stdout.strip(), b"Initial site")
        original = self.text("index.html")
        attempt = self.attempt()
        self.assertEqual(self.text("index.html"), original)
        diff, = attempt["changes"]
        self.assertIn("Открыть карточку", diff["unified_diff"])
        self.assertIn("lesson.html?id=", diff["after"])
        self.assertEqual((diff["lines_added"], diff["lines_removed"]), (1, 1))
        commit = self.engine.apply_staging("demo", attempt["stage_id"])["commit_hash"]
        self.assertNotEqual(commit, self.initial)
        self.assertIn("Открыть карточку", self.text("index.html"))
        with self.assertRaisesRegex(SandboxError, "Рабочая версия изменилась"):
            self.engine.apply_staging("demo", attempt["stage_id"])

        styles = self.text("styles.css") + "\n/* Независимая правка */\n"
        later = self.engine.create_staging(
            "demo", "later", "Стили", "index.html", ["styles.css"], {"styles.css": styles},
        )
        self.engine.apply_staging("demo", later["stage_id"])
        rollback = self.engine.preview_rollback("demo", "t1", commit)
        self.assertFalse(rollback["has_conflicts"])
        self.assertIn("Открыть карточку", self.text("index.html"))
        self.engine.confirm_rollback("demo", rollback["stage_id"])
        self.assertEqual(self.text("index.html"), original)
        self.assertEqual(self.text("styles.css"), styles)
        self.assertEqual(git(self.repo, "log", "-1", "--format=%s").stdout.strip(), b"Revert Task #t1")
        with self.assertRaisesRegex(SandboxError, "уже откачен"):
            self.engine.preview_rollback("demo", "t1", commit)

    def test_conflicting_rollback_and_stale_preview(self):
        accepted = self.engine.apply_staging("demo", self.attempt()["stage_id"])
        valid = self.engine.preview_rollback("demo", "t1", accepted["commit_hash"])
        next_attempt = self.attempt("t2", "Открыть карточку", "Подробнее")
        self.engine.apply_staging("demo", next_attempt["stage_id"])
        with self.assertRaisesRegex(SandboxError, "Рабочая версия изменилась"):
            self.engine.confirm_rollback("demo", valid["stage_id"])
        rollback = self.engine.preview_rollback("demo", "t1", accepted["commit_hash"])
        self.assertTrue(rollback["has_conflicts"])
        self.assertEqual(rollback["conflict_files"], ["index.html"])
        self.assertTrue(rollback["conflict_details"])
        self.assertIn("<<<<<<<", rollback["changes"][0]["after"])
        with self.assertRaisesRegex(SandboxError, "с конфликтами нельзя"):
            self.engine.confirm_rollback("demo", rollback["stage_id"])
        self.assertIn("Подробнее", self.text("index.html"))

    def test_reject_paths_and_empty_files_warn_about_unrelated_files(self):
        for path, contents in (
            ("../index.html", "текст"), (r"..\index.html", "текст"),
            ("C:/index.html", "текст"), ("index.html:stream", "текст"),
            (".git/config", "текст"), ("new.html", "текст"),
            ("index.html", None), ("index.html", " \n"),
        ):
            with self.subTest(path=path, contents=contents), self.assertRaises(SandboxError):
                self.engine.create_staging(
                    "demo", "a", "Тест", "index.html", ["index.html"], {path: contents},
                )
        self.assertEqual(list((self.root / "staging").iterdir()), [])
        proposal = self.engine.create_staging(
            "demo", "a", "Тест", "index.html", ["index.html"],
            {"styles.css": self.text("styles.css") + "\nbody {}\n"},
        )
        self.assertEqual(proposal["out_of_scope_files"], ["styles.css"])
        self.assertTrue(proposal["warnings"])
        stage_file = self.root / "staging" / proposal["stage_id"] / "site" / "index.html"
        stage_file.write_text("Подмена", encoding="utf-8")
        with self.assertRaisesRegex(SandboxError, "были изменены"):
            self.engine.apply_staging("demo", proposal["stage_id"])

    def test_symbolic_link_is_rejected_if_supported(self):
        stage = self.attempt()["stage_id"]
        stage_file = self.root / "staging" / stage / "site" / "index.html"
        stage_file.unlink()
        try:
            stage_file.symlink_to(self.repo / "index.html")
        except OSError as error:
            self.skipTest(f"Создание символических ссылок недоступно: {error}")
        with self.assertRaisesRegex(SandboxError, "Ссылки"):
            self.engine.apply_staging("demo", stage)
        with self.assertRaisesRegex(SandboxError, "Ссылки"):
            self.engine.read_site_file("preview", stage, "index.html")


class ApiTests(unittest.TestCase):
    def test_full_api_cycle(self):
        with tempfile.TemporaryDirectory() as folder, create_server(folder, 0) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            origin = f"http://127.0.0.1:{server.server_port}"

            def post(path, body):
                request = Request(origin + path, json.dumps(body).encode("utf-8"),
                                  {"Content-Type": "application/json"})
                with urlopen(request, timeout=10) as response:
                    return json.load(response)

            project = "/api/projects/demo"
            try:
                created = post("/api/projects", {"project_id": "demo"})
                with urlopen(origin + created["site_url"], timeout=10) as response:
                    original = response.read().decode("utf-8")
                proposal = post(project + "/attempts", {
                    "task_id": "t1", "title": "Изменить подпись", "page": "index.html",
                    "files": ["index.html"],
                    "changed_files": {"index.html": original.replace("Далее", "Открыть карточку")},
                })
                with urlopen(origin + proposal["preview_url"], timeout=10) as response:
                    self.assertIn("Открыть карточку", response.read().decode("utf-8"))
                    self.assertIn("sandbox allow-scripts", response.headers["Content-Security-Policy"])
                with self.assertRaises(HTTPError) as forbidden:
                    urlopen(origin + f"/preview/{proposal['stage_id']}/%2egit", timeout=10)
                self.assertEqual(forbidden.exception.code, 404)
                forbidden.exception.close()
                accepted = post(project + "/apply", {"stage_id": proposal["stage_id"]})
                rollback = post(project + "/rollback/preview", {
                    "task_id": "t1", "commit_hash": accepted["commit_hash"],
                })
                post(project + "/rollback/confirm", {"stage_id": rollback["stage_id"]})
                with urlopen(origin + created["site_url"], timeout=10) as response:
                    self.assertEqual(response.read().decode("utf-8"), original)
            finally:
                server.shutdown()
                thread.join(timeout=10)


if __name__ == "__main__":
    unittest.main()
