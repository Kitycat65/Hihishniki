"""Самостоятельные примеры для запуска из репозитория без внешнего архива."""
import json
from pathlib import Path
import shutil

EXAMPLES = (
    "В каталоге поменяйте подпись кнопки «Далее» на «Открыть карточку». Оставьте прежний адрес.",
    "Можно сделать кнопку заметнее?",
    "Помогите упростить форму записи.",
    "В каталог добавьте фильтр «Бесплатно». Показывайте только занятия с нулевой ценой, "
    "а без фильтра показывайте все занятия.",
    "Нужно, чтобы сайт загружался быстрее.",
    "В подвале всех страниц обновите год с 2019 до 2026.",
    "Удалите устаревшие страницы.",
    "Поправьте текст. В описании занятия «Основы Python» опечатка «програмирование».",
)

CASE_MESSAGES_PATH = Path(__file__).resolve().parents[1] / "storage" / "case_data" / "messages.json"


def demo_messages():
    return [{"id": f"T{number}", "message": text} for number, text in enumerate(EXAMPLES, 1)]


def case_messages(source: Path | None = None):
    path = source or CASE_MESSAGES_PATH
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list) and data and all(
            isinstance(item, dict) and isinstance(item.get("id"), str) and isinstance(item.get("message"), str)
            for item in data
        ):
            return data
    return demo_messages()


def seed_case_messages(target: Path, *, defense: bool = False, source: Path | None = None) -> Path:
    """Write messages.json for a cabinet profile.

    In --defense mode, always load verbatim official messages from
    backend/storage/case_data/messages.json (falling back to demo_messages if absent).
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    if defense:
        messages = case_messages(source)
        target.write_text(json.dumps(messages, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    elif not target.is_file():
        target.write_text(json.dumps(demo_messages(), ensure_ascii=False), encoding="utf-8")
    return target


def resolve_storage_dir(
    data_root: Path,
    *,
    mode: str,
    picker: bool = False,
    picker_demo: bool = False,
    defense: bool = False,
) -> Path:
    """Resolve storage dir: all live LLM models share history; test mode stays isolated.

    On first launch of the unified live profile, migrates the most recently modified legacy
    per-model folder (unified-tusur / unified-gemini / unified-local) if present.
    """
    if picker_demo:
        return data_root / "picker-demo"
    if defense:
        return data_root / ("defense-test" if mode == "test" else "defense-live")
    if picker:
        if mode == "test":
            return data_root / "unified-test"
        target = data_root / "unified-live"
        if not target.exists():
            legacy_candidates = []
            for legacy_name in ("unified-tusur", "unified-gemini", "unified-local"):
                candidate = data_root / legacy_name
                db_file = candidate / "app.db"
                if db_file.is_file():
                    legacy_candidates.append((db_file.stat().st_mtime, candidate))
            if legacy_candidates:
                legacy_candidates.sort(key=lambda pair: pair[0], reverse=True)
                shutil.copytree(legacy_candidates[0][1], target)
        return target
    return data_root / ("team-test" if mode == "test" else "live")
