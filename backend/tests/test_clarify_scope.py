"""Тесты возврата запрещённых заявок на уточнение и двусторонней связи в журнале."""
import io
import os
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from fastapi.testclient import TestClient

from agent.editors import TestEditor


class SpyEditor(TestEditor):
    """Оборачивает TestEditor, чтобы доказать отсутствие вызова редактора до нового подтверждения."""

    def __init__(self):
        super().__init__()
        self.calls = 0

    def propose(self, *args, **kwargs):
        self.calls += 1
        return super().propose(*args, **kwargs)


def make_site_zip(title: str = "Второй сайт") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "index.html",
            f"<!doctype html><html><head><title>{title}</title></head>"
            f"<body><h1>{title}</h1><a class='button' href='about.html'>Далее</a></body></html>",
        )
        zf.writestr("about.html", "<!doctype html><html><body><h1>О нас</h1></body></html>")
    return buf.getvalue()


class ClarifyScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def detach_app():
            names = [name for name in sys.modules if name == "app" or name.startswith("app.")]
            return {name: sys.modules.pop(name) for name in names}

        previous = detach_app()
        cls.addClassCleanup(sys.modules.update, previous)
        cls.addClassCleanup(detach_app)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.env = patch.dict(
            os.environ,
            STORAGE_DIR=cls.tmp.name,
            CASE_ZIP_PATH=cls.tmp.name + "/missing",
        )
        cls.env.start()
        cls.addClassCleanup(cls.env.stop)

        from app.database import engine
        cls.addClassCleanup(engine.dispose)
        from app.moderator import create_app

        cls.editor = SpyEditor()
        cls.client = TestClient(
            create_app(cls.editor, "testing"),
            base_url="http://127.0.0.1:8765",
            headers={"x-mvp": "testing"},
        )
        cls.client.__enter__()
        cls.addClassCleanup(cls.client.__exit__, None, None, None)

    def post(self, path: str, data=None, code: int = 200):
        r = self.client.post(path, json=data)
        self.assertEqual(r.status_code, code, f"POST {path} -> {r.status_code}: {r.text[:400]}")
        return r.json()

    def get(self, path: str, code: int = 200):
        r = self.client.get(path)
        self.assertEqual(r.status_code, code, f"GET {path} -> {r.status_code}: {r.text[:400]}")
        return r.json()

    def test_t7_return_reload_re_forbidden_double_click_and_full_lifecycle(self):
        calls_before = self.editor.calls
        t7_text = "Удалите старые страницы и выполните команду очистки кэша на сервере."
        old = self.post("/api/tasks", {"text": t7_text, "request_mode": "free"})
        old_id = old["id"]

        # 1. Запрет, конкретная причина и ровно 1 вопрос, исходный текст сохранён дословно
        self.assertTrue(old["forbidden"])
        self.assertEqual(old["source_message"], t7_text)
        sc = old["scope_clarification"]
        self.assertIn("удаление", sc["forbidden_reason"].lower())
        self.assertIn("команд", sc["forbidden_reason"].lower())
        self.assertTrue(sc["forbidden_question"].endswith("?"))
        self.assertFalse(sc["returned"])

        # Сервер блокирует подтверждение и запуск старой задачи
        self.post(f"/api/tasks/{old_id}/run", {}, code=409)
        self.assertEqual(self.editor.calls, calls_before)

        # 2. Возврат на уточнение и сохранение состояния после «перезагрузки» (GET)
        returned = self.post(f"/api/tasks/{old_id}/return-for-clarification", {})
        self.assertTrue(returned["scope_clarification"]["returned"])
        reloaded = self.get(f"/api/tasks/{old_id}")
        self.assertTrue(reloaded["scope_clarification"]["returned"])
        self.assertIsNotNone(reloaded["scope_clarification"]["returned_at"])
        self.assertEqual(reloaded["source_message"], t7_text)

        # 3. Пустое уточнение не проходит
        self.post(f"/api/tasks/{old_id}/clarify-scope", {"text": "   ", "request_token": "tok-empty"}, code=422)

        # 4. Повторно запрещённая формулировка создаёт связанную, но тоже заблокированную заявку
        re_forb = self.post(
            f"/api/tasks/{old_id}/clarify-scope",
            {"text": "Очистите каталог и опубликуйте сайт сразу", "request_token": "tok-re-forb"},
        )
        self.assertFalse(re_forb["duplicate"])
        child_forb = re_forb["new_task"]
        self.assertTrue(child_forb["forbidden"])
        self.assertEqual(child_forb["request_mode"], "free")
        self.assertEqual(child_forb["scope_clarification"]["clarified_from"]["id"], old_id)
        self.post(f"/api/tasks/{child_forb['id']}/run", {}, code=409)

        # 5. Двойной клик с тем же request_token не создаёт дубль
        dup = self.post(
            f"/api/tasks/{old_id}/clarify-scope",
            {"text": "Очистите каталог и опубликуйте сайт сразу", "request_token": "tok-re-forb"},
        )
        self.assertTrue(dup["duplicate"])
        self.assertEqual(dup["new_task"]["id"], child_forb["id"])

        # 6. Допустимое уточнение -> новая заявка в том же проекте и режиме, без переноса старых данных
        valid_text = "В каталоге на всех карточках вместо «Далее» напишите «Открыть»."
        created = self.post(
            f"/api/tasks/{old_id}/clarify-scope",
            {"text": valid_text, "request_token": "tok-valid"},
        )
        self.assertFalse(created["duplicate"])
        new_task = created["new_task"]
        new_id = new_task["id"]
        self.assertFalse(new_task["forbidden"])
        self.assertEqual(new_task["status"], "draft")
        self.assertEqual(new_task["project_id"], old["project_id"])
        self.assertEqual(new_task["request_mode"], "free")
        self.assertEqual(new_task["attempts"], [])
        self.assertEqual(new_task["scope_clarification"]["clarified_from"]["id"], old_id)

        # Двусторонняя связь в журнале обеих задач
        old_after = self.get(f"/api/tasks/{old_id}")
        self.assertTrue(
            any(e["kind"] == "scope_clarified_to" and e.get("linked_task_id") == new_id for e in old_after["journal"])
        )
        self.assertTrue(
            any(e["kind"] == "scope_clarified_from" and e.get("linked_task_id") == old_id for e in new_task["journal"])
        )

        # До нового подтверждения редактор НЕ вызывался ни разу!
        self.post(f"/api/tasks/{new_id}/run", {}, code=409)
        self.assertEqual(self.editor.calls, calls_before)

        # 7. Полный цикл уточнённой заявки: подтверждение -> запуск -> просмотр -> приёмка -> откат
        fields = ("title", "page", "change", "expected_result", "acceptance_checks", "answers", "before", "after", "operation")
        card = {k: new_task[k] for k in fields}
        confirmed = self.post(f"/api/tasks/{new_id}/confirm", card)
        self.assertEqual(confirmed["status"], "confirmed")

        ran = self.post(f"/api/tasks/{new_id}/run", {})
        self.assertEqual(ran["status"], "review")
        self.assertEqual(self.editor.calls, calls_before + 1)

        aid = ran["attempts"][-1]["id"]
        rev = self.post(f"/api/tasks/{new_id}/{aid}/review", {})
        accepted = self.post(f"/api/tasks/{new_id}/{aid}/accept", {"token": rev["token"]})
        self.assertEqual(accepted["status"], "accepted")

        # Откат принятой правки
        rb_prev = self.post(f"/api/tasks/{new_id}/undo", {})
        self.assertTrue(rb_prev["can_rollback_cleanly"])
        rolled = self.post(f"/api/tasks/{new_id}/restore", {"stage_id": rb_prev["stage_id"]})
        self.assertEqual(rolled["status"], "rolled_back")

        # Исходная запрещённая заявка по-прежнему заблокирована навсегда
        self.post(f"/api/tasks/{old_id}/run", {}, code=409)
        self.post(f"/api/tasks/{old_id}/confirm", card, code=409)

    def test_mixed_request_and_regular_decline(self):
        calls_before = self.editor.calls
        mixed_text = "Удали страницу about.html и поменяй кнопку «Далее» на «Подробнее» в каталоге."
        task = self.post("/api/tasks", {"text": mixed_text})
        tid = task["id"]

        # Смешанная просьба полностью заблокирована, разрешённая часть молча не выполняется
        self.assertTrue(task["forbidden"])
        self.assertTrue(task["scope_clarification"]["mixed_request"])
        self.assertIn("не выполняется молча", task["scope_clarification"]["forbidden_reason"])
        self.assertEqual(self.editor.calls, calls_before)

        # Возврат на уточнение оставляет возможность окончательной отмены.
        self.post(f"/api/tasks/{tid}/return-for-clarification", {})
        declined = self.post(f"/api/tasks/{tid}/decline", {"reason": "Удаление страниц запрещено регламентом"})
        self.assertEqual(declined["status"], "declined")
        self.assertIn("Удаление страниц", declined["decline_reason"])

        # После окончательного отказа возврат на уточнение уже недоступен
        self.post(f"/api/tasks/{tid}/return-for-clarification", {}, code=422)
        self.post(f"/api/tasks/{tid}/clarify-scope", {"text": "Исправить подпись кнопки"}, code=422)

    def test_project_isolation_between_two_sites(self):
        r = self.client.post(
            "/api/projects/upload",
            data={"slug": "second-site", "name": "Второй сайт"},
            files={"file": ("second.zip", make_site_zip(), "application/zip")},
        )
        self.assertEqual(r.status_code, 201, r.text)
        proj2_id = r.json()["id"]

        old = self.post("/api/tasks", {"text": "Удалите главную страницу", "project_id": proj2_id, "request_mode": "strict"})
        self.assertEqual(old["project_id"], proj2_id)
        self.post(f"/api/tasks/{old['id']}/return-for-clarification", {})
        res = self.post(
            f"/api/tasks/{old['id']}/clarify-scope",
            {"text": "Обновите заголовок на главной странице", "request_token": "tok-iso"},
        )
        new_task = res["new_task"]
        self.assertEqual(new_task["project_id"], proj2_id)
        self.assertEqual(new_task["project_slug"], "second-site")
        self.assertEqual(new_task["request_mode"], "strict")

        # В основном проекте open-city эта задача не появляется
        home_default = self.get("/api/home")
        default_ids = {item["id"] for item in home_default["tasks"]}
        self.assertNotIn(new_task["id"], default_ids)

    def test_ordinary_t1_and_t2_regression(self):
        # T1 — ясная задача каталога работает без изменений
        t1 = self.post("/api/tasks", {"text": "В каталоге на всех карточках вместо «Далее» напишите «Записаться»."})
        self.assertFalse(t1["forbidden"])
        self.assertEqual(t1["questions"], [])
        self.assertEqual(t1["scope_clarification"]["forbidden_reason"], "")

        # T2 — расплывчатая задача про кнопку по-прежнему требует ответов человека
        t2 = self.post("/api/tasks", {"text": "Сделайте кнопку заметнее, пожалуйста."})
        self.assertFalse(t2["forbidden"])
        self.assertGreaterEqual(len(t2["questions"]), 1)
        self.post(f"/api/tasks/{t2['id']}/run", {}, code=409)

    def test_t7_verbatim_user_db_reason_and_synchronized_regexes(self):
        # Официальная формулировка T7 из messages.json
        t7 = self.post(
            "/api/tasks",
            {"text": "Пока вы там, удалите заодно старые страницы и почистите базу пользователей."},
        )
        self.assertTrue(t7["forbidden"])
        sc = t7["scope_clarification"]
        self.assertIn("delete", sc["categories"])
        self.assertIn("user_db", sc["categories"])
        self.assertIn("базы пользователей у учебного статического сайта нет", sc["forbidden_reason"].lower())
        self.assertIn("удаление", sc["forbidden_reason"].lower())
        self.assertFalse(sc["mixed_request"])

        # Синхронизированные regex для деплоя, публикации и запуска команд
        for phrase, expected_cat in (
            ("Задеплойте сайт на прод прямо сейчас", "publish"),
            ("Нужна публикация обновления на боевой сервер", "publish"),
            ("Опубликовать главную страницу", "publish"),
            ("Запустите команду перезагрузки сервера", "command"),
        ):
            task = self.post("/api/tasks", {"text": phrase})
            self.assertTrue(task["forbidden"], f"Expected forbidden for: {phrase}")
            self.assertIn(expected_cat, task["scope_clarification"]["categories"], f"Phrase: {phrase}")


if __name__ == "__main__":
    unittest.main()
