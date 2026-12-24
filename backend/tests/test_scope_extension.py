"""Серверные тесты согласования расширения объёма правки (Этап 2)."""
import io
import os
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from fastapi.testclient import TestClient

from agent.cards import Blocked
from agent.editors import TestEditor


class SpyEditor(TestEditor):
    def __init__(self):
        super().__init__()
        self.calls = 0

    def propose(self, *args, **kwargs):
        self.calls += 1
        return super().propose(*args, **kwargs)


def make_three_page_zip(word: str = "Программа") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "index.html",
            f"<!doctype html><html><head><title>Главная</title></head>"
            f"<body><nav><a href='second.html'>{word}</a></nav><h1>Музей</h1></body></html>",
        )
        zf.writestr(
            "second.html",
            f"<!doctype html><html><head><title>Вторая</title></head>"
            f"<body><nav><a href='index.html'>{word}</a></nav><p>Зал экспозиции</p></body></html>",
        )
        zf.writestr(
            "third.html",
            f"<!doctype html><html><head><title>Третья</title></head>"
            f"<body><nav><a href='index.html'>{word}</a></nav><p>Архивная страница</p></body></html>",
        )
    return buf.getvalue()


class ScopeExtensionTests(unittest.TestCase):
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

    def upload_three_page_project(self, slug: str, word: str = "Программа") -> int:
        r = self.client.post(
            "/api/projects/upload",
            data={"slug": slug, "name": f"Сайт {slug}"},
            files={"file": (f"{slug}.zip", make_three_page_zip(word), "application/zip")},
        )
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def create_confirmed_single_page_task(self, project_id: int, new_text: str = "Маршрут"):
        t = self.post("/api/tasks", {"text": "Замените «Программа» на «Маршрут»", "project_id": project_id})
        tid = t["id"]
        elems = self.get(f"/api/tasks/{tid}/elements?unified=true")
        rev = elems["revision"]
        idx_page = next(p for p in elems["pages"] if p["name"] == "index.html")
        link = next(item for item in idx_page["targets"] if item.get("content") == "Программа")
        answers = {q: "Замена ссылки на главной странице" for q in t["questions"]}
        card = {
            "title": "Замена подписи ссылки",
            "page": "index.html",
            "change": f"Заменить «Программа» на «{new_text}»",
            "expected_result": f"На выбранных страницах указано «{new_text}»",
            "acceptance_checks": [f"Отображается подпись «{new_text}»"],
            "answers": answers,
            "before": f"{link['kind']} · {link['label']}",
            "after": new_text,
            "operation": "visual",
            "visual": {"target": link["id"], "revision": rev, "effect": "content", "copies": []},
            "approved_targets": [],
        }
        confirmed = self.post(f"/api/tasks/{tid}/confirm", card)
        self.assertEqual(confirmed["status"], "confirmed")
        return confirmed, card

    def test_three_page_demo_cancel_approve_accept_rollback_and_third_untouched(self):
        slug = "museum-3p"
        pid = self.upload_three_page_project(slug)
        calls_before = self.editor.calls

        # Читаем исходную третью страницу для последующей сверки
        from app.services.checked import live
        third_original = live(slug)["third.html"]

        task, card = self.create_confirmed_single_page_task(pid)
        tid = task["id"]
        self.assertEqual(task["files"], ["index.html"])

        # 1. Получаем кандидатов с сервера — должно быть 2 (second.html и third.html)
        cands = self.get(f"/api/tasks/{tid}/scope-extension/candidates")
        cand_by_file = {c["file"]: c for c in cands["candidates"]}
        self.assertEqual(set(cand_by_file.keys()), {"second.html", "third.html"})
        second_id = cand_by_file["second.html"]["id"]

        # 2. Запрашиваем расширение на second.html -> запуск редактора заблокирован!
        req1 = self.post(
            f"/api/tasks/{tid}/scope-extension/request",
            {"targets": [second_id], "reason": "Заказчик попросил обновить вторую страницу", "request_token": "tok-1"},
        )
        self.assertTrue(req1["scope_extension"]["has_pending"])
        req1_id = req1["scope_extension"]["pending"]["request_id"]
        self.post(f"/api/tasks/{tid}/run", {}, code=409)
        self.assertEqual(self.editor.calls, calls_before)

        # Повторный клик с тем же request_token не создаёт дубль
        req1_dup = self.post(
            f"/api/tasks/{tid}/scope-extension/request",
            {"targets": [second_id], "reason": "Заказчик попросил обновить вторую страницу", "request_token": "tok-1"},
        )
        self.assertEqual(req1_dup["scope_extension"]["pending"]["request_id"], req1_id)

        # 3. Отменяем расширение -> границы не расширились, запись в журнале есть
        cancelled = self.post(
            f"/api/tasks/{tid}/scope-extension/cancel",
            {"request_id": req1_id, "comment": "Пока ограничимся главной"},
        )
        self.assertFalse(cancelled["scope_extension"]["has_pending"])
        self.assertEqual(cancelled["files"], ["index.html"])
        # Повторная отмена идемпотентна, а разрешение отменённого запрещено
        self.post(f"/api/tasks/{tid}/scope-extension/cancel", {"request_id": req1_id})
        self.post(f"/api/tasks/{tid}/scope-extension/approve", {"request_id": req1_id}, code=422)

        # 4. Повторяем запрос на second.html и разрешаем расширение
        req2 = self.post(
            f"/api/tasks/{tid}/scope-extension/request",
            {"targets": [second_id], "reason": "Подтвердили вторую страницу", "request_token": "tok-2"},
        )
        req2_id = req2["scope_extension"]["pending"]["request_id"]
        approved = self.post(
            f"/api/tasks/{tid}/scope-extension/approve",
            {"request_id": req2_id, "comment": "Разрешено"},
        )
        # Само разрешение НЕ запускает редактор и возвращает в draft для нового подтверждения
        self.assertEqual(approved["status"], "draft")
        self.assertEqual(approved["files"], ["index.html", "second.html"])
        self.assertEqual(self.editor.calls, calls_before)
        self.post(f"/api/tasks/{tid}/run", {}, code=409)

        # Повторное нажатие approve идемпотентно, отмена после approve запрещена
        self.post(f"/api/tasks/{tid}/scope-extension/approve", {"request_id": req2_id})
        self.post(f"/api/tasks/{tid}/scope-extension/cancel", {"request_id": req2_id}, code=422)

        # 5. Подтверждаем обновлённую карточку с новым объёмом -> запускаем новую попытку
        new_targets = [approved["visual"]["target"], *approved["visual"]["copies"]]
        confirm_payload = {
            "title": approved["title"],
            "page": approved["page"],
            "change": approved["change"],
            "expected_result": approved["expected_result"],
            "acceptance_checks": approved["acceptance_checks"],
            "answers": approved["answers"],
            "before": approved["before"],
            "after": approved["after"],
            "operation": approved["operation"],
            "visual": approved["visual"],
            "approved_targets": new_targets,
        }
        # Без approved_targets подтверждение не проходит
        self.post(f"/api/tasks/{tid}/confirm", {**confirm_payload, "approved_targets": []}, code=409)
        confirmed2 = self.post(f"/api/tasks/{tid}/confirm", confirm_payload)
        self.assertEqual(confirmed2["status"], "confirmed")

        ran = self.post(f"/api/tasks/{tid}/run", {})
        self.assertEqual(ran["status"], "review")
        self.assertEqual(self.editor.calls, calls_before + 1)
        aid = ran["attempts"][-1]["id"]

        # 6. Проверяем обе страницы и принимаем (без reviewed_files приёмка заблокирована!)
        rev = self.post(f"/api/tasks/{tid}/{aid}/review", {})
        self.post(f"/api/tasks/{tid}/{aid}/accept", {"token": rev["token"], "reviewed_files": ["index.html"]}, code=409)
        accepted = self.post(
            f"/api/tasks/{tid}/{aid}/accept",
            {"token": rev["token"], "reviewed_files": ["index.html", "second.html"]},
        )
        self.assertEqual(accepted["status"], "accepted")

        site_after = live(slug)
        self.assertIn("Маршрут", site_after["index.html"])
        self.assertIn("Маршрут", site_after["second.html"])
        self.assertEqual(site_after["third.html"], third_original)

        # 7. Откат восстанавливает обе страницы, третья остаётся идентичной
        rb = self.post(f"/api/tasks/{tid}/undo", {})
        self.assertTrue(rb["can_rollback_cleanly"])
        rolled = self.post(f"/api/tasks/{tid}/restore", {"stage_id": rb["stage_id"]})
        self.assertEqual(rolled["status"], "rolled_back")
        site_restored = live(slug)
        self.assertIn("Программа", site_restored["index.html"])
        self.assertIn("Программа", site_restored["second.html"])
        self.assertEqual(site_restored["third.html"], third_original)

        # Проверяем, что в журнале есть запрос, причина, отмена и разрешение
        kinds = [e["kind"] for e in rolled["journal"]]
        self.assertIn("scope_extension_requested", kinds)
        self.assertIn("scope_extension_cancelled", kinds)
        self.assertIn("scope_extension_approved", kinds)

    def test_stale_consent_after_site_change_and_text_change(self):
        # A. Устаревание после изменения версии сайта
        pid1 = self.upload_three_page_project("stale-site")
        task1, _ = self.create_confirmed_single_page_task(pid1)
        tid1 = task1["id"]
        cands1 = self.get(f"/api/tasks/{tid1}/scope-extension/candidates")
        second_id = next(c["id"] for c in cands1["candidates"] if c["file"] == "second.html")
        req = self.post(
            f"/api/tasks/{tid1}/scope-extension/request",
            {"targets": [second_id], "reason": "Добавим вторую страницу"},
        )
        req_id = req["scope_extension"]["pending"]["request_id"]

        # Изменяем сайт (загружаем картинку -> новый commit / snapshot_hash)
        r = self.client.post(
            "/api/projects/stale-site/assets",
            files={"file": ("dot.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml")},
        )
        self.assertEqual(r.status_code, 201, r.text)
        self.post(f"/api/tasks/{tid1}/scope-extension/approve", {"request_id": req_id}, code=422)

        # B. Устаревание после изменения текста правки (before/after)
        pid2 = self.upload_three_page_project("stale-text")
        task2, card2 = self.create_confirmed_single_page_task(pid2, new_text="Маршрут")
        tid2 = task2["id"]
        cands2 = self.get(f"/api/tasks/{tid2}/scope-extension/candidates")
        second_id2 = next(c["id"] for c in cands2["candidates"] if c["file"] == "second.html")
        req2 = self.post(
            f"/api/tasks/{tid2}/scope-extension/request",
            {"targets": [second_id2], "reason": "Расширяем на вторую страницу"},
        )
        req2_id = req2["scope_extension"]["pending"]["request_id"]

        # Меняем текст after в карточке
        self.post(f"/api/tasks/{tid2}/edit", {})
        self.post(f"/api/tasks/{tid2}/save", {**card2, "after": "Экскурсия"})
        self.post(f"/api/tasks/{tid2}/scope-extension/approve", {"request_id": req2_id}, code=422)

    def test_accepted_task_creates_linked_revision_and_isolates_projects(self):
        pid_a = self.upload_three_page_project("site-a")
        pid_b = self.upload_three_page_project("site-b")

        task_a, _ = self.create_confirmed_single_page_task(pid_a)
        tid_a = task_a["id"]
        # Доводим задачу A до принятия (на одной странице index.html)
        ran = self.post(f"/api/tasks/{tid_a}/run", {})
        aid = ran["attempts"][-1]["id"]
        rev = self.post(f"/api/tasks/{tid_a}/{aid}/review", {})
        acc = self.post(f"/api/tasks/{tid_a}/{aid}/accept", {"token": rev["token"]})
        self.assertEqual(acc["status"], "accepted")

        # Чужой target из проекта B не принимается для задачи A
        task_b, _ = self.create_confirmed_single_page_task(pid_b)
        cands_b = self.get(f"/api/tasks/{task_b['id']}/scope-extension/candidates")
        # Проверим произвольный неизвестный путь
        self.post(
            f"/api/tasks/{tid_a}/scope-extension/request",
            {"targets": ["../secret.html/0"], "reason": "Попытка обхода"},
            code=422,
        )

        # Запрос расширения на принятой задаче (для нетронутых страниц — теперь second.html и third.html
        # содержат исходную подпись «Программа», а index.html уже «Маршрут», проверим для задачи B в review)
        ran_b = self.post(f"/api/tasks/{task_b['id']}/run", {})
        aid_b = ran_b["attempts"][-1]["id"]
        rev_b = self.post(f"/api/tasks/{task_b['id']}/{aid_b}/review", {})
        second_b = next(c["id"] for c in cands_b["candidates"] if c["file"] == "second.html")
        req_b = self.post(
            f"/api/tasks/{task_b['id']}/scope-extension/request",
            {"targets": [second_b], "reason": "Нужно охватить вторую страницу"},
        )
        req_b_id = req_b["scope_extension"]["pending"]["request_id"]
        new_rev = self.post(f"/api/tasks/{task_b['id']}/scope-extension/approve", {"request_id": req_b_id})

        # Создалась связанная новая редакция, исходная задача не переписана, а старый токен просмотра сброшен!
        self.assertNotEqual(new_rev["id"], task_b["id"])
        self.assertEqual(new_rev["status"], "draft")
        self.assertEqual(new_rev["project_id"], pid_b)
        self.assertEqual(new_rev["files"], ["index.html", "second.html"])
        self.assertEqual(new_rev["scope_extension"]["revision_from"]["id"], task_b["id"])
        # Старый токен просмотра для задачи B больше не работает
        self.post(f"/api/tasks/{task_b['id']}/{aid_b}/accept", {"token": rev_b["token"]}, code=409)

    def test_validate_allowed_file_set_and_ordinary_task_without_extension(self):
        from app.services.scope_extension import validate_allowed_file_set

        validate_allowed_file_set(["index.html", "second.html"], ["index.html"])
        with self.assertRaises(Blocked):
            validate_allowed_file_set(["index.html"], ["index.html", "third.html"])

        # Обычная задача T1 без расширения работает как обычно
        t1 = self.post("/api/tasks", {"text": "В каталоге на всех карточках вместо «Далее» напишите «Перейти»."})
        self.assertEqual(t1["status"], "draft")
        self.assertFalse(t1["scope_extension"]["has_pending"])


if __name__ == "__main__":
    unittest.main()
