import tempfile
import unittest

from app.services.git_sandbox import GitSandbox, SandboxError, git


class GitSandboxTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = scratch.name
        self.engine = GitSandbox(self.root)
        self.initial = self.engine.init_project("demo")["commit_hash"]
        self.repo = self.engine._project("demo")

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
        with self.assertRaisesRegex(SandboxError, "во время подготовки правки"):
            self.engine.create_staging(
                "demo", "t1", "Устаревший ответ", "index.html", ["index.html"],
                {"index.html": original}, expected_base=self.initial,
            )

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

    def test_undo_rollback_keeps_later_changes_and_can_be_repeated(self):
        accepted = self.engine.apply_staging("demo", self.attempt()["stage_id"])
        preview = self.engine.preview_rollback("demo", "t1", accepted["commit_hash"])
        reverted = self.engine.confirm_rollback("demo", preview["stage_id"])
        target = reverted["commit_hash"]
        with self.assertRaises(SandboxError):
            self.engine.preview_rollback("demo", "t2", target, undo=True)
        with self.assertRaises(SandboxError):
            self.engine.preview_rollback("demo", "t1", accepted["commit_hash"], undo=True)
        stale = self.engine.preview_rollback("demo", "t1", target, undo=True)
        css = self.text("styles.css") + "\n/* Независимое изменение */\n"
        later = self.engine.create_staging(
            "demo", "t2", "Стили", "index.html", ["styles.css"], {"styles.css": css},
        )
        self.engine.apply_staging("demo", later["stage_id"])
        with self.assertRaisesRegex(SandboxError, "Рабочая версия изменилась"):
            self.engine.confirm_rollback("demo", stale["stage_id"], undo=True)
        undo = self.engine.preview_rollback("demo", "t1", target, undo=True)
        self.assertIn("Далее", self.text("index.html"))
        with self.assertRaises(SandboxError):
            self.engine.confirm_rollback("demo", undo["stage_id"])
        restored = self.engine.confirm_rollback("demo", undo["stage_id"], undo=True)
        self.assertIn("Открыть карточку", self.text("index.html"))
        self.assertEqual(self.text("styles.css"), css)
        with self.assertRaisesRegex(SandboxError, "уже отменён"):
            self.engine.preview_rollback("demo", "t1", target, undo=True)
        again = self.engine.preview_rollback("demo", "t1", restored["commit_hash"])
        second_rollback = self.engine.confirm_rollback("demo", again["stage_id"])
        self.assertIn("Далее", self.text("index.html"))
        change = self.attempt("t3", "Далее", "Подробнее")
        self.engine.apply_staging("demo", change["stage_id"])
        conflict = self.engine.preview_rollback(
            "demo", "t1", second_rollback["commit_hash"], undo=True,
        )
        self.assertTrue(conflict["has_conflicts"])
        with self.assertRaisesRegex(SandboxError, "с конфликтами"):
            self.engine.confirm_rollback("demo", conflict["stage_id"], undo=True)
        self.assertIn("Подробнее", self.text("index.html"))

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
        proposal = self.engine.create_staging(
            "demo", "a", "Тест", "index.html", ["index.html"],
            {"styles.css": self.text("styles.css") + "\nbody {}\n"},
        )
        self.assertEqual(proposal["out_of_scope_files"], ["styles.css"])
        self.assertTrue(proposal["warnings"])
        stage_file = self.engine._stage(proposal["stage_id"]) / "site" / "index.html"
        stage_file.write_text("Подмена", encoding="utf-8")
        with self.assertRaisesRegex(SandboxError, "были изменены"):
            self.engine.apply_staging("demo", proposal["stage_id"])


if __name__ == "__main__":
    unittest.main()
