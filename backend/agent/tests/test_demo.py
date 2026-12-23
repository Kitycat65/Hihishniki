"""Run the same no-key demo that ships in a clean checkout."""
import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from agent.__main__ import main
from agent.cards import draft, forbidden
from agent.examples import demo_messages


class DemoTests(unittest.TestCase):
    def test_examples_are_messages_only(self):
        rows = demo_messages()
        self.assertEqual([r["id"] for r in rows], [f"T{i}" for i in range(1, 9)])
        for row in rows:
            self.assertEqual(set(row), {"id", "message"})
        cards = [draft(row["message"]) for row in rows]
        self.assertEqual([len(c["questions"]) for c in cards], [0, 3, 3, 0, 4, 0, 1, 0])
        self.assertTrue(forbidden(rows[6]["message"]))
        self.assertEqual([cards[i]["operation"] for i in [3, 5, 7]], ["filter", "year", "typo"])

    def test_temporary_demo_workflow(self):
        answers = ["да", "вернуть", "Проверить адреса", "принять", "да"]
        output = io.StringIO()
        with patch("sys.argv", ["agent"]), patch("builtins.input", side_effect=answers), \
                patch("socket.socket", side_effect=AssertionError("unexpected network")), \
                redirect_stdout(output):
            main()
        text = output.getvalue()
        self.assertIn("ТЕСТ", text)
        self.assertIn("Принята попытка 2", text)
        self.assertIn("Восстановлен снимок.", text)
