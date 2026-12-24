import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from agent import Agent, Blocked, SITE
from agent.editors import Qwen, TestEditor, parse_proposal


MESSAGE = "В каталоге замените текст кнопки «Старт» на «Подробнее»."
HTML = """<main>Тест</main>\r\n"<a class='button' href='lesson.html?id=" + lesson.id + "'>Старт</a>";\r\n"""
CHANGED = HTML.replace("Старт", "Подробнее")


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in SITE:
            (self.root / name).write_bytes((HTML if name == "index.html" else name).encode())
        self.db = self.root / "agent.sqlite"
        self.editor = Mock(wraps=TestEditor(), mode="test")
        self.agent = Agent(self.db, self.editor)
        self.agent.initialize(self.root)
        self.initial = self.agent.working_files()
        self.t = self.agent.create(MESSAGE)
        self.card = self.agent.task(self.t)["card"]

    def confirm(self):
        self.agent.confirm(self.t, self.card)

    def test_round_trip(self):
        self.confirm()
        n = self.agent.propose(self.t)
        review = self.agent.review(self.t, n)
        self.assertEqual(self.initial, self.agent.working_files())
        self.assertEqual(review["files"], {**self.initial, "index.html": CHANGED})
        self.assertIn("Подробнее", review["diff"])
        review["files"]["index.html"] = "подмена копии"
        self.agent.apply(self.t, n, review["token"])
        self.assertEqual(self.agent.working_files()["index.html"], CHANGED)
        reopened = Agent(self.db, self.editor)
        reopened.rollback(self.t, n)
        self.assertEqual(self.initial, reopened.working_files())
        self.assertEqual((self.root / "index.html").read_bytes(), HTML.encode())
        self.assertEqual(self.editor.propose.call_count, 1)
        task = reopened.task(self.t)
        self.assertEqual(task["card"]["status"], "rolled_back")
        self.assertEqual([e["event"] for e in task["events"]],
                         ["created", "confirmed", "started", "proposed", "review_opened",
                          "accepted", "rolled_back"])
        self.assertNotIn("token", task["attempts"][0])

    def test_no_confirmation(self):
        with self.assertRaises(Blocked):
            self.agent.propose(self.t)
        self.editor.propose.assert_not_called()

    def test_bad_card(self):
        for key, value in [("title", " "), ("page", ""), ("change", ""), ("expected_result", ""),
                           ("source_message", "подмена"), ("files", ["../index.html"]),
                           ("after", "<img>"), ("after", '";'), ("acceptance_checks", [" "]),
                           ("acceptance_checks", "критерий"), ("unresolved_critical_questions", ["?"])]:
            with self.subTest(key=key), self.assertRaises(Blocked):
                self.agent.confirm(self.t, {**self.card, key: value})
        self.editor.propose.assert_not_called()

    def test_questions_are_not_answers(self):
        for message in ["Сделайте кнопку заметнее", "В форме много полей", "Хочу быстрее"]:
            t = self.agent.create(message)
            card = self.agent.task(t)["card"]
            self.assertTrue(card["questions"])
            self.assertFalse(card["answers"])
            fields = ("title", "page", "files", "change", "expected_result",
                      "acceptance_checks", "before", "after")
            card.update({key: self.card[key] for key in fields})
            card["unresolved_critical_questions"] = []
            with self.assertRaises(Blocked):
                self.agent.confirm(t, card)
            with self.assertRaises(Blocked):
                self.agent.propose(t)
        self.editor.propose.assert_not_called()

    def test_prohibited_even_with_answers(self):
        t = self.agent.create("Удалите страницы")
        card = self.agent.task(t)["card"]
        edited = dict(self.card, source_message=card["source_message"], questions=card["questions"],
                      answers={question: "ответ" for question in card["questions"]})
        with self.assertRaises(Blocked):
            self.agent.confirm(t, edited)
        self.editor.propose.assert_not_called()

    def test_reject_and_review_again(self):
        self.confirm()
        n = self.agent.propose(self.t)
        with self.assertRaises(Blocked):
            self.agent.apply(self.t, n, None)
        first = self.agent.review(self.t, n)
        with self.assertRaises(Blocked):
            self.agent.reject(self.t, n, " ")
        self.agent.reject(self.t, n, "Сверьте ссылки")
        second = self.agent.propose(self.t)
        self.assertEqual(second, 2)
        args = self.editor.propose.call_args.args
        self.assertEqual(args[1], {"index.html": HTML})
        self.assertEqual(args[2], "Сверьте ссылки")
        current = self.agent.review(self.t, second)
        for number in (n, second):
            with self.assertRaises(Blocked):
                self.agent.apply(self.t, number, first["token"])
        self.agent.apply(self.t, second, current["token"])
        self.assertEqual(self.editor.propose.call_count, 2)
        self.assertEqual(self.agent.task(self.t)["attempts"][0]["decision"], "rejected")

    def test_extra_edits_and_bad_output(self):
        self.confirm()
        for answer in [{"index.html": CHANGED.replace("lesson.html", "other.html")},
                       {"index.html": CHANGED + " "}, {"index.html": CHANGED, "../x": ""},
                       {"index.html": CHANGED, "styles.css": ""}, {}, None, {"index.html": HTML}]:
            self.editor.propose.return_value = answer
            with self.assertRaises(Blocked):
                self.agent.propose(self.t)
            self.assertEqual(self.agent.working_files(), self.initial)
            self.assertEqual(self.agent.task(self.t)["attempts"][-1]["decision"], "blocked")

    def test_connection_error_retry(self):
        self.confirm()
        self.editor.propose.side_effect = TimeoutError("private-key")
        with self.assertRaises(Blocked):
            self.agent.propose(self.t)
        self.assertNotIn("private-key", str(self.agent.task(self.t)))
        self.editor.propose.side_effect = None
        self.assertEqual(self.agent.propose(self.t), 2)

    def test_interrupted_request(self):
        self.confirm()
        self.editor.propose.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.agent.propose(self.t)
        task = self.agent.task(self.t)
        self.assertEqual(task["card"]["status"], "confirmed")
        self.assertEqual(task["attempts"][0]["decision"], "blocked")

    def test_site_changes_during_request(self):
        self.confirm()
        def concurrent_edit(card, files, comment):
            second = Agent(self.db, TestEditor())
            t = second.create(MESSAGE)
            second.confirm(t, second.task(t)["card"])
            second.propose(t)
            second.apply(t, 1, second.review(t, 1)["token"])
            return {"index.html": CHANGED}
        self.editor.propose.side_effect = concurrent_edit
        with self.assertRaisesRegex(Blocked, "версия изменилась"):
            self.agent.propose(self.t)
        self.assertEqual(self.agent.task(self.t)["attempts"][0]["decision"], "blocked")

    def test_stale_review_and_rollback(self):
        self.confirm()
        self.agent.propose(self.t)
        token = self.agent.review(self.t, 1)["token"]

        def accept(message):
            other = self.agent.create(message)
            self.agent.confirm(other, self.agent.task(other)["card"])
            self.agent.propose(other)
            self.agent.apply(other, 1, self.agent.review(other, 1)["token"])
            return other

        first = accept(MESSAGE)
        with self.assertRaises(Blocked):
            self.agent.apply(self.t, 1, token)
        accept("В каталоге замените текст кнопки «Подробнее» на «Открыть».")
        with self.assertRaises(Blocked):
            self.agent.rollback(first, 1)
        self.assertIn("Открыть", self.agent.working_files()["index.html"])

    def test_symlink(self):
        path = self.root / "styles.css"
        path.rename(self.root / "other")
        try:
            path.symlink_to(self.root / "other")
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Создание symlink на Windows требует прав администратора или Developer Mode.")
            raise
        with self.assertRaisesRegex(Blocked, "обычный файл"):
            Agent(self.root / "other.sqlite", self.editor).initialize(self.root)


class Transport(unittest.TestCase):
    def test_one_complete_json_object_only(self):
        body = '{"value":"текст с ``` внутри"}'
        for content in [body, f"```json\n{body}\n```", f"\n```\r\n{body}\r\n``` ",
                        f"<think>...</think>\n```JSON\n{body}\n```"]:
            self.assertEqual(parse_proposal(content), json.loads(body))
        fenced = f"```json\n{body}\n```"
        for bad in [None, "[]", "null", fenced[:-1], fenced + fenced, "Ответ " + fenced,
                    fenced + " ещё текст", f"```js\n{body}\n```", f"```json\n{body}{body}\n```",
                    '```json\n{"target":"a","target":"b"}\n```']:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_proposal(bad)

    @patch("agent.editors.ssl.SSLContext")
    @patch("agent.editors.http.client.HTTPSConnection")
    def test_qwen_format(self, connection, ssl):
        editor = Qwen("https://example.org/v1", "ca.crt", "test-key")
        response = connection.return_value.getresponse.return_value
        response.status = 200
        for text in ['<think>...</think>{"index.html":"ok"}', '{"x":1,"x":2}', 'нет JSON']:
            response.read.return_value = json.dumps({"choices": [{"message": {"content": text}}]}).encode()
            if "think" in text:
                self.assertEqual(editor.propose({}, {}, ""), {"index.html": "ok"})
            else:
                with self.assertRaises(ValueError):
                    editor.propose({}, {}, "")
        request = connection.return_value.request.call_args
        self.assertEqual(request.args, ("POST", "/v1/chat/completions"))
        self.assertNotIn(b"test-key", request.kwargs["body"])
        response.status = 302
        with self.assertRaises(ValueError):
            editor.propose({}, {}, "")


if __name__ == "__main__":
    unittest.main()
