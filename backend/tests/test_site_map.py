import io
import json
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from agent.routing import TOOLS
from app.services.git_sandbox import site_contents, snapshot_hash
from app.services.site_archive import read_site_archive
from app.services.site_map import build_site_map, describe_site, find_elements
from app.services.visual import options, targets


SEED = Path(__file__).resolve().parents[1] / "site_seed"


class TrainingSiteTests(unittest.TestCase):
    def setUp(self):
        self.files = site_contents(SEED)
        self.site = build_site_map(self.files)

    def test_registration_form_and_editor_revision(self):
        editor = options(self.files)
        self.assertEqual(self.site["revision"], editor["revision"])
        self.assertEqual(self.site["page_count"], 4)
        page = next(item for item in self.site["pages"] if item["path"] == "signup.html")
        self.assertEqual(page["headings"], ["Запись на занятие"])
        self.assertEqual(page["forms"][0]["fields"], [
            "Учебный код *", "Занятие *", "Уровень подготовки *", "Откуда вы узнали о центре *",
            "Если «Другое», уточните *", "Зачем вы идёте на занятие *", "Удобное время для напоминания *",
            "Нужна ли помощь в навигации по зданию *", "Комментарий *", "Я прочитал правила центра *",
        ])
        match = find_elements(self.site, "«Записаться»", page="signup.html", kind="кнопка")
        expected = next(target for target in targets(self.files, "signup.html") if target["label"] == "Записаться")
        self.assertEqual(match["status"], "unique")
        self.assertEqual(match["matches"][0]["id"], expected["id"])
        self.assertIn("content", match["matches"][0]["tools"])
        form = find_elements(self.site, "запись", kind="Форма")["matches"][0]
        self.assertEqual((form["path"], form["id"], form["tools"]), ("signup.html", None, []))
        description = describe_site(self.site, page="signup.html")["text"]
        self.assertIn("Учебный код *", description)
        self.assertIn("Я прочитал правила центра *", description)
        self.assertNotIn("TEST-01", description)

    def test_catalogue_template_counts_physical_buttons_using_editor_ids(self):
        result = find_elements(self.site, "Далее", kind="Кнопка", limit=1)
        self.assertEqual((result["status"], result["total"], len(result["matches"])), ("ambiguous", 6, 1))
        all_matches = find_elements(self.site, "Далее", kind="Кнопка")["matches"]
        expected = [item["id"] for item in targets(self.files, "index.html")
                    if item.get("group") == "#catalog > .card > a.button"]
        self.assertEqual([item["id"] for item in all_matches], expected)
        self.assertTrue(all(item["source"] == "editor-template" for item in all_matches))
        self.assertNotIn("lesson.html?id=", json.dumps(self.site, ensure_ascii=False))

    def test_hidden_or_commented_template_is_not_invented(self):
        invisible = {**self.files, "index.html": self.files["index.html"].replace(
            '<div class="catalog" id="catalog">', '<div hidden class="catalog" id="catalog">')}
        self.assertEqual(find_elements(build_site_map(invisible), "Далее", kind="Кнопка")["total"], 0)
        commented = {**self.files, "index.html": self.files["index.html"]
                     .replace("<script>", "<!-- <script>").replace("  </script>", "  </script> -->")}
        self.assertEqual(find_elements(build_site_map(commented), "Далее", kind="Кнопка")["total"], 0)


class SnapshotTests(unittest.TestCase):
    def test_nested_cyrillic_zip_paths_and_repeated_buttons(self):
        folder = "Раздел/Ёлка.HTML"
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("index.html", "<h1>Главная</h1><button>Подробнее</button>")
            archive.writestr(folder, "<h1>Ёлка</h1><button>Подробнее</button><button>Подробнее</button>")
        files = read_site_archive(data.getvalue())
        site = build_site_map(files)
        all_hits = find_elements(site, "«ПОДРОБНЕЕ»", kind="КНОПКА", limit=1)
        self.assertEqual((all_hits["status"], all_hits["total"], len(all_hits["matches"])), ("ambiguous", 3, 1))
        page_hits = find_elements(site, "подроб", page=folder)
        self.assertEqual((page_hits["status"], page_hits["total"]), ("ambiguous", 2))
        self.assertEqual([item["id"] for item in page_hits["matches"]],
                         [item["id"] for item in targets(files, folder) if item["kind"] == "Кнопка"])
        self.assertEqual(find_elements(site, "елка", page=folder, kind="Заголовок")["status"], "unique")
        self.assertEqual(find_elements(site, "подробнее", page=folder.casefold())["status"], "not_found")
        self.assertEqual(find_elements(site, "платёж")["total"], 0)
        self.assertIn(folder, describe_site(site)["text"])
        self.assertIn("Повторяющиеся элементы", describe_site(site)["text"])

    def test_exact_precedes_partial_and_limit_does_not_change_total(self):
        files = {"index.html": "<button>Чай</button><button>Чай с мёдом</button><button>Мёд</button>"}
        site = build_site_map(files)
        exact = find_elements(site, " “ ЧАЙ ” ", limit=0)
        self.assertEqual((exact["status"], exact["matches"], exact["total"]), ("unique", [], 1))
        self.assertEqual(find_elements(site, "Чай   с мед")["status"], "unique")
        self.assertEqual(find_elements(site, "ай")["status"], "not_found")

    def test_partial_pages_and_elements_cannot_look_unique(self):
        files = {
            "index.html": "<button>Запись</button><button>Запись</button>",
            "Справка.html": "<h1>Справка</h1>",
        }
        with patch("app.services.site_map.build.MAX_ELEMENTS_PER_PAGE", 1):
            site = build_site_map(files)
        result = find_elements(site, "Запись", limit=1)
        self.assertEqual((result["status"], result["total"], result["complete"]), ("ambiguous", 1, False))
        self.assertEqual(find_elements(site, "Несуществующий")["complete"], False)
        self.assertEqual(find_elements(site, "Справка", page="Справка.html")["status"], "unique")
        with patch("app.services.site_map.build.MAX_PAGES", 1):
            limited = build_site_map(files)
        self.assertEqual((limited["page_count"], len(limited["pages"])), (2, 1))
        self.assertFalse(find_elements(limited, "Справка", page="Справка.html")["complete"])
        self.assertIn("Часть карты", describe_site(limited)["text"])

    def test_unclosed_html_and_fallback_for_missing_title(self):
        site = build_site_map({"index.html": "<main><button>Открыть</button><p>Описание"})
        page = site["pages"][0]
        self.assertEqual((page["title"], page["title_source"], page["headings"]), ("index.html", "path", []))
        self.assertEqual(find_elements(site, "Открыть")["status"], "unique")
        self.assertIn("заголовок не указан", describe_site(site, page="index.html")["text"])
        self.assertIn("нет сведений", describe_site(site, page="missing.html")["text"])
        empty = describe_site(build_site_map({}))
        self.assertIn("Доступных страниц в карте нет", empty["text"])

    def test_hidden_markup_values_urls_and_credentials_are_not_returned(self):
        source = """
          <title>Сайт</title><h1>Поддержка</h1>
          <form action="https://example.test?auth=ACTION_VALUE">
            <legend>Обратная связь</legend>
            <input id="hidden-field" type="HIDDEN" value="HIDDEN_VALUE">
            <label for="hidden-field">HIDDEN_LABEL</label>
            <label for="first">Первое <b>поле</b></label>
            <input id="first" value="INPUT_VALUE" placeholder="PLACEHOLDER_VALUE">
            <label><textarea>TEXTAREA_VALUE</textarea>Сообщение</label>
            <select id="color"><option value="OPTION_VALUE">OPTION_TEXT</option></select>
            <label for="color">Тема письма</label>
            <label hidden><input type="text">HIDDEN_WRAPPER</label>
            <button type="submit" value="BUTTON_VALUE">Отправить</button>
          </form>
          <button style="display: none !important">HIDDEN_STYLE</button>
          <section aria-hidden="true"><button>HIDDEN_TREE</button></section>
          <script>const item = '<button>SCRIPT_VALUE</button>';</script>
          <style>.x { content: 'STYLE_VALUE' }</style><!-- COMMENT_VALUE -->
          <template><button>TEMPLATE_VALUE</button></template>
          <details><summary>Закрытый раздел</summary><button>DETAILS_VALUE</button></details>
          <dialog><button>DIALOG_VALUE</button></dialog>
          <details open><summary>Открытый раздел</summary><button>В открытом разделе</button></details>
          <a href="other.html?key=HREF_VALUE">Связаться на other.html?token=VISIBLE_QUERY</a>
          <p>Привет Bearer BEARER_VALUE. Пароль: PASSWORD_VALUE</p>
        """
        site = build_site_map({"index.html": source, "picture.png": b"ASSET_VALUE"})
        forms = site["pages"][0]["forms"]
        self.assertEqual(forms, [{
            "label": "Обратная связь", "fields": ["Первое поле", "Сообщение", "Тема письма"],
        }])
        packed = json.dumps(site, ensure_ascii=False) + describe_site(site)["text"]
        for marker in ("ACTION_VALUE", "HIDDEN_VALUE", "HIDDEN_LABEL", "INPUT_VALUE", "PLACEHOLDER_VALUE",
                       "TEXTAREA_VALUE", "OPTION_VALUE", "OPTION_TEXT", "HIDDEN_WRAPPER", "BUTTON_VALUE",
                       "HIDDEN_STYLE", "HIDDEN_TREE", "SCRIPT_VALUE", "STYLE_VALUE", "COMMENT_VALUE",
                       "TEMPLATE_VALUE", "HREF_VALUE", "VISIBLE_QUERY", "BEARER_VALUE", "PASSWORD_VALUE",
                       "ASSET_VALUE", "DETAILS_VALUE", "DIALOG_VALUE"):
            self.assertNotIn(marker, packed)
        self.assertEqual(find_elements(site, "Отправить", kind="Кнопка")["status"], "unique")
        self.assertEqual(find_elements(site, "В открытом разделе", kind="Кнопка")["status"], "unique")

    def test_long_content_and_summary_budget(self):
        text = "длинный заголовок " * 400
        site = build_site_map({"index.html": f"<h1>{text}</h1><button>Записаться</button>"})
        self.assertLessEqual(len(site["pages"][0]["headings"][0]), 240)
        self.assertEqual(find_elements(site, "Записаться")["status"], "ambiguous")
        for size in (0, 1, 80):
            brief = describe_site(site, max_chars=size)
            self.assertLessEqual(len(brief["text"]), size)
            self.assertTrue(brief["truncated"])

    def test_maps_do_not_share_state_and_follow_the_current_snapshot(self):
        alpha = {"index.html": "<button>Купить</button>", "logo.png": b"first"}
        beta = {"index.html": "<button>Узнать</button>"}
        old = build_site_map(alpha)
        private = build_site_map(beta)
        modified = build_site_map({**alpha, "index.html": "<h1>Новости</h1><button>Перейти</button>"})
        self.assertEqual(old["revision"], snapshot_hash(alpha))
        self.assertNotEqual(old["revision"], private["revision"])
        self.assertNotEqual(old["revision"], modified["revision"])
        self.assertEqual(find_elements(old, "Купить")["status"], "unique")
        self.assertEqual(find_elements(private, "Купить")["status"], "not_found")
        self.assertEqual(find_elements(modified, "Купить")["status"], "not_found")
        self.assertEqual(find_elements(modified, "Перейти")["status"], "unique")
        self.assertNotEqual(old["revision"], build_site_map({**alpha, "logo.png": b"second"})["revision"])
        all_tools = {name for page in modified["pages"] for element in page["elements"] for name in element["tools"]}
        self.assertTrue(all_tools.issubset(TOOLS))


if __name__ == "__main__":
    unittest.main()
