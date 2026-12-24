"""Create a self-contained synthetic museum ZIP. Never overwrite an existing file."""
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile


PAGES = {
    "index.html": ("Музей реки", "Город у воды", "Карты, модели кораблей и истории о жизни на берегу."),
    "архив/лето.html": ("Экскурсии", "Летний маршрут", "Группа собирается у макета старого причала."),
    "архив/зима.html": ("Лекторий", "Зимний маршрут", "Встречаемся в читальном зале на втором этаже."),
}

STYLE = """
* {box-sizing:border-box}
body {margin:0; color:#113b39; background:#f7f5eb; font:17px/1.5 system-ui,sans-serif}
nav,main {max-width:780px; margin:auto; padding:24px clamp(18px,5vw,44px)}
nav {display:flex; gap:20px; flex-wrap:wrap; border-bottom:1px solid #b5cfc4}
a {color:inherit; text-underline-offset:5px}
small {letter-spacing:.1em; text-transform:uppercase; font-weight:650; color:#9b4a2d}
h1 {font:normal clamp(32px,8vw,65px)/1.1 Georgia,serif; margin:14px 0 24px}
section {padding:20px; border-radius:14px; background:#dbebe4; margin:20px 0}
h2 {margin:0 0 12px; font-size:1.15em}
th,td {padding:10px 0; text-align:left; border-top:1px solid #a7c7b9}
td {text-align:right}
summary {cursor:pointer}
main>a {background:#113b39; color:white; padding:10px 20px; border-radius:28px; display:inline-block; text-decoration:none}
"""


def create(destination):
    with ZipFile(destination, "x", compression=ZIP_DEFLATED) as archive:
        archive.writestr("museum.css", STYLE)
        for name, (title, subtitle, text) in PAGES.items():
            root = "../" if "/" in name else ""
            archive.writestr(name, f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><link rel="stylesheet" href="{root}museum.css"></head>
<body><nav><a href="{root}index.html">Главная</a>
<a href="{root}архив/лето.html">Лето</a><a href="{root}архив/зима.html">Зима</a></nav>
<main><small>{subtitle}</small><h1>{title}</h1>
<p>{text}</p><a href="{root}архив/лето.html">Программа</a></main></body></html>""")


if __name__ == "__main__":
    create(Path(sys.argv[1] if len(sys.argv) > 1 else "Музей.zip"))
