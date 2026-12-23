"""Names and formats allowed in imported static sites."""

import re
import unicodedata
from pathlib import PurePosixPath


TEXT_TYPES = {
    ".html": "text/html", ".htm": "text/html", ".css": "text/css",
    ".js": "text/javascript", ".mjs": "text/javascript",
    ".json": "application/json", ".txt": "text/plain",
}
ASSET_TYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".webp": "image/webp", ".avif": "image/avif",
    ".ico": "image/x-icon", ".svg": "image/svg+xml",
    ".woff": "font/woff", ".woff2": "font/woff2",
}
SITE_TYPES = {**TEXT_TYPES, **ASSET_TYPES}
MAX_FILE_BYTES = 256 * 1024
MAX_ASSET_BYTES = 4 * 1024 * 1024


class SandboxError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def path_parts(name):
    parts = name.split("/")
    if len(name) > 180 or len(parts) > 12:
        raise SandboxError("Слишком длинный путь в проекте.")
    for part in parts:
        if (
            not part or part.startswith(".") or part.endswith((".", " "))
            or re.search(r'[<>:"\\|?*~\x00-\x1f\x7f]', part)
            or re.fullmatch(r"con|prn|aux|nul|conin\$|conout\$|com[0-9¹²³]|lpt[0-9¹²³]",
                            part.split(".")[0].rstrip().lower())
        ):
            raise SandboxError(f"Недопустимый путь проекта: {name!r}.")
    return parts


def path_key(name):
    return unicodedata.normalize("NFC", name).casefold()


def extension(name):
    return PurePosixPath(name).suffix.lower()


def file_limit(name):
    suffix = extension(name)
    if suffix not in SITE_TYPES:
        raise SandboxError(f"Тип файла запрещён: {name!r}.")
    return MAX_FILE_BYTES if suffix in TEXT_TYPES else MAX_ASSET_BYTES


def decode_file(name, data, *, conflict_preview=False):
    if len(data) > file_limit(name):
        raise SandboxError(f"Файл слишком велик: {name}.", 413)
    if extension(name) in ASSET_TYPES:
        if not data:
            raise SandboxError(f"Пустой ресурс: {name}.")
        return data
    try:
        contents = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise SandboxError(f"Файл должен быть в UTF-8: {name}.") from error
    if not conflict_preview and (not contents.strip() or "\0" in contents):
        raise SandboxError(f"Пустой или двоичный файл запрещён: {name}.")
    return contents


def site_entry(files):
    pages = sorted(name for name in files if extension(name) in {".html", ".htm"})
    return next((name for name in pages if name.lower() == "index.html"),
                next((name for name in pages if PurePosixPath(name).name.lower() == "index.html"),
                     pages[0] if pages else None))
