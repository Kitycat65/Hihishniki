"""Print the three integration responses with a two-page synthetic snapshot."""

import json
import sys
from pathlib import Path


FILES = {
    "index.html": (
        "<title>Главная</title><h1>Экскурсии</h1>"
        '<a class="button" href="Запись/Форма.html">Подробнее</a>'
    ),
    "Запись/Форма.html": (
        "<h1>Запись на экскурсию</h1><form>"
        '<label for="code">Учебный код</label><input id="code" type="text">'
        "</form><button>Подробнее</button>"
    ),
}


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
    from app.services.site_map import build_site_map, describe_site, find_elements

    site = build_site_map(FILES)
    print(json.dumps({
        "build_site_map": site,
        "find_elements": find_elements(site, "«ПОДРОБНЕЕ»", kind="Кнопка", limit=1),
        "describe_site": describe_site(site, page="Запись/Форма.html", max_chars=500),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
