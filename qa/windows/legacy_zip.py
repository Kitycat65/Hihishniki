"""Probe legacy Russian ZIP filenames with UTF-8 HTML contents."""
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.services.site_archive import LegacyNames, read_site_archive

name = "парк.html"
archive = BytesIO()
with ZipFile(archive, "w") as z:
    z.writestr("index.html", f'<a href="{name}">Парк</a>')
    z.writestr("park.html", "<h1>Парк</h1>")
# Equal-length substitution in local and central headers, no UTF-8 flag.
data = archive.getvalue().replace(b"park.html", name.encode("cp866"))
if __name__ == "__main__":
    try:
        read_site_archive(data)
    except LegacyNames as problem:
        assert problem.choices["cp866"] == name
        assert problem.choices["cp437"] == name.encode("cp866").decode("cp437")
    else:
        raise AssertionError("Expected an encoding choice before import")
    pages = read_site_archive(data, legacy_encoding="cp866")
    assert name in pages and name in pages["index.html"]
    if len(sys.argv) > 1:
        with Path(sys.argv[1]).open("xb") as output:
            output.write(data)
    print("OK CP866 and matching link")
