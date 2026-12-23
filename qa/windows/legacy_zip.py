"""Probe legacy Russian ZIP filenames with UTF-8 HTML contents."""
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.services.site_archive import read_site_archive

name = "парк.html"
archive = BytesIO()
with ZipFile(archive, "w") as z:
    z.writestr("index.html", f'<a href="{name}">Парк</a>')
    z.writestr("park.html", "<h1>Парк</h1>")
# Equal-length substitution in local and central headers, no UTF-8 flag.
data = archive.getvalue().replace(b"park.html", name.encode("cp866"))
with ZipFile(BytesIO(data), metadata_encoding="cp866") as z:
    assert name in z.namelist()
pages = read_site_archive(data)
print(ascii(list(pages)))
assert name in pages, "CP866 filename no longer matches the link in index.html"
