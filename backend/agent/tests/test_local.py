import json
import unittest
from unittest.mock import patch

from agent.cards import draft, expected_html, validate, Blocked
from agent.editors import Ollama


class LocalModel(unittest.TestCase):
    @patch("agent.editors.http.client.HTTPConnection")
    def test_strict_local_request(self, http):
        conn = http.return_value
        response = conn.getresponse.return_value
        response.status = 200
        ok = dict(model="qwen3:8b", done=True, done_reason="stop",
                  message=dict(content='{"index.html":"ok"}'))
        response.read.return_value = json.dumps(ok).encode()
        files = {"index.html":"x"}
        self.assertEqual(Ollama().propose({},files,""),{"index.html":"ok"})
        http.assert_called_once_with("127.0.0.1",11434,timeout=160)
        req = conn.request.call_args
        self.assertEqual(req.args,("POST","/api/chat"))
        self.assertNotIn("Authorization",req.kwargs["headers"])
        payload = json.loads(req.kwargs["body"])
        self.assertNotIn("tools",payload)
        self.assertEqual(json.loads(payload["messages"][1]["content"])["files"], files)
        for override in [dict(done_reason="length"),dict(model="other"),dict(done=False),
                         dict(message=dict(content='{"index.html":"1","index.html":"2"}')),
                         dict(message=dict(content='{"index.html":"x","extra":"y"}'))]:
            response.read.return_value = json.dumps({**ok,**override}).encode()
            with self.assertRaises(ValueError):
                Ollama().propose({},files,"")
        response.status=302
        with self.assertRaises(ValueError):
            Ollama().propose({},files,"")

    def test_block_lines_do_not_allow_insertions_or_autocorrection(self):
        model = Ollama()
        card = dict(operation="visual", visual=dict(effect="block",target="page.html/3"),
                    after="Аренда\nПо воде | Каяки\nПо лесу | Велосипеды")
        ok = dict(target="page.html/3",effect="block",line0="Аренда",line1="По воде | Каяки",line2="По лесу | Велосипеды")
        with patch.object(model,"generate") as generate:
            generate.return_value = ok
            self.assertEqual(model.propose(card,{},"")["value"],card["after"])
            self.assertEqual(generate.call_args.args[1]["approved"],ok)
            for bad in (dict(ok,line1="\nЛишнее"),dict(ok,line3="Ещё"),dict(ok,line1="X\rY")):
                generate.return_value=bad
                with self.assertRaises(ValueError):
                    model.propose(card,{},"")
            generate.return_value=dict(ok,line2="Испорченная строка")
            self.assertNotEqual(model.propose(card,{},"")["value"],card["after"])

    def test_caption_after_background(self):
        html = """<a class='button' href='lesson.html?id=" + lesson.id + "'>Выбрать</a>"""
        card = draft('В каталоге на всех карточках вместо «Выбрать» напишите «Перейти».')
        validate(card)
        color = dict(card, operation="color", after="#AA5300")
        validate(color)
        colored = expected_html(html, color)
        self.assertIn("background-color: #AA5300;",colored)
        with self.assertRaises(Blocked):
            expected_html(colored, color)
        self.assertEqual(expected_html(colored,card),colored.replace('Выбрать','Перейти'))
