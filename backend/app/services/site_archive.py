"""Read a ZIP into a validated static-site snapshot before writing it to disk."""

import io
import stat
import zipfile
import zlib

from app.services.site_files import SandboxError, decode_file, file_limit, path_key, path_parts, site_entry

MAX_ARCHIVE_BYTES = 16 * 1024 * 1024
MAX_EXPANDED_BYTES = 24 * 1024 * 1024
MAX_MEMBERS = 300


class LegacyNames(SandboxError):
    """The ZIP does not say which code page was used for its file names."""

    def __init__(self, path, alternative):
        super().__init__("Выберите кодировку имён файлов в ZIP.", 409)
        self.choices = {"cp437": path, "cp866": alternative}


def read_site_archive(data, *, legacy_encoding=None):
    if legacy_encoding not in (None, "cp437", "cp866"):
        raise SandboxError("Неизвестная кодировка имён в ZIP.")
    if len(data) > MAX_ARCHIVE_BYTES:
        raise SandboxError("ZIP превышает 16 МБ.", 413)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return _read_members(archive, legacy_encoding)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, UnicodeError, zlib.error) as error:
        raise SandboxError("Некорректный ZIP или неподдерживаемое сжатие.") from error


def _read_members(archive, legacy_encoding):
    members = archive.infolist()
    if len(members) > MAX_MEMBERS:
        raise SandboxError("В ZIP больше 300 записей.", 413)

    paths = {}
    seen_members = set()
    files = {}
    total = 0
    for member in members:
        folder = member.is_dir()
        path = member.orig_filename.removesuffix("/") if folder else member.orig_filename
        # Finder writes metadata alongside ordinary website files. Never unpack it.
        if path.split("/", 1)[0] == "__MACOSX" or path.split("/")[-1] == ".DS_Store":
            continue
        if not (member.flag_bits & 0x800) and not path.isascii():
            # zipfile decodes unflagged bytes as CP437. Keep the ZipInfo intact
            # for header and CRC checks. Validate the selected path below.
            alternative = path.encode("cp437").decode("cp866")
            if legacy_encoding is None and alternative != path:
                path_parts(path)
                raise LegacyNames(path, alternative)
            if legacy_encoding == "cp866":
                path = alternative
        parts = path_parts(path)
        file_type = stat.S_IFMT(member.external_attr >> 16)
        expected_type = stat.S_IFDIR if folder else stat.S_IFREG
        if file_type not in (0, expected_type) or member.external_attr & 0x400:
            raise SandboxError("ZIP может содержать только обычные файлы и каталоги.")
        if member.flag_bits & 1:
            raise SandboxError("Зашифрованные ZIP недоступны.")
        key = path_key(path)
        if key in seen_members:
            raise SandboxError(f"Повторяющийся путь в ZIP: {path!r}.")
        seen_members.add(key)
        for depth in range(1, len(parts) + 1):
            prefix = "/".join(parts[:depth])
            shape = (prefix, folder or depth < len(parts))
            if paths.setdefault(path_key(prefix), shape) != shape:
                raise SandboxError(f"Конфликт путей в ZIP: {prefix!r}.")
        if folder:
            continue
        limit = file_limit(path)
        total += member.file_size
        if member.file_size > limit or total > MAX_EXPANDED_BYTES:
            raise SandboxError("Распакованный ZIP превышает допустимый размер.", 413)
        files[path] = member

    if not site_entry(files):
        raise SandboxError("В ZIP нужна хотя бы одна HTML-страница.")
    # Archives made from a folder normally have one enclosing directory.
    prefix = next(iter(files)).split("/")[0] + "/"
    strip_prefix = all(name.startswith(prefix) for name in files)
    snapshot = {}
    actual_total = 0
    for path, member in files.items():
        name = path.removeprefix(prefix) if strip_prefix else path
        with archive.open(member) as source:
            raw = source.read(file_limit(name) + 1)
        actual_total += len(raw)
        if actual_total > MAX_EXPANDED_BYTES:
            raise SandboxError("Распакованный ZIP превышает допустимый размер.", 413)
        snapshot[name] = decode_file(name, raw)
    return snapshot
