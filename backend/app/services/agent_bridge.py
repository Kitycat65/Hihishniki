from __future__ import annotations

"""
AGENT & GIT SANDBOX BRIDGE (Unified Backend Dev 1 + Backend Dev 2)
==================================================================

Uses Backend Dev 2's production-grade `GitSandbox` (`app/services/git_sandbox.py`)
under the hood for:
  - Atomic Git commits via temporary clone + `git bundle`
  - Snapshot integrity checks (`snapshot_hash` + `base_commit`)
  - Strict sandbox validation (no symlinks, no path traversal, no empty/deleted files)
  - Two-step selective rollback with conflict detection (`preview_rollback` + `confirm_rollback`)

Backend Dev 2 only needs to tune `_call_qwen_llm(...)` once Qwen API credentials arrive.
"""

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import (
    AGENT_MODE,
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_MODEL,
    LLM_TIMEOUT_SECONDS,
    STORAGE_DIR,
)
from app.services.git_sandbox import (
    GitSandbox,
    SandboxError,
    tracked_files,
)
from app.services.site_files import extension, site_entry

DEFAULT_SITE_FILES = ("index.html", "lesson.html", "signup.html", "about.html", "styles.css", "catalog.js")

# Shared singleton sandbox instance used by all routers & preview routes
sandbox = GitSandbox(STORAGE_DIR, preview_base="/preview/staging")


@dataclass
class AgentRunResult:
    mode: str
    stage_id: str
    preview_url: str | None
    changed_files: list[str]
    diff: str
    file_diffs: list[dict[str, Any]]
    summary: str
    prompt_used: str
    warnings: list[str] = field(default_factory=list)


@dataclass
class RollbackPreviewResult:
    stage_id: str
    preview_url: str | None
    can_rollback_cleanly: bool
    has_conflicts: bool
    conflict_files: list[str]
    conflict_details: str
    changed_files: list[str]
    diff: str
    file_diffs: list[dict[str, Any]]


def resolve_sandbox_page(
    page_text: str,
    files: list[str],
    available: list[str] | None = None,
) -> str:
    """Resolve the card's page against this project's tracked HTML files."""
    avail = list(available) if available is not None else list(DEFAULT_SITE_FILES)
    pages = sorted(
        (name for name in avail if extension(name) in {".html", ".htm"}),
        key=len,
        reverse=True,
    )
    if page_text in pages:
        return page_text
    for name in pages:
        if name.casefold() in (page_text or "").casefold():
            return name
    return next((name for name in _normalize_task_files(files, pages)), site_entry(pages) or "index.html")


def _normalize_task_files(files: list[str], available: Any = None) -> list[str]:
    avail = available if available is not None else DEFAULT_SITE_FILES
    result: list[str] = []
    for raw in files or []:
        cleaned = (raw or "").strip().replace("\\", "/").lstrip("/")
        if cleaned not in avail and cleaned.startswith("site/"):
            cleaned = cleaned[len("site/") :]
        if cleaned in avail and cleaned not in result:
            result.append(cleaned)
    return result


def _normalize_title_for_sandbox(title: str, task_id: int) -> str:
    single_line = re.sub(r"[\x00-\x1f\x7f]+", " ", (title or "").strip())
    single_line = re.sub(r"\s+", " ", single_line).strip()
    if not single_line:
        single_line = f"Task {task_id}"
    return single_line[:160]


def _run_extra_html_css_checks(file_diffs: list[dict[str, Any]]) -> list[str]:
    warnings: list[str] = []
    for fd in file_diffs:
        path = fd["path"]
        before = fd["before"]
        after = fd["after"]

        if path.endswith(".html"):
            for tag in ("<header", "<main", "<footer"):
                if tag in before.lower() and tag not in after.lower():
                    warnings.append(
                        f"В файле {path} пропал структурный блок {tag}> — возможна потеря контента."
                    )

        for match in re.finditer(r"(?:^|[;\s{])width\s*:\s*(\d+)px", after, flags=re.IGNORECASE):
            px = int(match.group(1))
            if px > 375 and match.group(0) not in before:
                warnings.append(
                    f"В файле {path} добавлена фиксированная ширина {px}px (> 375px) — риск горизонтального скролла на 375 px."
                )
    return warnings


# ---------------------------------------------------------------------------
# Prompt Builder & Qwen / OpenAI-Compatible Client
# ---------------------------------------------------------------------------

def _build_agent_prompt(
    task_payload: dict[str, Any],
    site_snapshot: dict[str, str],
    previous_attempt: dict[str, Any] | None = None,
    available_files: list[str] | None = None,
) -> str:
    parts = [
        "КАРТОЧКА ПОДТВЕРЖДЁННОЙ ЗАДАЧИ:",
        json.dumps(task_payload, ensure_ascii=False, indent=2),
    ]
    if previous_attempt:
        parts.extend(
            [
                "\nПРЕДЫДУЩАЯ ПОПЫТКА БЫЛА ОТКЛОНЕНА ЧЕЛОВЕКОМ.",
                f"Комментарий ревьюера (ОБЯЗАТЕЛЬНО ИСПРАВИТЬ): {previous_attempt.get('comment', '')}",
                f"Предыдущий diff:\n{previous_attempt.get('diff', '')}",
            ]
        )

    if available_files:
        assets = [f for f in available_files if f not in site_snapshot]
        if assets:
            parts.append("\nДОСТУПНЫЕ КАРТИНКИ И РЕСУРСЫ ПРОЕКТА (можно вставлять в <img src=\"...\">):")
            parts.append(", ".join(assets))

    parts.append("\nТЕКУЩИЕ ФАЙЛЫ САЙТА (папка site/):")
    for rel_path, content in site_snapshot.items():
        parts.append(f"\n--- FILE: {rel_path} ---\n{content}")

    return "\n".join(parts)


SYSTEM_PROMPT = """Ты — аккуратный ИИ-агент для внесения точечных правок в статический сайт под контролем человека.
ЖЁСТКИЕ ПРАВИЛА:
1. Выполняй СТРОГО ТОЛЬКО то, что указано в карточке задачи (поля change, expected_result, acceptance_checks). Никакой самодеятельности и лишних улучшений!
2. СТРОГО ЗАПРЕЩЕНО удалять файлы или вырезать существующие разделы сайта.
3. Если передан комментарий ревьюера к отклонённой попытке — строго учти его.
4. Если просят добавить изображение: используй существующий файл из списка ДОСТУПНЫЕ КАРТИНКИ И РЕСУРСЫ ПРОЕКТА (например `assets/photo.png`), либо явно переданный пользователем HTTPS-URL, либо аккуратный встроенный `<svg>` — никогда не придумывай несуществующие локальные файлы или битые ссылки.
5. Верни ТОЛЬКО валидный JSON без markdown-обёртки следующего формата:
{
  "summary": "Краткое описание внесённых изменений на русском",
  "files": [
    {
      "path": "имя_файла_например_index.html",
      "content": "ПОЛНОЕ новое содержимое изменённого файла"
    }
  ]
}
В массив "files" включай ТОЛЬКО те файлы, которые действительно изменились."""


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(cleaned[start : end + 1])
        raise


def _post_llm_with_retry(endpoint: str, headers: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            with httpx.Client(timeout=LLM_TIMEOUT_SECONDS) as client:
                response = client.post(endpoint, headers=headers, json=payload)
                if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                    time.sleep(1.2 * (attempt + 1))
                    continue
                response.raise_for_status()
                return response.json()
        except (httpx.TimeoutException, httpx.HTTPStatusError) as exc:
            last_exc = exc
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code not in (429, 500, 502, 503, 504):
                raise
            if attempt < 2:
                time.sleep(1.2 * (attempt + 1))
                continue
            raise
    raise last_exc or RuntimeError("LLM request failed")


def _call_qwen_llm(user_prompt: str) -> tuple[str, dict[str, str]]:
    if not LLM_BASE_URL:
        raise RuntimeError("LLM_BASE_URL не задан в .env — укажите адрес локального Qwen API")

    endpoint = LLM_BASE_URL.rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint = f"{endpoint}/chat/completions"

    headers = {"Content-Type": "application/json"}
    if LLM_API_KEY:
        headers["Authorization"] = f"Bearer {LLM_API_KEY}"

    payload = {
        "model": LLM_MODEL,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }

    data = _post_llm_with_retry(endpoint, headers, payload)

    content = data["choices"][0]["message"]["content"]
    parsed = _extract_json_object(content)
    changed_map: dict[str, str] = {}
    for item in parsed.get("files") or []:
        raw_path = (item.get("path") or "").strip().replace("\\", "/").lstrip("/")
        if raw_path.startswith("site/"):
            raw_path = raw_path[len("site/") :]
        changed_map[raw_path] = item.get("content")
    summary = parsed.get("summary") or "Правка сгенерирована языковой моделью"
    return summary, changed_map


# ---------------------------------------------------------------------------
# Clarifier Agent (Free-mode chat <-> Strict task card)
# ---------------------------------------------------------------------------

@dataclass
class ClarifierResult:
    mode: str
    assistant_reply: str
    needs_clarification: bool
    card: dict[str, Any]


CLARIFIER_SYSTEM_PROMPT = """Ты — ИИ-агент-уточнитель для веб-сервиса внесения правок на сайт под контролем человека.
Твоя задача: превратить свободное (в том числе расплывчатое или «левое», вроде «сделай всё классно») сообщение заказчика в чёткую карточку задачи, НЕ придумывая требования за заказчика.

ЖЁСТКИЕ ПРАВИЛА:
1. Один запрос = ОДНА задача. Никогда не дроби запрос на несколько задач.
2. Используй только файлы проекта из списка available_site_files.
   Если правка касается всех страниц (например, кнопка/шапка/футер на всех страницах), укажи все нужные файлы в массиве "files".
3. Если запрос расплывчатый, неполный или не указано, ЧТО и ГДЕ именно менять:
   - Поставь "needs_clarification": true.
   - Сформируй 2–4 коротких, конкретных уточняющих вопроса в "unresolved_critical_questions" и продублируй их в "questions".
   - В "assistant_reply" вежливо и кратко (2–4 предложения) объясни, что нужно уточнить, и перечисли вопросы.
4. Если пользователь прислал ответы на вопросы (в поле user_reply) или исходный запрос уже полностью конкретный:
   - Аккуратно заполни поля карточки: title, page, files, change, expected_result, acceptance_checks (минимум 1 проверяемый критерий).
   - Убери решённые вопросы из "unresolved_critical_questions" (если всё ясно — оставь массив пустым [] и поставь "needs_clarification": false).
   - В "assistant_reply" подтверди, что карточка заполнена и готова к проверке и подтверждению человеком.
5. Верни ТОЛЬКО валидный JSON без markdown-обёртки:
{
  "assistant_reply": "Короткий ответ оператору/заказчику на русском",
  "needs_clarification": true,
  "card": {
    "title": "Краткое название задачи",
    "page": "Название страницы или файла, например index.html",
    "files": ["index.html"],
    "change": "Что именно изменить",
    "expected_result": "Какой результат ожидается",
    "acceptance_checks": ["Проверяемый критерий приёмки"],
    "questions": ["Вопрос 1", "Вопрос 2"],
    "unresolved_critical_questions": ["Критический вопрос 1"]
  }
}"""


def _call_clarifier_llm(prompt: str, available_files: list[str]) -> ClarifierResult:
    if not LLM_BASE_URL:
        raise RuntimeError("LLM_BASE_URL не задан в .env")

    endpoint = LLM_BASE_URL.rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint = f"{endpoint}/chat/completions"

    headers = {"Content-Type": "application/json"}
    if LLM_API_KEY:
        headers["Authorization"] = f"Bearer {LLM_API_KEY}"

    payload = {
        "model": LLM_MODEL,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": CLARIFIER_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    }

    data = _post_llm_with_retry(endpoint, headers, payload)

    content = data["choices"][0]["message"]["content"]
    parsed = _extract_json_object(content)
    raw_card = parsed.get("card") or {}
    files = _normalize_task_files(raw_card.get("files") or [], available_files)
    unresolved = [str(q).strip() for q in (raw_card.get("unresolved_critical_questions") or []) if str(q).strip()]
    questions = [str(q).strip() for q in (raw_card.get("questions") or unresolved) if str(q).strip()]
    checks = [str(c).strip() for c in (raw_card.get("acceptance_checks") or []) if str(c).strip()]
    needs_clarification = bool(parsed.get("needs_clarification", bool(unresolved)))

    card = {
        "title": str(raw_card.get("title") or "").strip(),
        "page": str(raw_card.get("page") or "").strip(),
        "files": files,
        "change": str(raw_card.get("change") or "").strip(),
        "expected_result": str(raw_card.get("expected_result") or "").strip(),
        "acceptance_checks": checks,
        "questions": questions,
        "unresolved_critical_questions": unresolved,
    }
    reply = str(parsed.get("assistant_reply") or "").strip()
    if not reply:
        reply = (
            "Нужны уточнения перед передачей агенту. Ответьте на вопросы ниже."
            if needs_clarification
            else "Карточка задачи обновлена. Проверьте поля и подтвердите передачу агенту."
        )
    return ClarifierResult(
        mode="llm",
        assistant_reply=reply,
        needs_clarification=needs_clarification,
        card=card,
    )


def _generate_mock_clarification(
    source_message: str,
    current_card: dict[str, Any],
    available_files: list[str],
    user_reply: str = "",
) -> ClarifierResult:
    text_all = f"{source_message}\n{user_reply}".strip()
    low = text_all.lower()
    vague_markers = ("классно", "красиво", "лучше", "удобнее", "прикольно", "норм", "как-нибудь", "поправь всё")
    is_vague = (len(text_all) < 25 or any(m in low for m in vague_markers)) and not user_reply.strip()

    if is_vague:
        qs = [
            f"На какой именно странице сайта нужно внести изменения ({', '.join(available_files[:4])})?",
            "Какой конкретно элемент нужно изменить (заголовок, кнопка, текст, цвета, форма)?",
            "Какой точный результат вы ожидаете увидеть после правки?",
        ]
        return ClarifierResult(
            mode="mock",
            assistant_reply=(
                "Запрос сейчас слишком общий — чтобы не сломать сайт и не гадать, уточните, пожалуйста:\n"
                + "\n".join(f"{i+1}. {q}" for i, q in enumerate(qs))
            ),
            needs_clarification=True,
            card={
                "title": current_card.get("title") or "Уточнение запроса заказчика",
                "page": current_card.get("page") or "",
                "files": current_card.get("files") or [],
                "change": current_card.get("change") or "",
                "expected_result": current_card.get("expected_result") or "",
                "acceptance_checks": current_card.get("acceptance_checks") or [],
                "questions": qs,
                "unresolved_critical_questions": qs,
            },
        )

    files = _normalize_task_files(current_card.get("files") or [], available_files)
    for fname in available_files:
        if fname.lower() in low and fname not in files:
            files.append(fname)
    if not files:
        files = [site_entry(available_files) or "index.html"]

    change_desc = user_reply.strip() or source_message.strip()
    return ClarifierResult(
        mode="mock",
        assistant_reply="Уточнения учтены, карточка задачи заполнена. Проверьте поля справа и подтвердите передачу агенту.",
        needs_clarification=False,
        card={
            "title": current_card.get("title") or source_message.strip()[:80],
            "page": current_card.get("page") or files[0],
            "files": files,
            "change": change_desc,
            "expected_result": current_card.get("expected_result") or f"На странице {files[0]} применено изменение: {change_desc}",
            "acceptance_checks": current_card.get("acceptance_checks") or [f"Изменение отображается корректно в {files[0]} без поломки вёрстки"],
            "questions": current_card.get("questions") or [],
            "unresolved_critical_questions": [],
        },
    )


def run_clarifier_agent(
    *,
    source_message: str,
    current_card: dict[str, Any],
    user_reply: str = "",
    requested_mode: str = "auto",
    available_files: list[str] | None = None,
) -> ClarifierResult:
    avail = list(available_files) if available_files is not None else list(DEFAULT_SITE_FILES)
    effective_mode = requested_mode if requested_mode in ("llm", "mock") else AGENT_MODE
    if effective_mode == "auto":
        effective_mode = "llm" if LLM_BASE_URL else "mock"

    if effective_mode == "llm":
        prompt_payload = {
            "source_message": source_message,
            "current_card": current_card,
            "user_reply": user_reply,
            "available_site_files": avail,
        }
        return _call_clarifier_llm(json.dumps(prompt_payload, ensure_ascii=False, indent=2), avail)

    return _generate_mock_clarification(source_message, current_card, avail, user_reply)


# ---------------------------------------------------------------------------
# Smart Built-in Mock Generator (Works out-of-the-box before Qwen key arrives)
# ---------------------------------------------------------------------------

def _generate_mock_patches(
    task_payload: dict[str, Any],
    site_snapshot: dict[str, str],
    previous_attempt: dict[str, Any] | None = None,
) -> tuple[str, dict[str, str]]:
    combined_text = " ".join(
        [
            task_payload.get("source_message", ""),
            task_payload.get("title", ""),
            task_payload.get("change", ""),
            (previous_attempt or {}).get("comment", ""),
        ]
    )
    target_files = _normalize_task_files(task_payload.get("files") or [], site_snapshot) or list(site_snapshot)

    patches: dict[str, str] = {}
    notes: list[str] = []

    # 1. Year replacement pattern (e.g. 2019 -> 2026)
    year_match = re.search(r"\b(20\d{2})\b.*?\b(20\d{2})\b", combined_text)
    if year_match and year_match.group(1) != year_match.group(2):
        old_y, new_y = year_match.group(1), year_match.group(2)
        for path in target_files:
            src = patches.get(path, site_snapshot[path])
            if old_y in src:
                patches[path] = src.replace(old_y, new_y)
        if patches:
            notes.append(f"Обновлён год {old_y} → {new_y}")

    # 2. Typo fix pattern ("програмирован..." -> "программирован...")
    if "програмир" in combined_text.lower() or "опечат" in combined_text.lower():
        for path in target_files:
            src = patches.get(path, site_snapshot[path])
            updated = re.sub(
                r"програмирован([а-яё]*)",
                r"программирован\1",
                src,
                flags=re.IGNORECASE,
            )
            if updated != src:
                patches[path] = updated
                notes.append(f"Исправлена опечатка в {path}")

    # 3. Free filter pattern ("Бесплатно", price === 0)
    if "бесплатн" in combined_text.lower() and "фильтр" in combined_text.lower():
        idx_html = patches.get("index.html", site_snapshot.get("index.html", ""))
        cat_js = patches.get("catalog.js", site_snapshot.get("catalog.js", ""))
        if idx_html and 'id="freeOnly"' not in idx_html and "</select>" in idx_html:
            patches["index.html"] = idx_html.replace(
                "</select>",
                '</select>\n        <label style="display:inline-flex;align-items:center;gap:6px;margin-left:8px;">'
                '<input type="checkbox" id="freeOnly" /> Бесплатно</label>',
                1,
            )
        if cat_js and "freeOnly" not in cat_js:
            patches["catalog.js"] = (
                cat_js
                + "\n// Фильтр «Бесплатно» (price === 0)\n"
                + "(function(){\n"
                + "  const cb = document.getElementById('freeOnly');\n"
                + "  if (!cb) return;\n"
                + "  const applyFreeFilter = () => {\n"
                + "    document.querySelectorAll('.card, .lesson-card, [data-price]').forEach((el) => {\n"
                + "      if (!cb.checked) { el.style.display = ''; return; }\n"
                + "      const txt = (el.textContent || '').toLowerCase();\n"
                + "      const isFree = txt.includes('бесплат') || /\\b0\\s*₽/.test(txt) || /цена:\\s*0\\b/.test(txt);\n"
                + "      el.style.display = isFree ? '' : 'none';\n"
                + "    });\n"
                + "  };\n"
                + "  cb.addEventListener('change', applyFreeFilter);\n"
                + "  document.addEventListener('input', () => setTimeout(applyFreeFilter, 0));\n"
                + "  document.addEventListener('change', () => setTimeout(applyFreeFilter, 0));\n"
                + "})();\n"
            )
            notes.append("Добавлен фильтр «Бесплатно» в index.html и catalog.js")

    # 4. Generic quoted string replacement: «Старый текст» -> «Новый текст»
    quoted = re.findall(
        r"«([^»]{1,80})»",
        task_payload.get("change", "") + " " + task_payload.get("source_message", ""),
    )
    # Только если ни одно точное правило выше не сработало (иначе цитаты из описания
    # вроде «Основы Python» / «м» ошибочно превращаются в замену текста).
    if not patches and len(quoted) >= 2 and quoted[0] != quoted[1]:
        old_str, new_str = quoted[0], quoted[1]
        for path in list(dict.fromkeys(target_files + ["index.html", "catalog.js"])):
            if path not in site_snapshot:
                continue
            src = patches.get(path, site_snapshot[path])
            if old_str in src:
                patches[path] = src.replace(old_str, new_str)
                notes.append(f"Заменён текст «{old_str}» → «{new_str}» в {path}")

    # 5. Responsive 375px table fix if mentioned
    if "375" in combined_text and ("таблиц" in combined_text.lower() or "schedule-table" in combined_text.lower()):
        css = patches.get("styles.css", site_snapshot.get("styles.css", ""))
        if "1100px" in css:
            patches["styles.css"] = css.replace("width: 1100px;", "width: 100%; max-width: 100%;")
            notes.append("Исправлена фиксированная ширина таблицы 1100px для 375px")

    # 6. Make button more prominent
    if "button-secondary" in combined_text or ("записаться" in combined_text.lower() and "синей" in combined_text.lower()):
        lesson = patches.get("lesson.html", site_snapshot.get("lesson.html", ""))
        if "button-secondary" in lesson:
            patches["lesson.html"] = lesson.replace("button-secondary", "button")
            notes.append("Обновлён класс кнопки на основной стиль .button в lesson.html")

    summary = (
        "[Mock-режим] " + "; ".join(notes)
        if notes
        else "[Mock-режим] Подготовлена черновая попытка (подключите Qwen в .env для свободной генерации)"
    )
    return summary, patches


# ---------------------------------------------------------------------------
# 4 Public Contract Functions powered by teammate's GitSandbox
# ---------------------------------------------------------------------------

def run_agent(
    *,
    project_slug: str,
    task_id: int,
    task_payload: dict[str, Any],
    previous_attempt: dict[str, Any] | None = None,
    requested_mode: str = "auto",
    manual_files: list[dict[str, str]] | None = None,
    manual_summary: str = "",
) -> AgentRunResult:
    base, names, site_snapshot = sandbox.edit_snapshot(project_slug)
    prompt_used = _build_agent_prompt(task_payload, site_snapshot, previous_attempt, available_files=names)

    effective_mode = requested_mode
    if effective_mode == "auto":
        if AGENT_MODE == "llm" or (AGENT_MODE == "auto" and LLM_BASE_URL):
            effective_mode = "llm"
        else:
            effective_mode = "mock"

    if effective_mode == "manual":
        if not manual_files:
            raise SandboxError("Для режима manual необходимо передать список manual_files", 400)
        changed_map = {
            (m.get("path") or "").strip().replace("\\", "/").lstrip("/"): m.get("content")
            for m in manual_files
        }
        summary = manual_summary or "Ручная правка через операторский интерфейс"
    elif effective_mode == "llm":
        summary, changed_map = _call_qwen_llm(prompt_used)
    else:
        summary, changed_map = _generate_mock_patches(task_payload, site_snapshot, previous_attempt)

    return stage_changes(
        project_slug,
        task_id,
        task_payload,
        effective_mode,
        changed_map,
        summary,
        prompt_used,
        names=names,
        expected_base=base,
    )


def stage_changes(
    project_slug,
    task_id,
    task_payload,
    effective_mode,
    changed_map,
    summary,
    prompt_used,
    *,
    names: list[str] | None = None,
    expected_base: str | None = None,
):
    """Shared staging and diff for the team bridge and a validated local editor."""
    if names is None:
        names = tracked_files(sandbox._project(project_slug))
    page = resolve_sandbox_page(task_payload.get("page", ""), task_payload.get("files") or [], names)
    task_files = _normalize_task_files(task_payload.get("files") or [], names)
    safe_title = _normalize_title_for_sandbox(task_payload.get("title", ""), task_id)

    stage_res = sandbox.create_staging(
        project_id=project_slug,
        task_id=f"t{task_id}",
        title=safe_title,
        page=page,
        task_files=task_files,
        changed_files=changed_map,
        expected_base=expected_base,
    )

    changes = stage_res.get("changes") or []
    changed_files = [ch["path"] for ch in changes]
    unified_diff = "\n".join(ch["unified_diff"] for ch in changes)
    file_diffs = [
        {
            "path": ch["path"],
            "before": ch["before"],
            "after": ch["after"],
            "diff": ch["unified_diff"],
            "lines_added": ch.get("lines_added", 0),
            "lines_removed": ch.get("lines_removed", 0),
        }
        for ch in changes
    ]
    warnings = list(stage_res.get("warnings") or []) + _run_extra_html_css_checks(file_diffs)

    return AgentRunResult(
        mode=effective_mode,
        stage_id=stage_res["stage_id"],
        preview_url=stage_res.get("preview_url"),
        changed_files=changed_files,
        diff=unified_diff,
        file_diffs=file_diffs,
        summary=summary,
        prompt_used=prompt_used,
        warnings=warnings,
    )


def apply_attempt(*, project_slug: str, stage_id: str, task_id: int) -> str:
    res = sandbox.apply_staging(project_slug, stage_id, task_id=f"t{task_id}")
    return res["commit_hash"]


def preview_rollback(
    *,
    project_slug: str,
    task_id: int,
    commit_hash: str,
    page: str = "index.html",
    undo: bool = False,
) -> RollbackPreviewResult:
    res = sandbox.preview_rollback(
        project_id=project_slug,
        task_id=f"t{task_id}",
        commit_hash=commit_hash,
        page=page,
        undo=undo,
    )
    changes = res.get("changes") or []
    changed_files = [ch["path"] for ch in changes]
    unified_diff = "\n".join(ch["unified_diff"] for ch in changes)
    file_diffs = [
        {
            "path": ch["path"],
            "before": ch["before"],
            "after": ch["after"],
            "diff": ch["unified_diff"],
            "lines_added": ch.get("lines_added", 0),
            "lines_removed": ch.get("lines_removed", 0),
        }
        for ch in changes
    ]
    has_conflicts = bool(res.get("has_conflicts"))
    return RollbackPreviewResult(
        stage_id=res["stage_id"],
        preview_url=res.get("preview_url"),
        can_rollback_cleanly=not has_conflicts,
        has_conflicts=has_conflicts,
        conflict_files=list(res.get("conflict_files") or []),
        conflict_details=res.get("conflict_details") or "",
        changed_files=changed_files,
        diff=unified_diff,
        file_diffs=file_diffs,
    )


def confirm_rollback(
    *, project_slug: str, stage_id: str, task_id: int, target: str, undo: bool = False,
) -> str:
    res = sandbox.confirm_rollback(
        project_slug, stage_id, task_id=f"t{task_id}", target=target, undo=undo,
    )
    return res["commit_hash"]
