import io
import stat
import unittest
import zipfile

from app.services.site_archive import LegacyNames, read_site_archive
from app.services.site_files import MAX_FILE_BYTES, SandboxError


def build_zip(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries:
            archive.writestr(name, content)
    return buffer.getvalue()


class SiteArchiveTests(unittest.TestCase):
    def test_import_nested_files_and_read_only_assets(self):
        data = build_zip([
            ("site/index.html", "<h1>Привет</h1>"),
            ("site/pages/about.htm", "<p>Новости</p>"),
            ("site/assets/logo.svg", b'<svg xmlns="http://www.w3.org/2000/svg"/>'),
        ])
        files = read_site_archive(data)
        self.assertEqual(list(files), ["index.html", "pages/about.htm", "assets/logo.svg"])
        self.assertIn("Привет", files["index.html"])
        self.assertIsInstance(files["assets/logo.svg"], bytes)

    def test_finder_metadata_is_not_part_of_the_site(self):
        archive = build_zip([("park/index.html", "Парк"), ("park/.DS_Store", b"mac"),
                             ("__MACOSX/park/._index.html", b"sidecar")])
        self.assertEqual(read_site_archive(archive), {"index.html":"Парк"})

    def test_legacy_requires_choice_and_preserves_utf8(self):
        raw = "парк.html".encode("cp866")
        data = build_zip([("index.html", "Старт"), ("park.html", "Парк"),
                          ("афиша.html", "События")]).replace(b"park.html", raw)
        with self.assertRaises(LegacyNames) as problem:
            read_site_archive(data)
        self.assertEqual(problem.exception.choices, {"cp866":"парк.html", "cp437":raw.decode("cp437")})
        for encoding, name in problem.exception.choices.items():
            files = read_site_archive(data, legacy_encoding=encoding)
            self.assertEqual(files, {"index.html":"Старт", name:"Парк", "афиша.html":"События"})
        with self.assertRaises(SandboxError):
            read_site_archive(data, legacy_encoding="unknown")

    def test_legacy_path_checks_after_choice(self):
        raw = "парк.html".encode("cp866")
        for extra in ["ПАРК.html", "парк.html", "парк.html/about.htm"]:
            data = build_zip([("park.html", "Первый"), (extra, "Второй")]).replace(b"park.html", raw)
            with self.subTest(extra=extra), self.assertRaises(SandboxError):
                read_site_archive(data, legacy_encoding="cp866")

    def test_reject_paths_and_unsupported_content(self):
        symlink = zipfile.ZipInfo("link.html")
        symlink.create_system = 3
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        for name, content in [
            ("../escape.html", b"x"), ("site/../escape.html", b"x"),
            ("page\\..\\escape.html", b"x"), ("/escape.html", b"x"),
            ("C:/escape.html", b"x"), ("index.html:secret", b"x"),
            (".git/config", b"x"), ("NUL.html", b"x"), ("drop.exe", b"x"),
            ("index.HTML", b"duplicate"), ("page.htm", b"\xff"), (symlink, b"index.html"),
        ]:
            with self.subTest(name=name), self.assertRaises(SandboxError):
                read_site_archive(build_zip([("index.html", b"example"), (name, content)]))
        with self.assertRaises(SandboxError):
            read_site_archive(b"invalid archive")

    def test_reject_oversized_compressed_file(self):
        with self.assertRaises(SandboxError) as failure:
            read_site_archive(build_zip([("index.html", b"x" * (MAX_FILE_BYTES + 1))]))
        self.assertEqual(failure.exception.status, 413)
