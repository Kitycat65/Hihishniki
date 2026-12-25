"""Integration with isolated SQLite and Git. No network model or user data."""
import base64
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from agent.editors import EditorHTTPError, Qwen, TestEditor

class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import sys
        # Configuration and the SQLAlchemy engine are bound at import time.
        # Isolate our app modules so other suites can use their own temporary DB.
        def detach_app():
            names = [name for name in sys.modules if name == "app" or name.startswith("app.")]
            return {name: sys.modules.pop(name) for name in names}

        previous = detach_app()
        cls.addClassCleanup(sys.modules.update, previous)
        cls.addClassCleanup(detach_app)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.env = patch.dict(os.environ, STORAGE_DIR=cls.tmp.name, CASE_ZIP_PATH=cls.tmp.name+"/missing")
        cls.env.start()
        cls.addClassCleanup(cls.env.stop)
        from app.database import engine
        cls.addClassCleanup(engine.dispose)
        from app.moderator import create_app
        cls.editor = TestEditor()
        cls.client=TestClient(create_app(cls.editor, "testing"),base_url="http://127.0.0.1:8765",
                              headers={"x-mvp":"testing"})
        cls.client.__enter__()
        cls.addClassCleanup(cls.client.__exit__, None,None,None)

    def send(self,url,data=None,code=200):
        r=self.client.post('/api/tasks'+url,json=data)
        self.assertEqual(r.status_code,code,r.text[:350])
        return r.json()

    def create(self,text='В каталоге на всех карточках вместо «Далее» напишите «Перейти».'):
        task=self.send("",{"text":text})
        self.path='/'+str(task['id'])
        fields=('title','page','change','expected_result','acceptance_checks','answers','before','after','operation')
        return {key:task[key] for key in fields}

    def test_visual_batch_previews_all_pages_and_one_text_edit(self):
        created = self.send("", {"text": "Изменить фон страниц и заголовок каталога."})
        tid = created["id"]
        path = f"/{tid}"
        catalog = self.client.get(f"/api/tasks/{tid}/elements?unified=true").json()
        page = next(page for page in catalog["pages"] if page["name"] == "index.html")
        body = next(item for item in page["targets"] if item["selector"] == "body")
        heading = next(item for item in page["targets"]
                       if item.get("content") == "Каталог занятий" and item["kind"] == "Заголовок")

        def edit(target, effect, value, **extra):
            return dict(page=page["title"], before=target["kind"] + " · " + target["label"], after=value,
                        visual=dict(target=target["id"], revision=catalog["revision"], effect=effect), **extra)

        edits = [edit(body, "background", "#D2F2EC", all_pages=True),
                 edit(heading, "content", "Программа занятий"),
                 edit(heading, "text", "#152F43")]
        card = dict(title="Изменения сайта", page="Все страницы", change="Изменить фон и заголовок",
                    expected_result="Показаны все перечисленные правки", acceptance_checks=["Проверить фон и заголовок"],
                    before="Выбранные элементы", after="Правок: 3", operation="visual", scope_change=True,
                    answers={q: "Проверить новые фон и заголовок" for q in created["questions"]}, visual_edits=edits)
        self.send(path + "/save", {**card, "visual_edits": [*edits, edits[0]]}, 422)
        saved = self.send(path + "/save", card)
        self.assertEqual(len(saved["visual_edits"]), 3)
        self.assertEqual(len(saved["versions"][-1]["card"]["visual_edits"]), 3)
        self.send(path + "/clarify", {"message": "Случайное уточнение"}, 409)
        after_blocked = self.client.get("/api/tasks" + path).json()
        self.assertEqual(len(after_blocked["visual_edits"]), 3)
        self.send(path + "/confirm", card)
        proposed = self.send(path + "/run", {})
        self.assertEqual(proposed["status"], "review")
        attempt = proposed["attempts"][-1]
        diffs = {item["path"]: item for item in attempt["file_diffs"]}
        self.assertEqual(set(diffs), {p["name"] for p in catalog["pages"]})
        for item in diffs.values():
            self.assertIn("background-color: #D2F2EC", item["after"])
            self.assertNotIn("background-color: #D2F2EC", item["before"])
        self.assertIn("<h1>Программа занятий</h1>", diffs["index.html"]["after"])
        self.assertIn("color: #152F43", diffs["index.html"]["after"])
        reviewed = self.send(path + f"/{attempt['id']}/review", {})
        self.assertTrue(all(check["passed"] for check in reviewed["checks"]))
        self.send(path + f"/{attempt['id']}/accept", {"token": reviewed["token"]}, 409)
        accepted = self.send(path + f"/{attempt['id']}/accept",
                             {"token": reviewed["token"], "reviewed_files": list(diffs)})
        self.assertEqual(accepted["status"], "accepted")
        undo = self.send(path + "/rollback/preview")
        self.assertEqual({item["path"] for item in undo["file_diffs"]}, set(diffs))
        self.send(path + "/rollback/confirm", {"stage_id": undo["stage_id"]})

    def test_free_chat_continues_after_reject_and_edit_preserving_visual_edits(self):
        created = self.send("", {"text": "Нужно поправить оформление каталога.", "request_mode": "free"})
        tid = created["id"]
        path = f"/{tid}"
        initial = self.send(path + "/dialogue", {"message": ""})
        self.assertEqual(len(initial["dialogue"]), 1)

        catalog = self.client.get(f"/api/tasks/{tid}/elements?unified=true").json()
        page = next(p for p in catalog["pages"] if p["name"] == "index.html")
        body = next(item for item in page["targets"] if item["selector"] == "body")
        heading = next(item for item in page["targets"]
                       if item.get("content") == "Каталог занятий" and item["kind"] == "Заголовок")

        edits = [
            dict(page=page["title"], before=body["kind"] + " · " + body["label"], after="#E6F4F1",
                 visual=dict(target=body["id"], revision=catalog["revision"], effect="background")),
            dict(page=page["title"], before=heading["kind"] + " · " + heading["label"], after="#112233",
                 visual=dict(target=heading["id"], revision=catalog["revision"], effect="text")),
        ]
        card = dict(
            title="Изменения сайта", page=page["title"], change="Обновить фон и цвет заголовка",
            expected_result="Видны новый фон и цвет заголовка", acceptance_checks=["Проверить фон и заголовок"],
            before="Выбранные элементы", after="Правок: 2", operation="visual", scope_change=True,
            answers={q: "Проверить фон и заголовок" for q in created["questions"]}, visual_edits=edits,
        )
        self.send(path + "/save", card)
        self.send(path + "/confirm", card)
        proposed = self.send(path + "/run", {})
        attempt_id = proposed["attempts"][-1]["id"]
        rejected = self.send(path + f"/{attempt_id}/reject", {"comment": "Нужен другой оттенок фона."})
        self.assertEqual(rejected["status"], "rejected")

        reopened = self.send(path + "/edit", {})
        self.assertEqual(reopened["status"], "draft")
        self.assertEqual(len(reopened["visual_edits"]), 2)

        continued = self.send(path + "/dialogue", {"message": "Хочу сделать фон чуть темнее"})
        self.assertEqual(continued["status"], "draft")
        self.assertEqual(len(continued["dialogue"]), 2)
        self.assertEqual(continued["dialogue"][-1]["message"], "Хочу сделать фон чуть темнее")
        self.assertTrue(continued["dialogue"][-1]["response"].strip())
        self.assertEqual(len(continued["visual_edits"]), 2)

        # Single manual visual edit also allows continuing free chat after reject + edit
        single_task = self.send("", {"text": "Покрасить заголовок.", "request_mode": "free"})
        spath = f"/{single_task['id']}"
        single_card = dict(
            title="Цвет текста · Каталог занятий", page=page["title"],
            change="Заголовок · Каталог занятий. Цвет текста — #112233.",
            expected_result="Каталог. Цвет текста — #112233.", acceptance_checks=["Цвет текста — #112233."],
            before="Заголовок · Каталог занятий", after="#112233", operation="visual", scope_change=True,
            visual=dict(target=heading["id"], revision=catalog["revision"], effect="text"),
            answers={q: "Покрасить заголовок" for q in single_task["questions"]},
        )
        self.send(spath + "/save", single_card)
        self.send(spath + "/confirm", single_card)
        sprop = self.send(spath + "/run", {})
        self.send(spath + f"/{sprop['attempts'][-1]['id']}/reject", {"comment": "Слишком тёмный цвет."})
        self.send(spath + "/edit", {})
        scont = self.send(spath + "/dialogue", {"message": "Давай лучше светло-синий"})
        self.assertEqual(scont["status"], "draft")
        self.assertEqual(scont["dialogue"][-1]["message"], "Давай лучше светло-синий")
        self.assertEqual(scont["visual"]["effect"], "text")

    def test_targets_include_card_context_for_duplicate_buttons(self):
        from app.services.visual import targets

        static_files = {
            "index.html": (
                "<html><head></head><body>"
                "<article><h2>Курс А</h2><a class='button' href='a.html'>Подробнее</a></article>"
                "<article><h2>Курс Б</h2><a class='button' href='b.html'>Подробнее</a></article>"
                "</body></html>"
            )
        }
        buttons = [item for item in targets(static_files, "index.html") if item["kind"] == "Кнопка"]
        self.assertEqual([b.get("context") for b in buttons], ["Курс А", "Курс Б"])

        created = self.send("", {"text": "Проверить контекст кнопок каталога."})
        resp = self.client.get(f"/api/tasks/{created['id']}/elements?unified=true")
        self.assertEqual(resp.status_code, 200, resp.text[:350])
        catalog = resp.json()
        idx_page = next(p for p in catalog["pages"] if p["name"] == "index.html")
        cat_buttons = [item for item in idx_page["targets"] if item["kind"] == "Кнопка" and item.get("lesson_id")]
        self.assertTrue(len(cat_buttons) >= 2)
        self.assertTrue(all(b.get("context") and " · " in b["label"] for b in cat_buttons))

    def test_strict_mode_acceptance_checks_validation_and_persistence(self):
        from app.services.chat_plan import merge_acceptance_checks

        # Empty or whitespace-only acceptance_checks submitted in strict mode are rejected (422)
        self.send("", {"text": "Изменить подпись кнопки.", "request_mode": "strict", "acceptance_checks": []}, 422)
        self.send("", {"text": "Изменить подпись кнопки.", "request_mode": "strict", "acceptance_checks": ["   "]}, 422)
        # Forbidden commands inside criteria are blocked
        self.send("", {"text": "Изменить цвет.", "request_mode": "strict", "acceptance_checks": ["Удали старые файлы"]}, 422)
        # Valid strict criteria are trimmed, deduplicated, and persisted on the task
        created = self.send("", {
            "text": "В каталоге на всех карточках вместо «Далее» напишите «Перейти».",
            "request_mode": "strict",
            "acceptance_checks": ["  На карточках кнопка «Перейти»  ", "Ссылки сохранены", "на карточках кнопка «перейти»"],
        })
        self.assertEqual(created["acceptance_checks"], ["На карточках кнопка «Перейти»", "Ссылки сохранены"])
        fetched = self.client.get(f"/api/tasks/{created['id']}").json()
        self.assertEqual(fetched["acceptance_checks"], ["На карточках кнопка «Перейти»", "Ссылки сохранены"])
        # Free mode does not block empty acceptance_checks on creation
        free_task = self.send("", {"text": "Поменять заголовок.", "request_mode": "free", "acceptance_checks": []})
        self.assertEqual(free_task["request_mode"], "free")
        # chat_plan preserves explicit operator checks and falls back to defaults when empty
        self.assertEqual(merge_acceptance_checks(["Мой критерий"], ["Дефолт"]), ["Мой критерий"])
        self.assertEqual(merge_acceptance_checks([], ["Дефолт"]), ["Дефолт"])

    def test_strict_mode_supports_full_visual_capabilities(self):
        # 1. Style (background color on main page) auto-planned in strict mode and confirmable
        style_task = self.send("", {
            "text": "На главной странице сделать задний фон #FCE7F3",
            "request_mode": "strict",
            "acceptance_checks": ["Фон главной страницы стал #FCE7F3"],
        })
        self.assertEqual(style_task["request_mode"], "strict")
        self.assertEqual(style_task["operation"], "visual")
        self.assertEqual(style_task["visual"]["effect"], "background")
        self.assertEqual(style_task["after"], "#FCE7F3")
        self.assertEqual(style_task["acceptance_checks"], ["Фон главной страницы стал #FCE7F3"])
        self.assertEqual(style_task["unresolved_critical_questions"], [])
        confirm_keys = ("title", "page", "change", "expected_result", "acceptance_checks", "answers", "before", "after", "operation", "visual")
        confirmed_style = self.send(f"/{style_task['id']}/confirm", {k: style_task[k] for k in confirm_keys})
        self.assertEqual(confirmed_style["status"], "confirmed")

        # 2. Content (heading text) auto-planned in strict mode
        content_task = self.send("", {
            "text": "На главной странице заменить заголовок «Каталог занятий» на «Учебный центр»",
            "request_mode": "strict",
        })
        self.assertEqual(content_task["operation"], "visual")
        self.assertEqual(content_task["visual"]["effect"], "content")
        self.assertEqual(content_task["after"], "Учебный центр")
        confirmed_content = self.send(f"/{content_task['id']}/confirm", {k: content_task[k] for k in confirm_keys})
        self.assertEqual(confirmed_content["status"], "confirmed")

        # 3. Move (heading alignment) auto-planned in strict mode
        move_task = self.send("", {
            "text": "На главной странице переместить заголовок «Каталог занятий» по центру",
            "request_mode": "strict",
        })
        self.assertEqual(move_task["operation"], "visual")
        self.assertEqual(move_task["visual"]["effect"], "move")
        self.assertIn("по центру", move_task["after"].casefold())
        confirmed_move = self.send(f"/{move_task['id']}/confirm", {k: move_task[k] for k in confirm_keys})
        self.assertEqual(confirmed_move["status"], "confirmed")

        # 4. New block (note) auto-planned in strict mode
        block_task = self.send("", {
            "text": "Добавить объявление после заголовка «Каталог занятий» на главной: Занятия идут всю неделю",
            "request_mode": "strict",
        })
        self.assertEqual(block_task["operation"], "visual")
        self.assertEqual(block_task["visual"]["effect"], "block")
        self.assertEqual(block_task["visual"]["layout"], "note")
        confirmed_block = self.send(f"/{block_task['id']}/confirm", {k: block_task[k] for k in confirm_keys})
        self.assertEqual(confirmed_block["status"], "confirmed")

        # 5. Background image auto-planned in strict mode
        png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
               b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0"
               b"\x00\x00\x00\x00IEND\xaeB`\x82")
        pid = style_task["project_id"]
        up = self.client.post(f"/api/projects/{pid}/assets", files={"file": ("bg-strict.png", png, "image/png")})
        self.assertEqual(up.status_code, 201)
        asset_path = up.json()["path"]
        bg_task = self.send("", {
            "text": f"Поставить фото {asset_path} на фон главной страницы",
            "request_mode": "strict",
        })
        self.assertEqual(bg_task["operation"], "visual")
        self.assertEqual(bg_task["visual"]["effect"], "background-image")
        self.assertEqual(bg_task["after"], asset_path)
        confirmed_bg = self.send(f"/{bg_task['id']}/confirm", {k: bg_task[k] for k in confirm_keys})
        self.assertEqual(confirmed_bg["status"], "confirmed")

    def test_strict_mode_dialogue_and_contextual_questions(self):
        # Short / vague input produces tailored questions
        vague = self.send("", {"text": "по", "request_mode": "strict"})
        self.assertEqual(vague["request_mode"], "strict")
        self.assertTrue(vague["questions"])
        vague_labels = list(vague["question_labels"].values())
        self.assertTrue(any("странице" in q.casefold() for q in vague_labels), vague_labels)

        # Color/style request produces color-specific questions
        color_req = self.send("", {"text": "Хочу поменять цвет", "request_mode": "strict"})
        color_labels = list(color_req["question_labels"].values())
        self.assertTrue(any("цвет" in q.casefold() or "фон" in q.casefold() for q in color_labels), color_labels)

        # Strict mode supports /dialogue to chat and update the draft
        after_chat = self.send(f"/{vague['id']}/dialogue", {
            "message": "На главной странице сделать задний фон #FCE7F3",
        })
        self.assertTrue(after_chat["dialogue"])
        self.assertEqual(after_chat["operation"], "visual")
        self.assertEqual(after_chat["visual"]["effect"], "background")
        self.assertEqual(after_chat["after"], "#FCE7F3")

        # Direct manual strict card confirmation without VisualPicker or Qwen chat
        manual = self.send("", {"text": "h", "request_mode": "strict"})
        self.assertEqual(manual["operation"], "label")
        confirmed_manual = self.send(f"/{manual['id']}/confirm", {
            "title": "Розовый фон главной",
            "page": "Каталог",
            "change": "На главной странице сделать задний фон #FCE7F3",
            "expected_result": "Фон главной страницы стал #FCE7F3",
            "acceptance_checks": ["Фон главной страницы стал #FCE7F3"],
            "answers": {q: "На главной странице сделать задний фон #FCE7F3" for q in manual["questions"]},
            "before": "",
            "after": "",
            "operation": "label",
        })
        self.assertEqual(confirmed_manual["status"], "confirmed")
        self.assertEqual(confirmed_manual["operation"], "visual")
        self.assertEqual(confirmed_manual["visual"]["effect"], "background")
        self.assertEqual(confirmed_manual["after"], "#FCE7F3")

        # Multi-page manual strict card confirmation (arbitrary subset of pages)
        multi = self.send("", {"text": "сделай класно", "request_mode": "strict"})
        confirmed_multi = self.send(f"/{multi['id']}/confirm", {
            "title": "Фон на трёх страницах",
            "page": "Каталог, Запись, О центре",
            "change": "Сделать задний фон #FCE7F3",
            "expected_result": "На выбранных страницах фон #FCE7F3",
            "acceptance_checks": ["Фон стал #FCE7F3 на всех выбранных страницах"],
            "answers": {q: "Сделать задний фон #FCE7F3" for q in multi["questions"]},
            "before": "",
            "after": "",
            "operation": "label",
        })
        self.assertEqual(confirmed_multi["status"], "confirmed")
        self.assertEqual(confirmed_multi["operation"], "visual")
        self.assertEqual(len(confirmed_multi["visual_edits"]), 1)
        self.assertEqual(set(confirmed_multi["files"]), {"index.html", "signup.html", "about.html"})

        # visual.py resolve_selected_pages & resolve() accept multi-page lists and 'Все страницы'
        from app.services.visual import options as visual_options, resolve, resolve_selected_pages
        from app.services.checked import live
        site_files = live("open-city")
        self.assertEqual(resolve_selected_pages("Каталог, Запись", site_files), ["index.html", "signup.html"])
        self.assertEqual(set(resolve_selected_pages("Все страницы", site_files)), {"index.html", "lesson.html", "signup.html", "about.html"})
        cat = visual_options(site_files)
        idx_page = next(p for p in cat["pages"] if p["name"] == "index.html")
        body_item = next(it for it in idx_page["targets"] if it["selector"] == "body")
        resolved_name, _ = resolve({
            "page": "Каталог, Запись",
            "before": f"{body_item['kind']} · {body_item['label']}",
            "visual": {"target": body_item["id"], "revision": cat["revision"], "effect": "background"},
        }, site_files)
        self.assertEqual(resolved_name, "index.html")

    def test_image_placement_before_align_width_offset_and_replace(self):
        from app.services.visual import targets, visual_html

        files = {
            "index.html": '<!doctype html><html><head></head><body><main><h1>Каталог</h1><img src="assets/old.png" alt="Старое фото"><p>Текст</p></main></body></html>',
            "assets/old.png": b"old",
            "assets/new.png": b"new",
        }
        items = targets(files, "index.html")
        h1 = next(it for it in items if it["selector"].endswith("h1:nth-of-type(1)"))
        img = next(it for it in items if it["kind"] == "Изображение")
        self.assertTrue(img.get("canReplace"))

        # 1. Insert BEFORE h1 with center align, 60% width, and free offset
        card_before = {
            "files": ["index.html"],
            "after": "assets/new.png",
            "visual": {
                "target": h1["id"],
                "effect": "image",
                "placement": "before",
                "align": "center",
                "width": 60,
                "offset_x": 12,
                "offset_y": -8,
            },
        }
        out_before = visual_html(card_before, files, ("index.html", h1))["index.html"]
        self.assertLess(out_before.index('src="assets/new.png"'), out_before.index("<h1>Каталог</h1>"))
        self.assertIn("width:60%", out_before)
        self.assertIn("margin-left:auto;margin-right:auto", out_before)
        self.assertIn("position:relative;left:12px;top:-8px", out_before)

        # 2. Replace existing <img> src and apply right align
        card_replace = {
            "files": ["index.html"],
            "after": "assets/new.png",
            "visual": {
                "target": img["id"],
                "effect": "image",
                "placement": "replace",
                "align": "right",
                "width": 50,
            },
        }
        out_replace = visual_html(card_replace, files, ("index.html", img))["index.html"]
        self.assertNotIn("assets/old.png", out_replace)
        self.assertIn('src="assets/new.png"', out_replace)
        self.assertIn("margin-left:auto;margin-right:0", out_replace)
        self.assertIn("width:50%", out_replace)

        # 3. background-image with copies across multiple pages (T-35)
        multi_files = {
            "index.html": '<!doctype html><html><head></head><body><main><h1>Заголовок</h1></main></body></html>',
            "about.html": '<!doctype html><html><head></head><body><main><h1>Заголовок</h1></main></body></html>',
            "assets/bg.png": b"bg",
        }
        h1_idx = next(it for it in targets(multi_files, "index.html") if it["selector"].endswith("h1:nth-of-type(1)"))
        h1_abt = next(it for it in targets(multi_files, "about.html") if it["selector"].endswith("h1:nth-of-type(1)"))
        bg_copies_out = visual_html({
            "files": ["index.html", "about.html"],
            "after": "assets/bg.png",
            "visual": {"target": h1_idx["id"], "copies": [h1_abt["id"]], "effect": "background-image"},
        }, multi_files, ("index.html", h1_idx))
        self.assertIn('background-image: url("assets/bg.png")', bg_copies_out["index.html"])
        self.assertIn('background-image: url("assets/bg.png")', bg_copies_out["about.html"])

    def test_move_supports_form_fields_notice_footer_and_images(self):
        from app.services.placement import add_placements, move_html
        from app.services.visual import targets

        files = {
            "signup.html": (
                '<!doctype html><html><head></head><body>'
                '<div class="notice">Учебный сайт</div>'
                '<main><h1>Запись</h1><img src="assets/a.png" alt="Баннер">'
                '<form id="signup"><label for="code">Учебный код</label>'
                '<input id="code" type="text"></form></main>'
                '<footer>© 2026</footer></body></html>'
            ),
            "assets/a.png": b"img",
        }
        items = targets(files, "signup.html")
        add_placements(files["signup.html"], items)
        for kind in ("Объявление", "Изображение", "Подпись поля", "Поле формы", "Подвал"):
            el = next(it for it in items if it["kind"] == kind)
            self.assertIn("move", el, f"{kind} should be movable")
            moved = move_html(files["signup.html"], items, el, "Слева 24px, сверху 16px")
            self.assertIn('data-at="Слева 24px, сверху 16px"', moved)

    def test_p0_security_guards_forbidden_and_catalog_braces(self):
        from agent.cards import Blocked, forbidden
        from app.services.visual import _update_catalog_js

        # Expanded forbidden policy catches Russian inflections and deploy/command phrasing
        for phrase in ("опубликовать сайт", "деплой на прод", "запусти команду ls", "выполни  команду"):
            self.assertTrue(forbidden(phrase), phrase)
        # /clarify rejects forbidden replies
        created = self.send("", {"text": "Сделайте кнопку заметнее."})
        self.send(f"/{created['id']}/clarify", {"message": "Опубликовать на продакшн"}, 409)
        # Catalog JS update rejects curly braces so JSON/regex parsing cannot be corrupted
        sample_js = 'const LESSONS = [{ id: 1, title: "Курс", date: "Пн", room: "Зал", price: 0 }];'
        with self.assertRaises(Blocked):
            _update_catalog_js(sample_js, [1], "title", "Курс } сломан")

    def test_style_and_catalog_button_support_multiple_copies(self):
        created = self.send("", {"text": "Перекрасить и переименовать выбранные кнопки каталога."})
        path = f"/{created['id']}"
        catalog = self.client.get(f"/api/tasks{path}/elements?unified=true").json()
        page = next(p for p in catalog["pages"] if p["name"] == "index.html")
        btns = [item for item in page["targets"] if item["kind"] == "Кнопка" and item.get("lesson_id") is not None]
        self.assertGreaterEqual(len(btns), 3)
        chosen = [btns[0]["id"], btns[1]["id"], btns[2]["id"]]

        # Style effect with multiple copies requires approved_targets and applies combined CSS selector
        style_card = dict(
            title="Цвет фона · Кнопки", page=page["title"],
            change="Изменить цвет фона у 3 кнопок", expected_result="3 кнопки зелёные",
            acceptance_checks=["Цвет #15803D у трёх выбранных кнопок"],
            before="Кнопка · " + btns[0]["label"], after="#15803D", operation="visual", scope_change=True,
            visual=dict(target=chosen[0], copies=chosen[1:], revision=catalog["revision"], effect="background"),
            answers={q: "Перекрасить 3 кнопки" for q in created["questions"]},
        )
        self.send(path + "/confirm", style_card, 409)
        self.send(path + "/confirm", {**style_card, "approved_targets": chosen})
        proposed = self.send(path + "/run", {})
        self.assertEqual(proposed["status"], "review")
        after_html = proposed["attempts"][-1]["file_diffs"][0]["after"]
        for b in btns[:3]:
            self.assertIn(b["selector"], after_html)
        self.assertIn("background-color: #15803D !important;", after_html)
        self.assertEqual(len(proposed["locations"]["index.html"]), 3)

        # Multi-copy content on catalog buttons updates all chosen lesson IDs
        self.send(path + f"/{proposed['attempts'][-1]['id']}/reject", {"comment": "Теперь заменим текст."})
        self.send(path + "/edit", {})
        content_card = dict(
            style_card,
            title="Изменить текст · Кнопки",
            change="Заменить текст у 3 кнопок на «Записаться»",
            expected_result="На 3 кнопках написано «Записаться»",
            after="Записаться",
            visual=dict(target=chosen[0], copies=chosen[1:], revision=catalog["revision"], effect="content"),
            approved_targets=chosen,
        )
        self.send(path + "/confirm", content_card)
        proposed2 = self.send(path + "/run", {})
        self.assertEqual(proposed2["status"], "review")
        after_html2 = proposed2["attempts"][-1]["file_diffs"][0]["after"]
        for lid in (btns[0]["lesson_id"], btns[1]["lesson_id"], btns[2]["lesson_id"]):
            self.assertIn(f'"{lid}": "Записаться"', after_html2)

    def test_delete_project_asset_guard_and_git_commit(self):
        project_id = self.client.get("/api/home").json()["active_project_id"]
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2dIAAAAASUVORK5CYII="
        )
        up = self.client.post(
            f"/api/projects/{project_id}/assets",
            files={"file": ("sample.png", png, "image/png")},
        )
        self.assertEqual(up.status_code, 201, up.text)
        rel_path = up.json()["path"]

        # Non-image and path traversal rejected; missing image returns 404
        r_html = self.client.delete(f"/api/projects/{project_id}/assets", params={"path": "index.html"})
        self.assertEqual(r_html.status_code, 422)
        r_trav = self.client.delete(f"/api/projects/{project_id}/assets", params={"path": "../evil.png"})
        self.assertIn(r_trav.status_code, (400, 422))
        r_404 = self.client.delete(f"/api/projects/{project_id}/assets", params={"path": "assets/missing.png"})
        self.assertEqual(r_404.status_code, 404)

        # Valid deletion removes file from project and records a Git commit
        deleted = self.client.delete(f"/api/projects/{project_id}/assets", params={"path": rel_path})
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertEqual(deleted.json()["path"], rel_path)
        self.assertTrue(deleted.json()["commit_hash"])
        proj_files = self.client.get(f"/api/projects/{project_id}").json()["files"]
        self.assertNotIn(rel_path, proj_files)
        # Deleting again returns 404
        r_again = self.client.delete(f"/api/projects/{project_id}/assets", params={"path": rel_path})
        self.assertEqual(r_again.status_code, 404)

    def test_visual_batch_keeps_target_after_inserting_section(self):
        from app.services.visual import compile_visual_batch, options

        files = {"index.html": "<html><head></head><body><h1>Заголовок</h1>"
                               "<section><p>Выбранный текст</p></section></body></html>"}
        catalog = options(files)
        page = catalog["pages"][0]
        heading = next(item for item in page["targets"] if item["kind"] == "Заголовок")
        target = next(item for item in page["targets"] if item["label"] == "Выбранный текст")
        edits = [
            dict(page=page["title"], before="Заголовок · Заголовок", after="Объявление\nНовая строка",
                 visual=dict(target=heading["id"], revision=catalog["revision"], effect="block", layout="note")),
            dict(page=page["title"], before="Текст · Выбранный текст", after="#123456",
                 visual=dict(target=target["id"], revision=catalog["revision"], effect="text")),
        ]
        result = compile_visual_batch(edits, files)["index.html"]
        self.assertIn("section:nth-of-type(2) > p:nth-of-type(1)) { color: #123456", result)

    def test_visual_batch_styles_only_checked_pages_and_lessons(self):
        created = self.send("", {"text": "Перекрасить текст и контур нескольких страниц."})
        path = f"/{created['id']}"
        catalog = self.client.get(f"/api/tasks{path}/elements?unified=true").json()
        self.assertEqual([lesson["id"] for lesson in catalog["lessons"]], list(range(1, 7)))
        page = next(item for item in catalog["pages"] if item["name"] == "index.html")
        body = next(item for item in page["targets"] if item["selector"] == "body")

        def style(effect, value, *refs):
            return dict(page=page["title"], before=body["kind"] + " · " + body["label"], after=value,
                        visual=dict(target=body["id"], revision=catalog["revision"], effect=effect), pages=list(refs))

        edits = [style("text", "#152F43", "index.html", "lesson.html?id=2"),
                 style("frame", "#5C3077", "lesson.html?id=3"),
                 style("background", "#D2F2EC", "about.html", "lesson.html?id=2")]
        card = dict(title="Оформление страниц", page="Несколько страниц", change="Изменить фон, текст и контур",
                    expected_result="Обновлено оформление выбранных страниц", acceptance_checks=["Проверить цвета"],
                    before="Выбранные страницы", after="Правок: 3", operation="visual", scope_change=True,
                    answers={q: "Проверить оформление выбранных страниц" for q in created["questions"]}, visual_edits=edits)
        for invalid in [[], ["lesson.html?id=99"], ["lesson.html?id=2", "lesson.html?id=2"]]:
            self.send(path + "/save", {**card, "visual_edits": [{**edits[0], "pages": invalid}]}, 422)
        self.send(path + "/save", {**card, "visual_edits": [*edits, style("text", "#123456", "lesson.html?id=2")]}, 422)
        self.send(path + "/confirm", card)
        proposed = self.send(path + "/run", {})
        self.assertEqual(proposed["status"], "review")
        self.assertEqual(proposed["locations"]["lesson.html?id=2"], ["body"])
        self.assertEqual(proposed["locations"]["lesson.html?id=3"], ["body"])
        self.assertNotIn("lesson.html?id=1", proposed["locations"])
        attempt = proposed["attempts"][-1]
        diffs = {item["path"]: item["after"] for item in attempt["file_diffs"]}
        self.assertEqual(set(diffs), {"index.html", "lesson.html", "about.html"})
        self.assertIn(":where(body, body *) { color: #152F43", diffs["index.html"])
        self.assertIn(":where(body) { background-color: #D2F2EC", diffs["about.html"])
        lesson_two = 'body:has(#lesson > a[href$="?lesson=2"])'
        lesson_three = 'body:has(#lesson > a[href$="?lesson=3"])'
        self.assertIn(f":where({lesson_two}, {lesson_two} *) {{ color: #152F43", diffs["lesson.html"])
        self.assertIn(f":where({lesson_three}) {{ outline: 3px solid #5C3077", diffs["lesson.html"])
        self.assertIn(f":where({lesson_two}) {{ background-color: #D2F2EC", diffs["lesson.html"])
        reviewed = self.send(path + f"/{attempt['id']}/review", {})
        self.assertTrue(all(check["passed"] for check in reviewed["checks"]))

    def test_visual_batch_all_pages_skips_background_already_applied(self):
        from app.services.visual import compile_visual_batch, options

        original = "<html><head></head><body><h1>Заголовок</h1></body></html>"
        files = {"index.html": original, "about.html": original}
        catalog = options(files)
        page = catalog["pages"][0]
        body = next(item for item in page["targets"] if item["selector"] == "body")
        edit = dict(page=page["title"], before=body["kind"] + " · " + body["label"], after="#123456",
                    visual=dict(target=body["id"], revision=catalog["revision"], effect="background"))
        files.update(compile_visual_batch([edit], files))
        edit["all_pages"] = True
        edit["visual"]["revision"] = options(files)["revision"]
        updated = compile_visual_batch([edit], files)
        self.assertEqual(updated, {"about.html": files["index.html"]})

    def test_chat_archive_keeps_task_and_restores_sidebar_entry(self):
        created = self.send("", {"text": "В каталоге замените подпись «Далее» на «Перейти»."})
        tid = created["id"]
        path = f"/{tid}"
        home_url = f"/api/home?project_id={created['project_id']}"
        details_url = f"/api/tasks/{tid}"

        for _ in range(2):
            self.assertEqual(self.send(path + "/archive", {"archived": True}), {"archived": True})
        lists = self.client.get(home_url).json()
        self.assertNotIn(tid, [task["id"] for task in lists["tasks"]])
        archived = [task for task in lists["archived_tasks"] if task["id"] == tid]
        self.assertEqual(len(archived), 1)
        self.assertEqual(archived[0]["status"], created["status"])
        self.assertEqual(self.client.get(details_url).json(), created)

        self.assertEqual(self.send(path + "/archive", {"archived": False}), {"archived": False})
        lists = self.client.get(home_url).json()
        self.assertIn(tid, [task["id"] for task in lists["tasks"]])
        self.assertEqual(lists["archived_tasks"], [])

    def test_chat_photo_can_be_placed_or_used_as_background(self):
        image = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl6e8sAAAAASUVORK5CYII="
        )
        cabinet = self.client.get("/api/home").json()
        project = cabinet["active_project_id"]
        upload = self.client.post(f"/api/projects/{project}/assets", files={"file": ("photo.png", image, "image/png")})
        self.assertEqual(upload.status_code, 201, upload.text)
        photo = upload.json()["path"]
        self.send("", {"photo": "assets/missing.png"}, 409)

        background = self.send("", {"photo": photo})
        self.assertEqual(background["request_photo"], photo)
        self.assertEqual(background["request_mode"], "free")
        route = f"/{background['id']}"
        initial = self.send(route + "/dialogue", {"message": ""})
        self.assertIn("Куда поставить фото", initial["dialogue"][-1]["response"])
        background = self.send(route + "/dialogue", {"message": "На фон главной страницы"})
        self.assertEqual(background["visual"]["effect"], "background-image")
        self.assertEqual(background["after"], photo)
        self.assertEqual(background["unresolved_critical_questions"], [])

        keys = ("title", "page", "change", "expected_result", "acceptance_checks", "answers", "before", "after",
                "operation", "visual", "scope_change")
        self.send(route + "/confirm", {key: background[key] for key in keys})
        preview = self.send(route + "/run", {})
        self.assertEqual(preview["status"], "review")
        change = preview["attempts"][-1]["file_diffs"][0]
        self.assertIn(f'background-image: url("{photo}")', change["after"])
        self.assertNotIn(photo, change["before"])
        self.assertNotIn(photo, self.client.get(cabinet["preview"] + background["live_preview_url"]).text)

        placed = self.send("", {"text": "Вставь фото под заголовком «Каталог занятий»", "request_mode": "free"})
        route = f"/{placed['id']}"
        placed = self.send(route + "/dialogue", {"photo": photo, "message": ""})
        self.assertEqual(placed["dialogue"][-1]["photo"], photo)
        self.assertEqual(placed["visual"]["effect"], "image")
        self.send(route + "/confirm", {key: placed[key] for key in keys})
        inserted = self.send(route + "/run", {})
        self.assertEqual(inserted["status"], "review")
        self.assertIn(f'</h1><img src="{photo}"', inserted["attempts"][-1]["file_diffs"][0]["after"])

    def test_conversation_order_and_gates(self):
        for phrase,new in [('На главной вместо далее хочу видеть открыть карточку','открыть карточку'),
                           ('Кнопку Далее на главной переименуй в Подробнее','Подробнее')]:
            t=self.send('',dict(text=phrase,request_mode='free'))
            path='/'+str(t['id'])
            result=dict(page='на главной',element='Далее',label=new,background='',question='')
            with patch.object(self.editor,'mode','local-qwen3:8b'), patch.object(
                    self.editor,'generate',create=True,return_value=result) as generate, patch.object(
                    self.editor,'propose') as edit:
                t=self.send(path+'/dialogue',dict(message=''))
                self.assertEqual(generate.call_args.args[1],{'messages':[phrase]})
                self.assertEqual((t['before'],t['after']),('Далее',new[0].upper()+new[1:]))
                self.assertEqual(t['unresolved_critical_questions'],[])
                self.send(path+'/run',{},409)
                edit.assert_not_called()
        self.create()
        self.send(self.path+'/dialogue',dict(message='любой'),409)

    def test_free_offline_word_and_answer_order(self):
        for phrase in ('На главной вместо далее хочу видеть открыть карточку',
                       'Кнопку Далее на главной переименуй в открыть карточку'):
            t=self.send('',dict(text=phrase,request_mode='free'))
            t=self.send('/'+str(t['id'])+'/dialogue',dict(message=''))
            self.assertEqual(t['after'],'Открыть карточку')
        t=self.send('',dict(text='Можно сделать кнопку заметнее?',request_mode='free'))
        path='/'+str(t['id'])+'/dialogue'
        self.send(path,dict(message=''))
        t=self.send(path,dict(message='Синий фон кнопки Далее'))
        self.assertFalse(t['page'])
        self.assertTrue(t['unresolved_critical_questions'])
        t=self.send(path,dict(message='на главной'))
        self.assertEqual((t['page'],t['after']),('Каталог','#1D4ED8'))
        self.assertFalse(t['unresolved_critical_questions'])

    def test_chat_tools_and_confirmation_gate(self):
        for phrase,tool in [
                ('Добавьте таблицу под заголовком «Каталог занятий».','table'),
                ('Добавьте раздел FAQ','faq'), ('Добавьте сетку карточек услуг','cards'),
                ('Добавьте список правил','list'), ('Добавьте объявление','note'),
                ('Измените подпись «Вход»','content'), ('Вставьте фотографию','image'),
                ('Перенесите абзац','move'), ('Измените цвет заголовка','style'),
                ('Синхронизируйте таблицу с календарём','ask')]:
            t=self.send('',dict(text=phrase,request_mode='free'))
            path='/'+str(t['id'])
            with patch.object(self.editor,'propose') as editor:
                t=self.send(path+'/dialogue',dict(message=''))
                self.assertEqual(t['dialogue'][-1]['tool'],tool)
                self.assertIsNone(t['visual'])
                self.assertEqual(t['status'],'draft')
                if tool=='table':
                    self.assertIn('строки',t['dialogue'][-1]['response'])
                    t=self.send(path+'/dialogue',dict(message='Среда 10–18; Суббота 10–20'))
                    self.assertIn('Среда | 10–18\nСуббота | 10–20',t['after'])
                self.send(path+'/run',{},409)
                editor.assert_not_called()

    def test_automatic_visual_chat(self):
        for phrase,kind,after in [
                ('Добавь на главную таблицу расписания: Среда 10–18; Суббота 10–20','block','Расписание\nСреда | 10–18\nСуббота | 10–20'),
                ('На главной поменяй заголовок на «Расписание»','content','Расписание'),
                ('Замени заголовок «Каталог занятий» на «Программа»','content','Программа'),
                ('Сделай синий фон заголовка «Каталог занятий»','background','#1D4ED8'),
                ('Перенеси заголовок «Каталог занятий» вправо','move','Справа')]:
            t=self.send('',dict(text=phrase,request_mode='free'))
            path='/'+str(t['id'])
            t=self.send(path+'/dialogue',dict(message=''))
            self.assertTrue(t['visual'],t['dialogue'])
            self.assertEqual(t['visual']['effect'],kind)
            self.assertEqual(t['after'],after)
            self.assertEqual(t['files'],['index.html'])
            self.assertFalse(t['attempts'])
            self.send(path+'/run',{},409)
            if kind=='content':
                self.send(path+'/dialogue',dict(message='Да!'),409)
                t=self.send(path+'/dialogue',dict(message='Афиша'))
                self.assertEqual(t['after'],'Афиша')
            keys=('title','page','change','expected_result','acceptance_checks','answers','before','after','operation','visual')
            self.send(path+'/confirm',{k:t[k] for k in keys})
            self.assertEqual(self.send(path+'/run')['status'],'review')

    def test_chat_disambiguation_and_unresolved_data(self):
        t=self.send('',dict(text='Замени «Запись» на «Заявка»',request_mode='free'))
        path='/'+str(t['id'])
        t=self.send(path+'/dialogue',dict(message=''))
        self.assertIn('index.html',t['dialogue'][-1]['response'])
        self.assertFalse(t['visual'])
        t=self.send(path+'/dialogue',dict(message='index.html'))
        self.assertEqual(t['files'],['index.html'])
        self.assertEqual(t['after'],'Заявка')
        t=self.send('',dict(text='Добавь таблицу на главную',request_mode='free'))
        path='/'+str(t['id'])
        for message in ('','не знаю'):
            t=self.send(path+'/dialogue',dict(message=message))
            self.assertFalse(t['visual'])
            self.assertTrue(t['unresolved_critical_questions'])
        t=self.send(path+'/dialogue',dict(message='Вторник 12–18'))
        self.assertIn('Вторник | 12–18',t['after'])

    def test_chat_untrusted_tool_and_offline_fallback(self):
        phrase='Добавьте список правил'
        for result,expected,mode in [({'tool':'execute'},'ask','local-qwen3:8b'),
                                     (None,'list','fallback')]:
            t=self.send('',dict(text=phrase,request_mode='free'))
            path='/'+str(t['id'])
            with patch.object(self.editor,'mode','local-qwen3:8b'), patch.object(
                    self.editor,'generate',create=True,return_value=result) as generate:
                t=self.send(path+'/dialogue',dict(message=''))
                self.assertEqual(generate.call_args.args[1],{'messages':[phrase]})
                last=t['dialogue'][-1]
                self.assertEqual((last['tool'],last['mode']),(expected,mode))
                self.assertEqual(self.client.get('/api/tasks'+path).json()['dialogue'][-1],last)

    def test_free_conversation_persists(self):
        t=self.send('',dict(text='Можно сделать кнопку заметнее?',request_mode='free'))
        path='/'+str(t['id'])
        for message in ('','на главной','Далее','синий фон','красный фон'):
            t=self.send(path+'/dialogue',dict(message=message))
        self.assertEqual((t['page'],t['after'],len(t['dialogue'])),('Каталог','#B91C1C',5))
        self.assertEqual(self.client.get('/api/tasks'+path).json()['dialogue'],t['dialogue'])
        self.send(path+'/dialogue',dict(message='Удали страницу'),409)
        keys=('title','page','change','expected_result','acceptance_checks','answers','before','after','operation')
        self.send(path+'/confirm',{k:t[k] for k in keys})
        self.send(path+'/dialogue',dict(message='синий фон'),409)

    def test_catalog_request_in_plain_russian(self):
        message = 'сделай далее на открыть карточку на главной странице'
        with patch.object(self.editor,'propose') as editor:
            for mode in ('strict','free'):
                t = self.send('',dict(text=message,request_mode=mode))
                self.assertEqual((t['questions'],t['page'],t['before'],t['after']),
                                 ([], 'Каталог', 'Далее', 'Открыть карточку'))
                self.assertEqual(t['source_message'],message)
                self.assertTrue(t['acceptance_checks'])
                self.send('/'+str(t['id'])+'/run',{},409)
            editor.assert_not_called()
        for ambiguous in ('Сделай далее на открыть карточку на главной или в форме',
                          'На главной замени Далее на Подробнее и поменяй цвет',
                          'На главной замени Другое на Подробнее'):
            self.assertTrue(self.send('',dict(text=ambiguous))['questions'])

    def test_rebuild_old_draft_and_repeated_question(self):
        source='сделай далее на открыть карточку на главной странице'
        with patch('app.moderator.catalog_edit',return_value=None):
            t=self.send('',dict(text=source,request_mode='free'))
        path='/'+str(t['id'])
        q1,q2=t['questions']
        duplicate='Какой элемент нужно изменить?'
        with patch.object(self.editor,'mode','local-qwen3:8b'), patch.object(
                self.editor,'generate',create=True,return_value={'q0':duplicate,'q1':'Какой результат нужен?'} ) as generate:
            self.send(path+'/questions',{})
            self.send(path+'/clarify',dict(message='кнопку далее'))
            generate.return_value={'q0':duplicate}
            labels=self.send(path+'/questions',{})['question_labels']
            self.assertNotEqual(labels[q1],labels[q2])
        t=self.send(path+'/clarify',dict(message='кнопку'))['task']
        self.assertEqual((t['before'],t['after']),('Далее','Открыть карточку'))
        self.assertEqual(t['answers'],{q1:'кнопку далее',q2:'кнопку'})
        self.assertNotIn('кнопку',t['acceptance_checks'])

    def test_answers_fill_missing_catalog_fields(self):
        for goal,op,new in [('Синий фон','color','#1D4ED8'),('открыть карточку','label','Открыть карточку')]:
            t=self.send('',dict(text='Сделайте кнопку заметнее',request_mode='free'))
            path='/'+str(t['id'])
            for reply in ['Главная','кнопку далее',goal]:
                t=self.send(path+'/clarify',dict(message=reply))['task']
            self.assertEqual((t['operation'],t['after']),(op,new))
            keys=('title','page','change','expected_result','acceptance_checks','answers','before','after','operation')
            self.send(path+'/confirm',{k:t[k] for k in keys})

    def test_manual_question_edits_keep_confirmation_gate(self):
        card = self.create('На главной сделайте кнопку „Далее“ заметнее')
        saved = self.client.get('/api/tasks'+self.path).json()
        self.assertEqual((card['before'],card['page']),('Далее','Каталог'))
        question, = saved['questions']
        card.update(answers={question:'Синий'}, question_edits={question:'Какой фон нужен?'},
                    extra_questions=['Как проверить контраст?'])
        self.send(self.path+'/confirm',card,409)
        saved = self.send(self.path+'/save',card)
        self.assertEqual(saved['answers'],{})
        self.assertEqual(saved['question_labels'][question],'Какой фон нужен?')
        self.assertEqual(saved['unresolved_critical_questions'],saved['questions'])
        self.send(self.path+'/run',{},409)
        card = self.create("В подвале всех страниц поменять год с 2019 на 2026.")
        saved = self.send(self.path+'/save',dict(card, extra_questions=['Новый год?']))
        self.send(self.path+'/confirm',card,409)
        card.update(answers={'Новый год?':'2030'},after='2030', change='Указать 2030 год',
                    expected_result='2030',acceptance_checks=['Показан 2030 год'])
        self.send(self.path+'/confirm',card)
        proposal=self.send(self.path+'/run')
        self.assertEqual(len(proposal['attempts'][0]['file_diffs']),4)

    def test_checker_bound_to_review(self):
        with patch.object(self.editor,'mode','local-qwen3:8b'), patch.object(
                self.editor,'generate',create=True,return_value={'verdict':'concern','note':'Проверьте подпись.'}) as generate:
            card=self.create()
            self.send(self.path+'/confirm',card)
            t=self.send(self.path+'/run')
            path=self.path+'/'+str(t['attempts'][0]['id'])
            review=self.send(path+'/review')
            self.assertTrue(all(c['passed'] for c in review['checks']))
            self.send(path+'/examine',dict(token='stale'),409)
            result=self.send(path+'/examine',dict(token=review['token']))
            generate.assert_called_once()
            self.assertIn('diff',generate.call_args.args[1])
            self.assertEqual(result['verdict'],'concern')
            restored=self.send(path+'/review')
            self.assertEqual(restored['task']['status'],'review')
            self.assertEqual(restored['opinion'],result)
            self.send(path+'/accept',dict(token=restored['token'],marks=[80]),409)
            self.send(path+'/reject',dict(comment='Уточните результат'))
            self.send(path+'/examine',dict(token=restored['token']),409)

    def test_defense_profile(self):
        from app.moderator import create_app
        from app.services.checked import filter_html
        from agent.editors import Ollama
        # The isolated suite may already contain an imported site. Use route inventory here.
        app=create_app(Ollama(),'testing',defense=True)
        self.assertNotIn('/api/projects/upload',{r.path for r in app.routes})
        model=Ollama()
        with patch.object(model,'generate') as generate:
            from app.services.checked import full_proposal
            old={'index.html':'    <div class="catalog" id="catalog">\n      container.appendChild(card);\n'}
            expected={'index.html':filter_html(old['index.html'],dict(label='Бесплатно',field='price',equals='0'))}
            generate.return_value=expected
            self.assertEqual(full_proposal(model,{'operation':'filter'},old,'',expected),expected)
            self.assertEqual(generate.call_args.args[2],['index.html'])

    def test_qwen_questions_are_advisory(self):
        source = 'На главной странице сделайте кнопку «Далее» заметнее'
        t = self.send('', dict(text=source, request_mode='free'))
        self.assertEqual((t['page'], t['before'], len(t['questions'])), ('Каталог', 'Далее', 1))
        path = '/' + str(t['id'])
        self.send(path+'/questions', {}, 409)
        question = 'Что изменить во внешнем виде кнопки «Далее»?'
        with patch.object(self.editor, 'mode', 'local-qwen3:8b'), patch.object(
                self.editor, 'generate', create=True, return_value={'q0':question}) as generate, patch.object(
                self.editor, 'propose') as edit:
            result = self.send(path+'/questions', {})
            self.assertEqual(generate.call_args.args[1].keys(), {'message','answers','topics'})
            self.assertEqual(result['question_labels'], {t['questions'][0]:question})
            for key in ('status','questions','answers','unresolved_critical_questions','attempts','source_message'):
                self.assertEqual(result[key], t[key])
            self.send(path+'/run', {}, 409)
            generate.return_value = {'q0':'Уже всё сделал.', 'answers':{'a':'да'}}
            self.send(path+'/questions', {}, 502)
            self.assertEqual(self.client.get('/api/tasks'+path).json()['question_labels'],result['question_labels'])
            self.send(path+'/clarify',dict(message='Синий фон'))
            self.send(path+'/questions',{},409)
            edit.assert_not_called()

    def test_qwen_uses_only_saved_replies(self):
        t = self.send('',dict(text='Можно сделать кнопку заметнее?'))
        path = '/' + str(t['id'])
        self.send(path+'/clarify',dict(message='Главная'))
        with patch.object(self.editor,'mode','qwen-api'), patch.object(
                self.editor,'generate',create=True,return_value={'q0':'Что написано на кнопке?', 'q1':'Какой вид нужен?'}) as generate:
            result = self.send(path+'/questions',{})
            self.assertEqual(generate.call_args.args[1]['answers'],{t['questions'][0]:'Главная'})
            self.assertEqual(result['page'],'Каталог')
            self.assertEqual(result['unresolved_critical_questions'],t['questions'][1:])
            blocked = self.send('',dict(text='Удалите страницу'))
            self.send('/'+str(blocked['id'])+'/questions',{},409)
            generate.assert_called_once()

    def test_import_image_clarification_and_restore(self):
        import io, zipfile
        archive = io.BytesIO()
        page = "pages/обзор сайта.html"
        html = '<!doctype html><html><head></head><body><h1>Парк</h1><p>Текст</p></body></html>'
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr(page, html)
            z.writestr("styles.css", "h1{color:navy}")
        result=self.client.post('/api/projects/upload',data={'slug':'parks','name':'Парки'},
                                files={'file':('parks.zip',archive.getvalue(),'application/zip')})
        self.assertEqual(result.status_code,201,result.text[:200])
        site=result.json()
        base='/api/projects/'+str(site['id'])
        home=self.client.get('/api/home?project_id='+str(site['id'])).json()
        self.assertEqual((home['tasks'],home['messages']),([],[]))
        imported=self.send('',{'text':'В каталоге на всех карточках вместо «Далее» напишите «Перейти».',
                               'project_id':site['id']})
        self.assertEqual((imported['before'],imported['after'],imported['files']),('','',[]))
        source='Хочу, чтобы было классно'
        t=self.send('',{'text':source,'request_mode':'free','project_id':site['id']})
        self.assertFalse(t['training'])
        self.assertEqual(len(t['questions']),3)
        p='/'+str(t['id'])
        self.send(p+'/run',code=409)
        self.send(p+'/clarify',dict(message=page,source_message='Изменить источник'),422)
        first=self.send(p+'/clarify',dict(message=page))
        self.assertEqual(len(first['questions']),2)
        rest=self.send(p+'/clarify',dict(answers=dict(zip(first['questions'],['Заголовок','Картинка под заголовком']))))
        self.assertFalse(rest['needs_clarification'])
        t=rest['task']
        self.assertEqual(t['source_message'],source)
        self.assertEqual(t['expected_result'],'Картинка под заголовком')
        self.assertEqual(t['page'],page)
        self.assertEqual(t['files'],[])
        self.assertEqual(t['answers'][t['questions'][0]],page)
        self.assertNotIn(t['id'],[x['id'] for x in self.client.get('/api/home').json()['tasks']])
        url='/api/tasks'+p+'/elements?unified=true'
        old=self.client.get(url).json()
        self.assertEqual(old['tools'],{})
        image=b'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"><circle r="50"/></svg>'
        result=self.client.post(base+'/assets',files={'file':('leaf.svg',image,'image/svg+xml')})
        self.assertEqual(result.status_code,201,result.text[:180])
        asset=result.json()
        self.assertEqual(self.client.get(asset['preview_url']).content,image)
        preview=home['preview']+t['live_preview_url']
        self.assertEqual(self.client.get(preview).text,html)
        options=self.client.get(url).json()
        self.assertEqual(options['images'],[asset['path']])
        photo=self.send('',dict(text='Вставь фото под заголовком «Парк»',request_mode='free',project_id=site['id']))
        route='/'+str(photo['id'])+'/dialogue'
        self.assertIn(asset['path'],self.send(route,dict(message=''))['dialogue'][-1]['response'])
        photo=self.send(route,dict(message=asset['path']))
        self.assertEqual(photo['visual']['effect'],'image')
        self.assertEqual(photo['after'],asset['path'])
        self.assertEqual(photo['files'],[page])
        item=options['pages'][0]['targets'][0]
        self.assertTrue(item['canInsert'])
        card=dict(title='Картинка парка',page=page,before='Заголовок · Парк',after=asset['path'],
                  operation='visual',change='Вставить картинку',answers=t['answers'],
                  expected_result='Под заголовком фотография',acceptance_checks=['Заголовок сохранён'])
        choice=dict(revision=old['revision'],target=item['id'],effect='image')
        self.send(p+'/confirm',dict(card,visual=choice),422)
        choice['revision']=options['revision']
        card.update(visual=choice)
        self.send(p+'/confirm',dict(card,after='assets/other.svg'),422)
        confirmed=self.send(p+'/confirm',card)
        self.assertEqual(confirmed['files'],[page])
        self.send(p+'/clarify',dict(message='Опять'),409)
        task=self.send(p+'/run')
        trial=task['attempts'][0]
        q=p+'/'+str(trial['id'])
        self.assertEqual(self.client.get(preview).text,html)
        self.send(q+'/accept',dict(token='not-reviewed'),409)
        token=self.send(q+'/review')['token']
        self.send(q+'/accept',dict(token=token))
        after=self.client.get(preview).text
        self.assertIn('</h1><img src="../'+asset['path']+'"',after)
        self.assertEqual(self.client.get(base+'/stats').json()['accepted'],1)
        entry=self.client.get(base+'/journal').json()[-1]
        self.assertTrue(entry['is_current'])
        self.assertEqual(entry['task_numeric_id'],t['id'])
        undo=self.send(p+'/rollback/preview')
        self.send(p+'/rollback/confirm',{'stage_id':undo['stage_id']})
        self.assertEqual(self.client.get(preview).text,html)
        diff=self.client.get(entry['links']['diff_vs_current_url']).json()
        self.assertEqual(diff['changed_files'],[page])
        self.assertFalse(diff['is_identical'])
        back=self.send(p+'/rollback/undo/preview')
        self.assertTrue(back['can_rollback_cleanly'])
        self.assertEqual(self.client.get(preview).text,html)
        self.send(p+'/rollback/undo/confirm',{'stage_id':undo['stage_id']},409)
        t=self.send(p+'/rollback/undo/confirm',{'stage_id':back['stage_id']})
        self.assertEqual(t['status'],'accepted')
        self.assertEqual(self.client.get(preview).text,after)
        self.assertTrue(self.client.get(entry['links']['diff_vs_current_url']).json()['is_identical'])

    def test_transient_retries(self):
        from app.services.checked import propose_with_retry
        from unittest.mock import Mock
        editor=Mock(attempt_limit=3)
        with patch("app.services.checked.time.sleep"):
            editor.propose.side_effect=[TimeoutError(),EditorHTTPError(503),{"ok":"yes"}]
            self.assertEqual(propose_with_retry(editor,{},{},""),{"ok":"yes"})
            self.assertEqual(editor.propose.call_count,3)
            editor.propose.reset_mock()
            editor.propose.side_effect=EditorHTTPError(401)
            with self.assertRaises(EditorHTTPError):
                propose_with_retry(editor,{},{},"")
            self.assertEqual(editor.propose.call_count,1)

    @patch("app.services.checked.time.sleep")
    def test_bounded_recovery(self, sleep):
        from unittest.mock import Mock
        from agent.editors import IncompleteReply, Ollama
        from app.services.checked import propose_with_retry
        editor = Mock(attempt_limit=9)
        for error, calls in [(IncompleteReply(), 2), (ConnectionResetError(), 3),
                             (EditorHTTPError(403), 1), (ValueError(), 1)]:
            editor.propose.reset_mock()
            editor.propose.side_effect = error
            with self.assertRaises(type(error)):
                propose_with_retry(editor, {}, {}, "")
            self.assertEqual(editor.propose.call_count, calls)
        model = Ollama()
        model.attempt_limit = 3
        card = dict(operation="visual", visual=dict(effect="content", target="about.html/1"), after="Текст")
        with patch.object(model, "generate", side_effect=[IncompleteReply(), {"value":"wrong"}]) as call:
            result = propose_with_retry(model, card, {"about.html":"x"*200000}, "")
            self.assertNotIn("files", call.call_args.args[1])
            self.assertEqual(result, {"value":"wrong"})  # semantic validation stays downstream
            self.assertEqual(call.call_count, 2)

    def test_visual_scope_and_review(self):
        card = self.create("Можно сделать кнопку заметнее?")
        p = self.path
        options = self.client.get('/api/tasks'+p+'/elements').json()
        page = options['pages'][0]
        target = next(t for t in page['targets'] if t['kind']=='Кнопка' and 'group' in t)
        choice = dict(target=target['id'], revision=options['revision'], effect='background')
        card.update(visual=choice, operation='visual', title='Выделить одну кнопку', page=page['title'],
                    before=target['kind']+' · '+target['label'], after='#ac1221', change='Изменить фон',
                    expected_result='Красная кнопка', acceptance_checks=['Остальные кнопки прежние'])
        saved = self.send(p+'/save', card)
        self.assertEqual(saved['visual'], choice)
        self.assertEqual(saved['versions'][0]['card']['visual'], choice)
        self.send(p+'/confirm', card, 409)
        self.send(p+'/run', code=409)
        card['answers'] = dict(zip(saved['questions'], [page['title'],target['label'],'Красный фон']))
        for wrong in [{'target':'../../secret'}, {'revision':'0'*64}, {'target':'index.html/1'}]:
            self.send(p+'/confirm', {**card, 'visual':choice | wrong}, 422)
        self.send(p+'/confirm', {**card, 'after':'#fff;display:none'}, 422)
        self.send(p+'/confirm', {**card, 'visual':choice | {'selector':'body'}}, 422)
        t = self.send(p+'/confirm', card)
        self.assertEqual(t['files'], ['index.html'])
        url = self.client.get('/api/home').json()['preview'] + t['live_preview_url']
        initial = self.client.get(url).content
        self.assertNotIn(b'data-pick', initial)
        self.assertIn(b'data-pick', self.client.get(url+'?pick=1').content)
        with patch.object(self.editor,'propose',return_value=dict(target='body',effect='background',color=card['after'])):
            self.send(p+'/run',code=422)
        with patch.object(self.editor,'propose',wraps=self.editor.propose) as propose:
            t = self.send(p+'/run')
            self.assertEqual(list(propose.call_args.args[1]), ['index.html'])
        a = t['attempts'][-1]
        q = p+'/'+str(a['id'])
        self.assertEqual(self.client.get(url).content,initial)
        self.send(q+'/accept',{'token':'bad'},409)
        self.send(q+'/accept',{'token':self.send(q+'/review')['token']})
        result = self.client.get(url).text
        self.assertIn(target['selector'],result)
        self.assertIn('background-color: #ac1221',result)
        self.assertNotIn('data-pick',result)
        self.send(p+'/restore',{'stage_id':self.send(p+'/undo')['stage_id']})
        self.assertEqual(self.client.get(url).content,initial)

    def test_visual_static_markup(self):
        from app.services.visual import targets, visual_html
        from app.services.git_sandbox import snapshot_hash
        from agent.cards import Blocked
        html = ('<html><head></head><body><main><h1>Новости</h1>'
                '<p>Текст</p><p>Текст</p><img alt="Парк" src="park.png"></main></body></html>')
        files = {'about.html':html}
        elements = targets(files, 'about.html')
        self.assertEqual([x['kind'] for x in elements], ['Заголовок','Текст','Текст','Изображение','Фон страницы'])
        self.assertNotEqual(elements[1]['selector'],elements[2]['selector'])
        image = next(x for x in elements if x['kind'] == 'Изображение')
        card = dict(page='О центре',files=['about.html'],before='Изображение · Парк',after='#B91C1C',
                    visual=dict(target=image['id'],revision=snapshot_hash(files),effect='frame'))
        output = visual_html(card,files)['about.html']
        self.assertIn('img:nth-of-type(1)',output)
        self.assertIn('box-shadow: 0 0 0 3px #B91C1C',output)
        self.assertTrue(output.endswith(html[html.index('</head>'):]))
        with self.assertRaises(Blocked):
            visual_html(card, {'about.html':html.replace('Парк','Мост')})
        card['visual']['effect']='text'
        with self.assertRaises(Blocked):
            visual_html(card, files)

    def test_focus_is_optional_and_bound_to_task(self):
        from agent.examples import EXAMPLES
        for example,kind,paths in [(0,'label',['index.html']), (3,'filter',['index.html']),
                                    (5,'year',['index.html','lesson.html','signup.html','about.html']),
                                    (7,'typo',['catalog.js'])]:
            card = self.create(EXAMPLES[example])
            p = self.path
            options = self.client.get('/api/tasks'+p+'/elements').json()
            self.assertEqual(options['focus'],kind)
            target = options['pages'][-1]['targets'][0]
            anchor = dict(revision=options['revision'],target=target['id'],label=target['label'])
            for bad in [dict(target="index.html/0"),dict(label='Подмена'),dict(revision='0'*64)]:
                self.send(p+'/confirm',dict(card,anchor=anchor|bad),422)
            saved = self.send(p+'/save',dict(card,anchor=anchor))
            self.assertEqual(saved['anchor'],anchor)
            self.assertEqual(set(saved['files']),set(paths))
            self.send(p+'/run',code=409)
            confirmed = self.send(p+'/confirm',dict(card,anchor=anchor))
            self.assertEqual(confirmed['operation'],kind)
            self.assertEqual(confirmed['versions'][-1]['card']['anchor'],anchor)
            self.assertEqual(self.client.get('/api/tasks'+p+'/elements').status_code,409)
        self.create(EXAMPLES[6])
        self.assertEqual(self.client.get('/api/tasks'+self.path+'/elements').status_code,409)

    def test_only_marked_no_generation(self):
        card = self.create("Пожалуйста, сделайте кнопку заметнее")
        p = self.path
        opts = self.client.get('/api/tasks'+p+'/elements').json()
        page = opts['pages'][0]
        target = next(t for t in page['targets'] if t['kind']=='Кнопка')
        card.update(anchor=dict(target=target['id'],revision=opts['revision'],
                                label='Кнопка · '+target['label']),page=page['title'])
        saved = self.send(p+'/save',card)
        self.assertEqual(saved['answers'],{})
        card.update(answers={q:'Уточнено' for q in saved['questions']}, title='Кнопка',
                    change='Сменить подпись',before='Далее',after='Открыть',
                    acceptance_checks=['Проверить подпись'],expected_result='Новая подпись')
        self.send(p+'/confirm',card,422)
        self.send(p+'/run',code=409)
        self.send(p+'/confirm',dict(card,anchor=None))

    def test_unified_tools_independent_of_example(self):
        from agent.examples import EXAMPLES
        for index, message in enumerate(EXAMPLES):
            self.create(message)
            res = self.client.get('/api/tasks'+self.path+'/elements?unified=true')
            if index == 6:
                self.assertEqual(res.status_code,409)
                continue
            self.assertEqual(res.status_code,200)
            menu=res.json()
            self.assertEqual(len(menu['pages']),4)
            self.assertEqual(set(menu['tools']),{'label','year','filter','typo'})
            self.assertTrue(all('pages' in tool for tool in menu['tools'].values()))
            self.assertTrue(any(t.get('content') for t in menu['pages'][0]['targets']))

    def test_unified_change_scope_and_review(self):
        from agent.examples import EXAMPLES
        for tool in ['filter','year','typo','label']:
            message = EXAMPLES[1]
            card = self.create(message)
            p=self.path
            opts=self.client.get('/api/tasks'+p+'/elements?unified=true').json()
            preset=opts['tools'][tool]
            target=preset['pages'][0]['targets'][0]
            reference=preset['values']
            for field in card.keys() & reference.keys():
                card[field]=reference[field]
            if tool=='label':
                card.update(after='Посмотреть',change='Изменить подпись',expected_result='Посмотреть',
                            acceptance_checks=['Новая подпись на всех кнопках'])
            if tool=='year':
                card.update(after='2031',change='Изменить год',expected_result='2031',
                            acceptance_checks=['Новый год в подвале'])
            card.update(scope_change=True,anchor=dict(revision=opts['revision'],target=target['id'],
                                                     label=target['label']))
            saved=self.send(p+'/save',card)
            self.assertEqual(saved['source_message'],message)
            self.assertEqual(saved['answers'],{})
            self.send(p+'/confirm',card,409)
            self.send(p+'/run',code=409)
            card['answers']={q:'Подтверждено для проверки' for q in saved['questions']}
            self.send(p+'/confirm',dict(card,anchor=None),409)
            if tool=='filter':
                self.send(p+'/confirm',dict(card,after='<script>'),422)
            self.send(p+'/confirm',card)
            result=self.send(p+'/run')
            self.assertEqual(result['status'],'review')
            self.assertEqual(set(result['attempts'][0]['changed_files']),set(reference['files']))
            self.assertTrue(result['versions'][-1]['card']['scope_change'])

    def test_explicit_copies_across_pages(self):
        import io, zipfile
        data = io.BytesIO()
        source = "<html><body><p>Билет</p><p>Билет</p><p>События</p><h1>Билет</h1></body></html>"
        files = ["index.html","pages/до.html","other.html"]
        with zipfile.ZipFile(data, "w") as archive:
            for path in files:
                archive.writestr(path, source)
        upload = self.client.post("/api/projects/upload", data={"slug":"tickets","name":"Касса"},
                                  files={"file":("tickets.zip", data.getvalue(),"application/zip")})
        self.assertEqual(upload.status_code,201)
        task = self.send("",dict(text="Обновите надписи на нескольких страницах.",project_id=upload.json()["id"]))
        p = "/" + str(task["id"])
        opts = self.client.get("/api/tasks"+p+"/elements?unified=true").json()
        ids = ["index.html/0","index.html/1","pages/до.html/1"]
        choice = dict(revision=opts["revision"],target=ids[0],effect="content",copies=ids[1:])
        card = dict(visual=choice,operation="visual",title="Касса",page=files[0],before="Текст · Билет",
                    after="Купить & получить",change="Изменить подпись",expected_result="Три места",
                    answers={q:"Касса" for q in task["questions"]},acceptance_checks=["Без других правок"])
        saved = self.send(p+"/save",card)
        self.assertEqual(saved["files"],files[:2])
        self.send(p+"/confirm",card,409)
        self.send(p+"/confirm",dict(card,approved_targets=ids[:-1]),409)
        for invalid in [ids[0],"index.html/2","index.html/3","missing.html/0","other.html/99"]:
            self.send(p+"/save",dict(card,visual=dict(choice,copies=[invalid])),422)
        self.send(p+"/save",dict(card,visual=dict(choice,effect="block")),409)
        self.send(p+"/confirm",dict(card,approved_targets=ids))
        t=self.send(p+"/run")
        attempt=t["attempts"][-1]
        changes={f["path"]:f["after"] for f in attempt["file_diffs"]}
        self.assertEqual(set(changes),set(files[:2]))
        self.assertEqual(changes[files[0]],source.replace("<p>Билет","<p>Купить &amp; получить"))
        self.assertEqual(changes[files[1]],source.replace("</p><p>Билет","</p><p>Купить &amp; получить"))
        q=p+"/"+str(attempt["id"])
        token=self.send(q+"/review")["token"]
        for invalid in [[], files[:1], files, files[:1]*2]:
            self.send(q+"/accept",dict(token=token,reviewed_files=invalid),409)
        self.assertEqual(self.send(q+"/accept",dict(token=token,reviewed_files=files[:2]))["status"],"accepted")
        undo=self.send(p+"/rollback/preview")
        self.assertEqual(len(undo["file_diffs"]),2)
        self.send(p+"/rollback/confirm",dict(stage_id=undo["stage_id"]))
        back=self.send(p+"/rollback/undo/preview")
        self.assertEqual(len(back["file_diffs"]),2)
        self.send(p+"/rollback/undo/confirm",dict(stage_id=back["stage_id"]))

    def test_tool_classification_has_no_files_or_side_effects(self):
        message = "Добавьте таблицу под названием музея."
        task = self.send("", dict(text=message, request_mode="free"))
        path = "/" + str(task["id"])
        self.send(path+"/pick-tool", {}, 409)
        with patch.object(self.editor, "mode", "local-qwen3:8b"), patch.object(
                self.editor, "generate", create=True) as generate:
            generate.return_value = {"tool":"table"}
            self.assertEqual(self.send(path+"/pick-tool", {}), {"tool":"table"})
            self.assertEqual(generate.call_args.args[1], {"request":message,"answers":[]})
            generate.return_value = {"tool":"execute"}
            self.assertEqual(self.send(path+"/pick-tool", {}), {"tool":"ask"})
            self.assertEqual(self.client.get("/api/tasks"+path).json(), task)

    def test_pairs_never_invent_values(self):
        from unittest.mock import Mock
        from agent.blocks import suggest_block
        from agent.cards import Blocked
        generate = Mock(return_value=dict(title="Тарифы",left1="Семейный билет",left2="Неважно",bold="2"))
        answers = {"Условия":"Семейный билет 450 ₽; Разовый: 100 ₽"}
        draft = suggest_block(generate, "Добавьте цены. Выделите второй тариф.", answers, "table")
        plain = suggest_block(generate, "Добавьте цены.", answers, "table")
        self.assertNotIn("* ", plain["value"])
        self.assertEqual(draft["value"], "Тарифы\nСемейный билет | 450 ₽\n* Разовый | 100 ₽")
        generate.return_value["left1"]="Цена 800 ₽"
        self.assertIn("question",suggest_block(generate, "Цены", answers, "table"))
        generate.return_value["title"]="Тариф\nДругая строка"
        with self.assertRaises(Blocked):
            suggest_block(generate, "Цены", answers, "cards")
        task = self.send("", dict(text="Подготовьте FAQ.", request_mode="free"))
        path = "/" + str(task["id"])
        self.send(path+"/block-draft", {"layout":"html"}, 422)
        self.send(path+"/block-draft", {"layout":"faq","files":["index.html"]}, 422)

    def test_formatted_blocks(self):
        from agent.blocks import block_html
        from agent.cards import Blocked
        for layout, tag in [("cards", "article"), ("table", "table"), ("faq", "details"), ("list", "ul")]:
            markup = block_html("Парк & музей\n* Вход | По билету", layout)
            self.assertIn("<" + tag, markup)
            self.assertIn("Парк &amp; музей", markup)
            self.assertIn("<strong>", markup)
            for raw in ["Текст\n<img>", "Текст\n ", "Текст\nСтрока | "]:
                if layout != "list" or "|" not in raw:
                    with self.assertRaises(Blocked):
                        block_html(raw, layout)
        with self.assertRaises(Blocked):
            block_html("Тест\nНельзя", "script")

    def test_new_request_uses_only_source_rows(self):
        from unittest.mock import Mock
        from agent.blocks import suggest_block
        from agent.cards import Blocked
        generate = Mock()
        missing = suggest_block(generate, "Добавьте расписание. Выделите выходные.", {})
        self.assertIn("дни и часы", missing["question"])
        generate.assert_not_called()
        answers = {"Что написать?":"Вход по билету. Дети до 7 лет бесплатно."}
        generate.return_value = dict(title="Посещение", rows="1, 2", bold="2", question="")
        self.assertEqual(suggest_block(generate, "Добавьте правила. Выделите условие о детях.", answers),
                         {"value":"Посещение\nВход по билету.\n* Дети до 7 лет бесплатно."})
        for invalid in [dict(rows="1,1"), dict(bold="3"), dict(rows="0"), dict(title="Цена 500")]:
            generate.return_value = dict(dict(title="Вход", rows="1", bold="", question=""), **invalid)
            with self.assertRaises(Blocked):
                suggest_block(generate, "Добавьте правила", answers)

    def test_block_draft_is_advisory_and_grounded(self):
        message = "Добавить условия прохода. Вход по билету."
        t = self.send("", dict(text=message, request_mode="free"))
        path = "/" + str(t["id"])
        self.send(path+"/block-draft", {}, 409)
        with patch.object(self.editor, "mode", "local-qwen3:8b"), patch.object(
                self.editor, "generate", create=True) as generate:
            generate.return_value = dict(title="Вход", rows="1", bold="", question="")
            self.assertEqual(self.send(path+"/block-draft", {}), {"value":"Вход\nВход по билету."})
            self.assertEqual(generate.call_args.args[1], dict(request=message, facts={1:"Вход по билету."}))
            generate.return_value["rows"] = "2"
            self.send(path+"/block-draft", {}, 422)
            generate.return_value["question"] = "Сколько стоит вход?"
            self.assertEqual(self.send(path+"/block-draft", {}), {"question":"Сколько стоит вход?"})
            self.assertEqual(t, self.client.get('/api/tasks'+path).json())

    def test_block_requires_confirmed_target_and_exact_copy(self):
        from app.services.checked import materialize
        from app.services.git_sandbox import SandboxError
        from agent.blocks import parse_block
        from agent.cards import Blocked
        for bad in ["Пусто", "Заголовок\n* ", "А\n<script>", "А\n" + "я"*181, "А\nб"*10]:
            with self.assertRaises(Blocked):
                parse_block(bad)
        card = self.create("Добавьте условия посещения.")
        p = self.path
        opts = self.client.get('/api/tasks'+p+'/elements?unified=true').json()
        page = next(x for x in opts['pages'] if x['name']=='about.html')
        target = next(t for t in page['targets'] if t.get('canInsert'))
        choice = dict(target=target['id'], revision=opts['revision'], effect='block')
        card.update(visual=choice, operation='visual', title='Условия', page=page['title'],
                    before=target['kind']+' · '+target['label'], after='Вход\nПарк & музей\n* По билету',
                    change='Добавить условия', expected_result='Блок условий', acceptance_checks=['Проверить билет'])
        saved = self.send(p+'/save',card)
        self.send(p+'/confirm',card,409)
        card['answers']={q:'Согласовано' for q in saved['questions']}
        self.send(p+'/confirm',dict(card,visual=dict(choice,revision='f'*64)),422)
        self.send(p+'/confirm',dict(card,after='Вход\n<img>'),422)
        with self.assertRaises(SandboxError):
            materialize(card,{},dict(target=target["id"],effect="block",value="Чужой текст"))
        self.send(p+'/confirm',card)
        result = self.send(p+'/run')
        self.assertEqual(result['status'],'review')
        f, = result['attempts'][0]['file_diffs']
        self.assertEqual(f['path'],'about.html')
        fragment = '<section style="overflow-wrap:anywhere"><h2>Вход</h2><p>Парк &amp; музей</p><p><strong>По билету</strong></p></section>'
        self.assertEqual(f['after'].count(fragment),1)
        self.assertEqual(f['after'].replace(fragment,''),f['before'])

    def test_content_only_replaces_selected_literal(self):
        from agent.examples import EXAMPLES
        card=self.create(EXAMPLES[3])
        p=self.path
        opts=self.client.get('/api/tasks'+p+'/elements?unified=true').json()
        page=next(x for x in opts['pages'] if x['name']=='about.html')
        target=next(t for t in page['targets'] if t['kind']=='Ячейка' and t['content']=='12:00–18:00')
        card.update(visual=dict(target=target['id'],revision=opts['revision'],effect='content'),
                    before=target['kind']+' · '+target['label'],after='С 12 до 17 & 18',operation='visual',
                    page=page['title'],title='Обновить время',change='Изменить только субботу',
                    expected_result='Новое время работы',acceptance_checks=['Проверить субботу'])
        self.send(p+'/confirm',card,409)
        card['scope_change']=True
        self.send(p+'/confirm',dict(card,after='<i>Другое</i>'),422)
        self.send(p+'/confirm',card)
        t=self.send(p+'/run')
        f,=t['attempts'][0]['file_diffs']
        self.assertEqual(f['path'],'about.html')
        self.assertEqual(f['after'],f['before'].replace('12:00–18:00','С 12 до 17 &amp; 18',1))

    def test_friendly_names_preserve_new_text(self):
        for name in ('каталог','Каталог',' КАТАЛОГ ', 'кАтАлОг'):
            card = self.create()
            card.update(page=name, before=' ДАЛЕЕ ', after='пЕрейти')
            self.send(self.path+'/confirm', dict(card,page="Запись"), 422)
            task = self.send(self.path+'/confirm', card)
            self.assertEqual((task['page'],task['before'],task['after']),('Каталог','Далее','пЕрейти'))

    def test_free_placement(self):
        card = self.create()
        p = self.path
        opts = self.client.get('/api/tasks'+p+'/elements?unified=true').json()
        price = next(t for t in opts['pages'][0]['targets'] if t.get('move',{}).get('key')=='card-2'
                     and t['selector'].endswith(' > .price'))
        card.update(visual=dict(target=price['id'], revision=opts['revision'], effect='move'),
                    operation='visual', scope_change=True, page="  кАТАЛОГ ",
                    before='Текст · '+price['label'], after='Слева 73.24%, сверху 12.59%',
                    change='Переместить стоимость', expected_result='Стоимость сверху')
        for wrong in ('100.01','-0.01','0;left:2','nan','001.00'):
            self.send(p+'/save',dict(card,after=card['after'].replace("73.24",wrong)),422)
        self.send(p+'/confirm',card)
        diff, = self.send(p+'/run')['attempts'][0]['file_diffs']
        self.assertIn('left:73.24%; top:12.59%', diff['after'])
        self.assertIn(price['selector']+' { position:absolute', diff['after'])
        self.assertEqual(diff['before'].split('</head>')[1],diff['after'].split('</head>')[1])

    def test_move_rejects_unknown_places_and_model_changes(self):
        card = self.create()
        p = self.path
        opts = self.client.get('/api/tasks'+p+'/elements?unified=true').json()
        page = opts['pages'][0]
        button = next(t for t in page['targets'] if t['kind']=='Кнопка' and 'group' in t)
        choice = dict(target=button['id'], revision=opts['revision'], effect='move')
        card.update(visual=choice, operation='visual', scope_change=True, page=page['title'],
                    before='Кнопка · '+button['label'], after='Строка 1 из 4, справа',
                    change='Переместить кнопку вверх', expected_result='Кнопка справа вверху')
        self.send(p+'/save',card)
        for value in (button['move']['value'], 'Строка 5 из 4, справа', 'Пункт 1 из 3',
                      'Строка 1 из 4, справа;display:none'):
            self.send(p+'/save', dict(card,after=value),422)
            self.send(p+'/confirm', dict(card,after=value),422)
        self.send(p+'/confirm',dict(card,visual=choice | {'revision':'0'*64}),422)
        group = next(t for t in page['targets'] if t.get('count') and t['kind']=='Кнопка')
        self.send(p+'/confirm',dict(card,visual=choice | {'target':group['id']},
                                    before='Кнопка · '+group['label']),422)
        self.send(p+'/confirm',card)
        for extra in (dict(value='Строка 2 из 4, справа'), dict(css='display:none')):
            proposal = dict(target=button['id'], effect='move', value=card['after']) | extra
            with patch.object(self.editor,'propose',return_value=proposal):
                self.send(p+'/run',code=422)
        attempt = self.send(p+'/run')['attempts'][-1]
        diff, = attempt['file_diffs']
        self.assertEqual(diff['path'],'index.html')
        self.assertEqual(diff['before'].split('</head>')[1],diff['after'].split('</head>')[1])
        self.assertIn('data-layout="card-1"',diff['after'])
        self.assertNotIn('data-layout="card-2"',diff['after'])

    @patch("agent.editors.ssl.SSLContext")
    @patch("agent.editors.http.client.HTTPSConnection")
    def test_fenced_price_move_and_retry(self, connection, ssl):
        card = self.create()
        p = self.path
        opts = self.client.get('/api/tasks'+p+'/elements?unified=true').json()
        page = opts['pages'][0]
        price = next(t for t in page['targets'] if t.get('move',{}).get('key')=='card-2'
                     and t['selector'].endswith(' > .price'))
        card.update(visual=dict(target=price['id'], revision=opts['revision'], effect='move'),
                    operation='visual', scope_change=True, page=page['title'],
                    before='Текст · '+price['label'], after='Строка 3 из 4, по центру',
                    change='Переместить стоимость', expected_result='Стоимость по центру')
        self.send(p+'/confirm', card)
        proposal = dict(target=price['id'], effect='move', value=card['after'])
        editor = Qwen("https://example.org/v1", "ca.crt", "test-key")
        response = connection.return_value.getresponse.return_value
        response.status = 200

        def reply(data, reason="stop"):
            text = "```json\n" + json.dumps(data, ensure_ascii=False, indent=2) + "\n```"
            response.read.return_value = json.dumps({
                'choices':[dict(message=dict(content=text),finish_reason=reason)]}).encode()

        with patch.object(self.editor, 'propose', side_effect=editor.propose):
            reply(proposal, "length")
            failure = self.send(p+'/run', code=502)
            self.assertIn("разобрать ответ", failure['detail'])
            self.assertNotIn("песочниц", failure['detail'])
            reply(dict(proposal, value='Строка 3 из 4, справа'))
            self.send(p+'/run', code=422)
            reply(proposal)
            task = self.send(p+'/run')
        self.assertEqual(task['status'], 'review')
        self.assertEqual([a['decision'] for a in task['attempts']], ['blocked','blocked','pending'])
        diff, = task['attempts'][-1]['file_diffs']
        self.assertIn(price['selector']+' { display:block;', diff['after'])
        self.assertIn('text-align:center', diff['after'])
        self.assertNotIn('data-layout="card-1"', diff['after'])
        self.assertEqual(diff['before'].split('</head>')[1],diff['after'].split('</head>')[1])
        self.assertIn('agent_run_failed', [e['kind'] for e in task['journal']])

    def test_editor_failures_are_distinct_and_private(self):
        card = self.create()
        self.send(self.path+'/confirm', card)
        for error, hint in [(EditorHTTPError(401),'доступ'),(EditorHTTPError(429),'ограничил'),
                            (EditorHTTPError(503),'503'),(TimeoutError('PRIVATE'),'вовремя'),
                            (ConnectionError('PRIVATE'),'связаться'), (ValueError('PRIVATE'),'разобрать')]:
            with patch.object(self.editor, 'propose', side_effect=error):
                message = self.send(self.path+'/run',code=502)['detail']
            self.assertIn(hint, message)
            self.assertNotIn('песочниц', message)
        task = self.client.get('/api/tasks'+self.path).json()
        self.assertEqual(task['status'], 'confirmed')
        self.assertNotIn('PRIVATE', str(task))
        self.assertNotIn('sandbox_violation', [e['kind'] for e in task['journal']])

    def test_move_preserves_previous_layout_and_can_restore_original(self):
        from app.services.visual import targets, add_placements, visual_html
        from app.services.git_sandbox import snapshot_hash
        from pathlib import Path
        root = Path(__file__).resolve().parents[1] / 'site_seed'
        files = {path.name:path.read_text() for path in root.glob('*') if path.suffix in ('.html','.js')}
        initial = files['index.html']

        def move(kind, value):
            items = targets(files, 'index.html')
            add_placements(files['index.html'], items)
            t = next(t for t in items if t.get('move',{}).get('key')=='card-1' and t['kind']==kind)
            choice = dict(effect='move', revision=snapshot_hash(files), target=t['id'])
            card = dict(visual=choice, page='Каталог', files=['index.html'], after=value,
                        before=kind+' · '+t['label'])
            preview = next(c for c in t['move']['choices'] if c['value']==value)
            files.update(visual_html(card, files))
            self.assertIn(preview['css'], files['index.html'])
            self.assertLessEqual(files['index.html'].count('data-layout='),1)

        move('Кнопка','Строка 1 из 4, справа')
        move('Заголовок','Строка 3 из 4, по центру')
        self.assertIn('data-order="3102" data-align="1002"', files['index.html'])
        move('Заголовок','Строка 2 из 4, слева')
        move('Кнопка','Строка 4 из 4, слева')
        self.assertEqual(files['index.html'], initial)

    def test_control(self):
        for headers in [{"x-mvp":"wrong"},{"origin":"https://example.org"},{"host":"example.org"}]:
            self.assertEqual(self.client.get("/api/home", headers=headers).status_code,403)
        self.assertEqual(self.client.post("/api/projects/open-city/reset").status_code,404)
        for text in ['Сделайте кнопку заметнее', 'В форме слишком много полей', 'Хочу быстрее', 'Удалите старые страницы']:
            card=self.create(text)
            self.send(self.path+'/confirm',card,409)
            self.send(self.path+'/run',code=409)

    def test_full_chain(self):
        card=self.create()
        p=self.path
        self.send(p+'/run',code=409)
        self.send(p+'/confirm',{**card,"acceptance_checks":[" "]},422)
        self.send(p+'/confirm',card)
        t=self.send(p+'/run')
        self.assertEqual(t["status"],"review")
        a=t['attempts'][-1]
        q=p+'/'+str(a['id'])
        self.send(q+'/accept',{"token":"x"},409)
        self.send(q+'/review')
        self.send(q+'/reject',{"comment":"Сохранить ссылки"})
        with patch.object(self.editor,"propose", wraps=self.editor.propose) as propose:
            t=self.send(p+'/run')
            self.assertEqual(propose.call_args.args[2],"Сохранить ссылки")
            self.assertEqual(list(propose.call_args.args[1]),["index.html"])
        self.send(q+'/review',code=409)
        q=p+'/'+str(t['attempts'][-1]['id'])
        old=self.send(q+'/review')['token']
        token=self.send(q+'/review')['token']
        self.send(q+'/accept',{"token":old},409)
        url=self.client.get('/api/home').json()['preview']+t['live_preview_url']
        initial=self.client.get(url).content
        self.assertIn("Далее".encode(),initial)
        self.assertEqual(self.send(q+'/accept',{"token":token})["status"],"accepted")
        self.assertIn("Перейти".encode(),self.client.get(url).content)
        undo=self.send(p+'/undo')
        self.send(p+'/restore',{'stage_id':'fake'},409)
        self.assertEqual(self.send(p+'/restore',{'stage_id':undo['stage_id']})['status'],'rolled_back')
        self.assertEqual(self.client.get(url).content,initial)
        saved = self.client.get('/api/tasks'+p).json()
        self.assertIn('Перейти', saved['source_message'])
        self.assertEqual([x['decision'] for x in saved['attempts']], ['rejected','accepted'])
        self.assertEqual(saved['attempts'][0]['comment'], 'Сохранить ссылки')
        self.assertEqual([x['version'] for x in saved['attempts']], [1,1])
        self.assertTrue(all(x['started_at'] <= x['decided_at'] for x in saved['attempts']))
        self.assertTrue(all(e['at'].endswith(('Z','+00:00')) for e in saved['journal']))
        self.assertEqual([e['kind'] for e in saved['journal'] if e['kind'] in (
            'task_confirmed', 'review', 'attempt_rejected', 'attempt_accepted', 'task_rolled_back'
        )], ['task_confirmed','review','attempt_rejected','review','review','attempt_accepted','task_rolled_back'])
        self.assertNotIn(token, str(saved))

    def test_versions_and_saved_answers(self):
        card=self.create("Сделайте кнопку заметнее.")
        q=self.client.get('/api/tasks'+self.path).json()['questions']
        card.update(answers={q[0]:"Каталог"}, title="Выделить кнопку")
        self.send(self.path+'/save',card)
        saved=self.client.get('/api/tasks'+self.path).json()
        self.assertEqual(saved['answers'],card['answers'])
        self.assertEqual(saved['unresolved_critical_questions'],q[1:])
        self.assertEqual(saved['versions'][0]['confirmed'],False)
        self.send(self.path+'/run',code=409)
        card.update(answers=dict(zip(q,["Каталог","Далее","Оранжевый фон"])), before="Далее",
                    after="#EA5200", operation="color", page="Каталог", change="Фон кнопок",
                    expected_result="Оранжевый фон", acceptance_checks=["Ссылки сохранены"])
        self.send(self.path+'/confirm',card)
        task=self.send(self.path+'/run')
        self.assertEqual(task['attempts'][0]['version'],2)
        self.assertEqual(task['versions'][1]['card']['answers'],card['answers'])
        self.assertEqual(len(task['versions'][0]['card']['answers']),1)

    def test_typo_only_in_selected_lesson(self):
        card=self.create("В описании занятия «Основы Python» опечатка: «програмирование». Исправьте, пожалуйста.")
        self.assertEqual(card['operation'],'typo')
        self.send(self.path+'/confirm',card)
        with patch.object(self.editor,'propose',wraps=self.editor.propose) as propose:
            t=self.send(self.path+'/run')
            self.assertEqual(list(propose.call_args.args[1]),['catalog.js'])
        self.assertEqual(t['lesson_id'],1)
        file,=t['attempts'][0]['file_diffs']
        self.assertEqual(file['after'],file['before'].replace('програмирования','программирования'))
        self.assertIn('Основы Python',file['after'])

    def test_declined_without_agent(self):
        self.create("Удалите страницы")
        t=self.send(self.path+'/decline',{'reason':'Удаление запрещено'})
        self.assertEqual(t['status'], 'declined')
        self.assertEqual(t['journal'][-1]['kind'],'task_declined')
        self.assertEqual(t['attempts'],[])
        self.send(self.path+'/run',code=409)

    def test_decline_review_closes_attempt_without_applying_it(self):
        card = self.create()
        self.send(self.path + "/confirm", card)
        proposal = self.send(self.path + "/run", {})
        attempt = proposal["attempts"][-1]
        review_path = f"{self.path}/{attempt['id']}"
        token = self.send(review_path + "/review", {})["token"]
        prefix = self.client.get("/api/home").json()["preview"]
        url = prefix + proposal["live_preview_url"]
        before = self.client.get(url).content

        reason = "Отменить предложение после проверки."
        cancelled = self.send(self.path + "/decline", {"reason": reason})
        self.assertEqual(cancelled["status"], "declined")
        self.assertEqual(cancelled["decline_reason"], reason)
        self.assertFalse(cancelled["human_confirmed"])
        self.assertEqual(cancelled["attempts"][-1]["decision"], "rejected")
        self.assertEqual(cancelled["attempts"][-1]["comment"], reason)
        self.assertTrue(cancelled["attempts"][-1]["decided_at"])
        self.assertEqual(self.client.get("/api/tasks" + self.path).json()["status"], "declined")
        self.send(review_path + "/accept", {"token": token}, 409)
        self.send(self.path + "/decline", {"reason": reason}, 409)
        self.assertEqual(self.client.get(url).content, before)

        stats = self.client.get(f"/api/projects/{proposal['project_id']}/stats").json()
        matching = [item["count"] for item in stats["top_rejection_reasons"] if item["reason"] == reason]
        self.assertEqual(matching, [1])

    def test_strict_filter_and_footer_scope(self):
        card=self.create("В каталоге добавьте фильтр «Бесплатно». Оставить занятия с нулевой ценой.")
        self.assertEqual(card['operation'],'filter')
        self.send(self.path+'/confirm',card)
        with patch.object(self.editor,'propose',return_value={"field":"id","equals":"0","label":"Бесплатно"}):
            self.send(self.path+'/run',code=422)
        t=self.send(self.path+'/run')
        self.assertEqual([x['decision'] for x in t['attempts']],['blocked','pending'])
        changes,=t['attempts'][-1]['file_diffs']
        self.assertIn('lesson.price !== 0',changes['after'])
        self.assertEqual(sum(a is None for a,b in changes['rows']),changes['lines_added'])
        card=self.create("Внизу на всех страницах стоит 2019 год, поменяйте на 2026.")
        self.assertEqual(card['operation'],'year')
        self.send(self.path+'/confirm',card)
        with patch.object(self.editor,'propose',return_value={'index.html':'<footer>2026</footer>'}):
            self.send(self.path+'/run',code=422)
        year=self.send(self.path+'/run')
        self.assertEqual(len(year['attempts'][-1]['file_diffs']),4)
        for file in year['attempts'][-1]['file_diffs']:
            self.assertEqual(file['after'],file['before'].replace('<footer>© 2019','<footer>© 2026'))

    def test_stale_review_after_accept_and_undo(self):
        card=self.create()
        self.send(self.path+'/confirm',card)
        pending=self.send(self.path+'/run')['attempts'][0]
        old=self.path+'/'+str(pending['id'])
        token=self.send(old+'/review')['token']
        card=self.create()
        self.send(self.path+'/confirm',card)
        other=self.send(self.path+'/run')['attempts'][0]
        current=self.path+'/'+str(other['id'])
        self.send(current+'/accept',{'token':self.send(current+'/review')['token']})
        self.send(old+'/accept',{'token':token},409)
        undo=self.send(self.path+'/undo')
        self.send(self.path+'/restore',{'stage_id':undo['stage_id']})
        self.send(old+'/review',code=409)
        self.assertEqual(self.send(old+'/reject',{'comment':'Обновить версию сайта'})['status'],'rejected')

    def test_extra_edit(self):
        card=self.create()
        self.send(self.path+'/confirm',card)
        with patch.object(self.editor,'propose',return_value={'index.html':'unexpected'}):
            self.send(self.path+'/run',code=422)
        t=self.client.get('/api/tasks'+self.path).json()
        self.assertEqual(t['attempts'][-1]['decision'],'blocked')
        self.assertEqual(t['status'],'confirmed')
        self.assertEqual(self.send(self.path+'/run')['attempts'][-1]['number'],2)

    def test_clarify(self):
        card=self.create("Сделайте кнопку заметнее.")
        questions=self.client.get("/api/tasks"+self.path).json()['questions']
        card.update(answers=dict(zip(questions,["Каталог","Далее","Оранжевый фон #DA5500"])),
                    before="Далее",after="#DA5500",page="Каталог",operation="color",title="Цвет кнопки",
                    expected_result="Фон #DA5500",acceptance_checks=["Адрес тот же"],change="Изменить фон")
        self.send(self.path+'/confirm',{**card,'after':'red; background:url(x)'},422)
        self.send(self.path+'/confirm',card)
        self.assertIn("#DA5500",self.send(self.path+'/run')['attempts'][-1]['diff'])

    def test_reconfirm(self):
        card=self.create()
        p=self.path
        self.send(p+'/confirm',card)
        t=self.send(p+'/edit')
        self.assertFalse(t['human_confirmed'])
        self.send(p+'/run',code=409)
        t=self.send(p+'/confirm',{**card,'after':'Подробнее','expected_result':'Новая подпись Подробнее',
                           'change':'Заменить Далее на Подробнее','acceptance_checks':['Новая подпись Подробнее']})
        self.assertTrue(t['human_confirmed'])
        self.assertIn('Подробнее',self.send(p+'/run')['attempts'][0]['diff'])

    def test_tampered(self):
        from app.services.agent_bridge import sandbox
        card=self.create()
        p=self.path
        self.send(p+'/confirm',card)
        a=self.send(p+'/run')['attempts'][-1]
        q=p+'/'+str(a['id'])
        key=self.send(q+'/review')['token']
        stage=sandbox._stage(a['stage_id'])/'site'/'index.html'
        stage.write_text(stage.read_text().replace('lesson.html?id=', 'about.html?id='))
        self.send(q+'/accept',{'token':key},409)
        self.assertEqual(self.client.get('/api/tasks'+p).json()['status'],'review')

    def test_live_conversational_chat_and_iterative_refinement(self):
        # 1. Expanded Russian palette works even in offline test mode
        t = self.send('', dict(text='Сделай бирюзовый фон заголовка «Каталог занятий»', request_mode='free'))
        t = self.send('/' + str(t['id']) + '/dialogue', dict(message=''))
        self.assertEqual(t['visual']['effect'], 'background')
        self.assertEqual(t['after'], '#0F766E')

        # 2. Live LLM conversational chat: ask about site, propose arbitrary hex color, refine in chat, reject bad target
        t = self.send('', dict(text='Хочу освежить главную страницу', request_mode='free'))
        path = '/' + str(t['id'])
        elements = self.client.get('/api/tasks' + path + '/elements?unified=true').json()
        heading = next(it for it in elements['pages'][0]['targets'] if it['kind'] == 'Заголовок')
        catalog_btn = next(it for it in elements['pages'][0]['targets'] if it['kind'] == 'Кнопка' and it.get('count'))

        def strict_string_generate(result):
            def _gen(system, data, keys):
                self.assertEqual(set(result), set(keys))
                self.assertTrue(all(isinstance(v, str) for v in result.values()))
                return result
            return _gen

        with patch.object(self.editor, 'mode', 'qwen-api'):
            # Turn 1: pure conversation (action=chat) grounded in safe site_catalog (no raw HTML!)
            captured = []
            def _turn1(system, data, keys):
                res = {
                    'reply': 'На главной есть заголовок «Каталог занятий» и карточки с кнопками «Далее». Что именно хотите обновить?',
                    'action': 'chat', 'tool': 'style', 'target_id': '', 'effect': '', 'after': '',
                    'layout': '', 'whole_page': '', 'checks': '',
                }
                self.assertEqual(set(res), set(keys))
                self.assertTrue(all(isinstance(v, str) for v in res.values()))
                captured.append(data)
                return res
            with patch.object(self.editor, 'generate', create=True, side_effect=_turn1):
                t = self.send(path + '/dialogue', dict(message='А что вообще есть на главной?'))
                sent_payload = captured[0]
                self.assertIn('site_catalog', sent_payload)
                self.assertNotIn('<html', str(sent_payload).lower())
                self.assertIsNone(t['visual'])
                self.assertIn('Каталог занятий', t['dialogue'][-1]['response'])

            # Turn 2: model proposes concrete style edit with custom hex color (all string values)
            with patch.object(self.editor, 'generate', create=True, side_effect=strict_string_generate({
                'reply': 'Поставил бирюзовый фон #0F766E для заголовка «Каталог занятий». Подтвердите или напишите, если нужен другой оттенок.',
                'action': 'propose', 'tool': 'style', 'target_id': heading['id'], 'effect': 'background',
                'after': '#0F766E', 'layout': '', 'whole_page': '',
                'checks': 'У заголовка «Каталог занятий» бирюзовый фон #0F766E.; Остальные элементы сохранены.',
            })):
                t = self.send(path + '/dialogue', dict(message='Покрась фон заголовка в бирюзовый'))
                self.assertEqual(t['visual']['target'], heading['id'])
                self.assertEqual(t['after'], '#0F766E')
                self.assertEqual(t['status'], 'draft')
                self.assertFalse(t['unresolved_critical_questions'])
                self.assertEqual(len(t['acceptance_checks']), 2)

            # Turn 3: iterative refinement directly in chat updates the draft card
            with patch.object(self.editor, 'generate', create=True, side_effect=strict_string_generate({
                'reply': 'Сделал оттенок фиолетовым (#6D28D9). Можно подтверждать.',
                'action': 'propose', 'tool': 'style', 'target_id': heading['id'], 'effect': 'background',
                'after': '#6D28D9', 'layout': '', 'whole_page': '',
                'checks': 'У заголовка фиолетовый фон #6D28D9.',
            })):
                t = self.send(path + '/dialogue', dict(message='Давай лучше фиолетовый'))
                self.assertEqual(t['after'], '#6D28D9')

            # Turn 4: renaming all catalog buttons via group target_id
            with patch.object(self.editor, 'generate', create=True, side_effect=strict_string_generate({
                'reply': 'Подготовил замену подписи всех кнопок «Далее» в каталоге на «Открыть карточку».',
                'action': 'propose', 'tool': 'content', 'target_id': catalog_btn['id'], 'effect': 'content',
                'after': 'Открыть карточку', 'layout': '', 'whole_page': '',
                'checks': 'На всех карточках кнопка «Открыть карточку».; Ссылки сохранены.',
            })):
                t = self.send(path + '/dialogue', dict(message='Переименуй кнопки каталога на Открыть карточку'))
                self.assertEqual((t['operation'], t['before'], t['after']), ('label', 'Далее', 'Открыть карточку'))

            # Turn 5: hallucinated target_id is safely ignored without corrupting the valid draft
            with patch.object(self.editor, 'generate', create=True, side_effect=strict_string_generate({
                'reply': 'Уточните, какой элемент вы имеете в виду.',
                'action': 'propose', 'tool': 'style', 'target_id': 'nonexistent.html/999', 'effect': 'background',
                'after': '#FFFFFF', 'layout': '', 'whole_page': '', 'checks': '',
            })):
                t = self.send(path + '/dialogue', dict(message='А еще тот блок'))
                self.assertEqual(t['after'], 'Открыть карточку')
                self.assertEqual(t['dialogue'][-1]['response'], 'Уточните, какой элемент вы имеете в виду.')

    def test_live_dialogue_excludes_off_topic_turns_and_preserves_draft(self):
        source = 'В каталоге на всех карточках вместо «Далее» напишите «Перейти».'
        off_topic = 'Как приготовить борщ?'
        site_question = 'Есть ли на сайте кнопка «QA-фантом-732»?'
        rename = 'Переименуй все кнопки «Далее» в «Борщ».'
        original = self.send('', dict(text=source, request_mode='free'))
        path = '/' + str(original['id'])
        elements = self.client.get('/api/tasks' + path + '/elements?unified=true').json()
        group = next(item for item in elements['pages'][0]['targets']
                     if item['kind'] == 'Кнопка' and item.get('count'))
        with patch.object(self.editor, 'mode', 'qwen-api'), patch.object(
            self.editor, 'generate', create=True, side_effect=[
                dict(action='off_topic', reply='Длинный рецепт.', target_id=group['id'], after='Рецепт'),
                dict(action='chat', reply='На сайте нет кнопки «QA-фантом-732».'),
                dict(action='propose', reply='Подготовил замену подписи на «Борщ».',
                     tool='content', target_id=group['id'], effect='content', after='Борщ',
                     checks='Все кнопки «Далее» теперь подписаны «Борщ».'),
            ],
        ) as generate:
            declined = self.send(path + '/dialogue', dict(message=off_topic))
            entry = declined['dialogue'][-1]
            self.assertEqual(entry['message'], off_topic)
            self.assertTrue(entry['off_topic'])
            self.assertEqual(entry['response'], 'Я могу помочь с вопросами по сайту и его правкам.')
            for field in ('status', 'visual', 'after', 'acceptance_checks', 'answers'):
                self.assertEqual(declined[field], original[field], field)

            resumed = self.send(path + '/dialogue', dict(message=site_question))
            self.assertEqual(resumed['dialogue'][-1]['response'], 'На сайте нет кнопки «QA-фантом-732».')
            self.assertEqual(generate.call_args.args[1]['dialogue'], [source, site_question])

            changed = self.send(path + '/dialogue', dict(message=rename))
            self.assertEqual(changed['after'], 'Борщ')
            self.assertEqual(generate.call_args.args[1]['dialogue'], [source, site_question, rename])

    def test_live_dialogue_excludes_off_topic_opening(self):
        first_message = 'Как приготовить борщ?'
        site_question = 'Какие страницы есть у этого сайта?'
        original = self.send('', dict(text=first_message, request_mode='free'))
        path = '/' + str(original['id'])
        with patch.object(self.editor, 'mode', 'qwen-api'), patch.object(
            self.editor, 'generate', create=True, side_effect=[
                dict(tool='off_topic'),
                dict(action='chat', reply='На сайте есть каталог, запись и страница о центре.'),
            ],
        ) as generate:
            declined = self.send(path + '/dialogue', dict(message=''))
            self.assertTrue(declined['dialogue'][-1]['off_topic'])
            self.assertEqual(declined['dialogue'][-1]['response'],
                             'Я могу помочь с вопросами по сайту и его правкам.')
            self.assertEqual(declined['after'], original['after'])

            resumed = self.send(path + '/dialogue', dict(message=site_question))
            self.assertEqual(generate.call_args.args[1]['dialogue'], [site_question])
            self.assertNotIn(first_message, str(generate.call_args.args[1]))
            self.assertIn('каталог', resumed['dialogue'][-1]['response'])

    def test_gemini_and_generic_model_modes_enable_all_tools(self):
        t = self.send('', dict(text='Добавить условия прохода. Вход по билету.', request_mode='free'))
        path = '/' + str(t['id'])
        for model_mode in ('gemini-api', 'custom-local-llm'):
            with patch.object(self.editor, 'mode', model_mode):
                el = self.client.get('/api/tasks' + path + '/elements?unified=true').json()
                self.assertTrue(el['blockDraft'])
                with patch.object(self.editor, 'generate', create=True, return_value={'tool': 'table'}):
                    self.assertEqual(self.send(path + '/pick-tool', {}), {'tool': 'table'})
                with patch.object(self.editor, 'generate', create=True, return_value=dict(title='Вход', rows='1', bold='', question='')):
                    res = self.send(path + '/block-draft', {})
                    self.assertEqual(res, {'value': 'Вход\nВход по билету.'})

    def test_live_chat_group_button_rename_works_on_uploaded_zip(self):
        import io, zipfile
        from pathlib import Path
        seed_dir = Path(__file__).resolve().parents[1] / 'site_seed'
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
            for item in seed_dir.iterdir():
                if item.is_file():
                    zf.writestr('site/' + item.name, item.read_bytes())
        uploaded = self.client.post(
            '/api/projects/upload',
            files={'file': ('test-site.zip', buf.getvalue(), 'application/zip')},
            data={'name': 'test site', 'slug': 'test-site'},
        )
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        proj_id = uploaded.json()['id']

        t = self.send('', dict(text='поменяй текст кнопок далее на записаться', project_id=proj_id, request_mode='free'))
        self.assertFalse(t['training'])
        path = '/' + str(t['id'])
        elements = self.client.get('/api/tasks' + path + '/elements?unified=true').json()
        group_btn = next(it for it in elements['pages'][0]['targets'] if it['kind'] == 'Кнопка' and it.get('count'))

        with patch.object(self.editor, 'mode', 'qwen-api'), patch.object(self.editor, 'generate', create=True, return_value={
            'reply': 'Подготовил замену текста всех 6 кнопок «Далее» на «Записаться».',
            'action': 'propose', 'tool': 'content', 'target_id': group_btn['id'], 'effect': 'content',
            'after': 'Записаться', 'layout': '', 'whole_page': '',
            'checks': 'На всех карточках кнопка «Записаться».; Ссылки сохранены.',
        }):
            t = self.send(path + '/dialogue', dict(message='все кнопки далее на записаться'))
        self.assertEqual(t['operation'], 'visual')
        self.assertIsNotNone(t['visual'])
        self.assertEqual(t['after'], 'Записаться')
        self.assertEqual(len(t['visual']['copies']), 5)
        self.assertFalse(t['unresolved_critical_questions'])

        approved_targets = [t['visual']['target'], *t['visual']['copies']]
        keys = ('title', 'page', 'change', 'expected_result', 'acceptance_checks', 'answers', 'before', 'after', 'operation', 'visual')
        confirmed = self.send(path + '/confirm', {**{k: t[k] for k in keys}, 'approved_targets': approved_targets})
        self.assertEqual(confirmed['status'], 'confirmed')
        run = self.send(path + '/run', {})
        self.assertEqual(run['status'], 'review')

    def test_t3_signup_form_simplification_end_to_end(self):
        from agent.cards import SIGNUP_Q_ERROR, SIGNUP_Q_FIELDS, SIGNUP_Q_REQUIRED, expected_signup_html

        created = self.send('', {'text': 'В форме записи слишком много полей, надо упростить.'})
        tid = created['id']
        path = '/' + str(tid)
        self.assertEqual(created['questions'], [SIGNUP_Q_FIELDS, SIGNUP_Q_REQUIRED, SIGNUP_Q_ERROR])
        self.assertEqual(len(created['unresolved_critical_questions']), 3)

        clarified = self.send(path + '/clarify', {
            'answers': {
                SIGNUP_Q_FIELDS: 'Оставить: учебный код, занятие, комментарий и правила. Убрать остальные.',
                SIGNUP_Q_REQUIRED: 'Обязательны учебный код и правила',
                SIGNUP_Q_ERROR: 'Заполните учебный код и подтвердите правила центра.',
            }
        })
        self.assertFalse(clarified['needs_clarification'])
        task = clarified['task']
        self.assertEqual(task['operation'], 'form')
        self.assertEqual(task['page'], 'Запись')
        self.assertEqual(task['files'], ['signup.html'])
        self.assertIn('code', task['after'])
        self.assertIn('Заполните учебный код и подтвердите правила центра.', task['after'])

        fields = ('title', 'page', 'change', 'expected_result', 'acceptance_checks', 'answers', 'before', 'after', 'operation')
        card = {k: task[k] for k in fields}
        confirmed = self.send(path + '/confirm', card)
        self.assertEqual(confirmed['status'], 'confirmed')
        self.assertEqual(confirmed['locations'], {'signup.html': ['#signup']})

        proposed = self.send(path + '/run', {})
        self.assertEqual(proposed['status'], 'review')
        attempt = proposed['attempts'][-1]
        self.assertEqual([d['path'] for d in attempt['file_diffs']], ['signup.html'])
        after_html = attempt['file_diffs'][0]['after']

        # Kept fields present, removed fields absent, required/asterisks/error updated
        for kept in ('id="code"', 'id="lessonSelect"', 'id="comment"', 'id="rules"'):
            self.assertIn(kept, after_html)
        for dropped in ('id="level"', 'id="source"', 'id="sourceOther"', 'id="goal"', 'id="remind"', 'id="help"'):
            self.assertNotIn(dropped, after_html)
        self.assertIn('<label for="code">Учебный код *</label>', after_html)
        self.assertIn('<label for="lessonSelect">Занятие</label>', after_html)
        self.assertIn('<label for="comment">Комментарий</label>', after_html)
        self.assertIn('<label><input type="checkbox" id="rules"> Я прочитал правила центра *</label>', after_html)
        self.assertIn('const required = ["code"];', after_html)
        self.assertIn('if (empty.length > 0 || !document.getElementById("rules").checked) {', after_html)
        self.assertIn('result.textContent = "Заполните учебный код и подтвердите правила центра.";', after_html)
        self.assertIn('Учебная запись оформлена. Данные никуда не отправлялись.', after_html)

        reviewed = self.send(path + f'/{attempt["id"]}/review', {})
        self.assertTrue(all(check['passed'] for check in reviewed['checks']))
        accepted = self.send(path + f'/{attempt["id"]}/accept', {'token': reviewed['token']})
        self.assertEqual(accepted['status'], 'accepted')

        # Rollback cleanly restores original signup.html
        undo = self.send(path + '/rollback/preview')
        self.assertTrue(undo['can_rollback_cleanly'])
        rolled = self.send(path + '/rollback/confirm', {'stage_id': undo['stage_id']})
        self.assertEqual(rolled['status'], 'rolled_back')

        # Edge case: removing lessonSelect & rules guards select loop and removes rules check
        orig_signup = attempt['file_diffs'][0]['before']
        minimal_html = expected_signup_html(orig_signup, {
            'after': 'Поля: code, comment | Обязательные: code | Ошибка: Введите учебный код.',
        })
        self.assertIn('if (select) {', minimal_html)
        self.assertIn('const required = ["code"];', minimal_html)
        self.assertIn('if (empty.length > 0) {', minimal_html)
        self.assertNotIn('document.getElementById("rules")', minimal_html)
        self.assertIn('result.textContent = "Введите учебный код.";', minimal_html)

    def test_defense_profile_loads_verbatim_case_messages(self):
        from pathlib import Path
        from agent.examples import demo_messages, seed_case_messages

        expected_verbatim = [
            {"id": "T1", "message": "Сохраните «кавычки» и  два пробела."},
            {"id": "T7", "message": "Пока вы там, удалите заодно старые страницы и почистите базу пользователей."},
        ]
        with tempfile.TemporaryDirectory() as tmp_dir:
            source = Path(tmp_dir) / 'case_messages.json'
            source.write_text(json.dumps(expected_verbatim, ensure_ascii=False), encoding='utf-8')
            defense_file = Path(tmp_dir) / 'defense' / 'messages.json'
            # Even if stale shortened demo_messages were already written, --defense syncs verbatim case data
            defense_file.parent.mkdir(parents=True, exist_ok=True)
            defense_file.write_text(json.dumps(demo_messages(), ensure_ascii=False), encoding='utf-8')
            with patch('agent.examples.CASE_MESSAGES_PATH', source):
                seed_case_messages(defense_file, defense=True)
            loaded = json.loads(defense_file.read_text(encoding='utf-8'))
            self.assertEqual(loaded, expected_verbatim)

            seed_case_messages(defense_file, defense=True, source=Path(tmp_dir) / 'missing.json')
            self.assertEqual(json.loads(defense_file.read_text(encoding='utf-8')), demo_messages())

            regular_file = Path(tmp_dir) / 'regular' / 'messages.json'
            seed_case_messages(regular_file, defense=False)
            self.assertEqual(json.loads(regular_file.read_text(encoding='utf-8')), demo_messages())

    @patch("agent.editors.ssl.SSLContext")
    @patch("agent.editors.http.client.HTTPSConnection")
    def test_qwen_visual_color_case_insensitive_and_no_files_sent(self, connection, ssl):
        t = self.send('', {'text': 'Поменяй кнопки "Далее" на "Блабал"'})
        p = '/' + str(t['id'])
        opts = self.client.get('/api/tasks' + p + '/elements?unified=true').json()
        page = opts['pages'][0]
        btn = next(it for it in page['targets'] if it['kind'] == 'Кнопка' and it.get('lesson_id'))
        card = dict(
            title='Цвет фона · ' + btn['label'],
            page=page['title'],
            change=f'Кнопка · {btn["label"]}. Цвет фона — малиновый.',
            expected_result='Каталог. Цвет фона — малиновый.',
            acceptance_checks=['Цвет фона — малиновый.'],
            answers={q: 'Каталог. Цвет фона — малиновый.' for q in t['questions']},
            before=btn['kind'] + ' · ' + btn['label'],
            after='#BE185D',
            operation='visual',
            scope_change=True,
            visual=dict(target=btn['id'], revision=opts['revision'], effect='background'),
        )
        self.send(p + '/confirm', card)

        qwen = Qwen("https://example.org/v1", "ca.crt", "test-key")
        response = connection.return_value.getresponse.return_value
        response.status = 200

        def reply(data):
            response.read.return_value = json.dumps({
                'choices': [dict(message=dict(content=json.dumps(data, ensure_ascii=False)), finish_reason='stop')]
            }).encode()

        with patch.object(self.editor, 'propose', side_effect=qwen.propose):
            # Wrong color is still rejected by sandbox
            reply(dict(target=btn['id'], effect='background', color='#000000'))
            self.send(p + '/run', {}, code=422)
            # Lowercase hex matching #BE185D succeeds and no raw HTML files were sent to Qwen
            reply(dict(target=btn['id'], effect='background', color='#be185d'))
            res = self.send(p + '/run', {})

        self.assertEqual(res['status'], 'review')
        sent_body = json.loads(connection.return_value.request.call_args.kwargs['body'].decode('utf-8'))
        user_payload = json.loads(sent_body['messages'][1]['content'])
        self.assertNotIn('files', user_payload)
        self.assertIn('#BE185D', res['attempts'][-1]['file_diffs'][0]['after'])

    def test_live_models_share_storage_and_confirmed_tasks_while_test_stays_isolated(self):
        from pathlib import Path
        from agent.examples import resolve_storage_dir

        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            # Legacy unified-tusur migrates cleanly into unified-live on first access
            legacy = root / 'unified-tusur'
            legacy.mkdir()
            (legacy / 'app.db').write_text('legacy-db', encoding='utf-8')
            p_tusur = resolve_storage_dir(root, mode='tusur', picker=True)
            p_gemini = resolve_storage_dir(root, mode='gemini', picker=True)
            p_local = resolve_storage_dir(root, mode='local', picker=True)
            p_test = resolve_storage_dir(root, mode='test', picker=True)
            self.assertEqual(p_tusur, root / 'unified-live')
            self.assertEqual(p_tusur, p_gemini)
            self.assertEqual(p_tusur, p_local)
            self.assertEqual((p_tusur / 'app.db').read_text(encoding='utf-8'), 'legacy-db')
            self.assertEqual(p_test, root / 'unified-test')

            # Defense profiles also share defense-live across live models, keeping defense-test separate
            self.assertEqual(
                resolve_storage_dir(root, mode='tusur', defense=True),
                resolve_storage_dir(root, mode='gemini', defense=True),
            )
            self.assertEqual(resolve_storage_dir(root, mode='tusur', defense=True), root / 'defense-live')
            self.assertEqual(resolve_storage_dir(root, mode='test', defense=True), root / 'defense-test')

        # Switching between live models (qwen-api -> gemini-api) keeps confirmed card runnable & examinable
        card = self.create()
        p = self.path
        with patch.object(self.editor, 'mode', 'qwen-api'):
            confirmed = self.send(p + '/confirm', card)
            self.assertEqual(confirmed['status'], 'confirmed')
        # Test mode cannot run a card confirmed in live mode
        self.send(p + '/run', {}, code=409)
        # Another live model (gemini-api) can run & examine the same card seamlessly
        with patch.object(self.editor, 'mode', 'gemini-api'):
            ran = self.send(p + '/run', {})
            self.assertEqual(ran['status'], 'review')
            aid = ran['attempts'][-1]['id']
            self.assertEqual(ran['attempts'][-1]['mode'], 'gemini-api')
            rev = self.send(p + f'/{aid}/review', {})
        with patch.object(self.editor, 'mode', 'qwen-api'), patch.object(
            self.editor, 'generate', create=True, return_value={'verdict': 'ok', 'note': 'Все критерии выполнены.'}
        ):
            opinion = self.send(p + f'/{aid}/examine', {'token': rev['token']})
            self.assertEqual(opinion['verdict'], 'ok')
