"""Loopback-only MVP. Reuses the team's Task, Attempt, audit, Git and preview code."""
import json
import logging
import re
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Literal

from sqlalchemy import func
from fastapi import UploadFile, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from agent.dialogue import (
    BLOCK_QUESTIONS,
    OFF_TOPIC_REPLY,
    build_site_catalog,
    chat_tool,
    converse,
    extract,
    interpret,
    matches_topic,
    placement,
    topic,
)
from agent.questions import (
    catalog_edit,
    contextual_question_labels,
    distinct_labels,
    known_details,
    suggest_questions,
)
from agent.routing import classify, quick_tool
from agent.blocks import suggest_block
from agent.cards import Blocked, draft, forbidden, form_fields, is_signup_form_task, normalize_page
from app.config import REPO_DIR, BACKEND_DIR
from app.services.visual import (
    PAGES,
    compile_visual_batch,
    editor_options,
    images,
    lesson_pages,
    options as visual_catalog_options,
    pages_for,
    preset,
    resolve,
    review_locations,
    targets,
    task_options,
    verify_anchor,
    visual_html,
)
from app.services.site_archive import MAX_MEMBERS
from app.database import Base, SessionLocal, engine
from app.main import PREVIEW_HEADERS, serve_live_project_preview, serve_staging_preview
from app.models import ArchivedChat, Task, Attempt, Project, utc_now
from app.routers import projects as project_api
from app.routers import tasks
from app.schemas import AttemptRejectRequest, RollbackConfirmRequest, TaskCreate, TaskDeclineRequest
from app.seed import seed_initial_data, load_case_messages
from app.services.chat_plan import (
    normalize_acceptance_checks,
    plan as plan_visual,
    plan_photo,
    resolve_chat_proposal,
)
from app.services.review import automatic_checks, examine
from app.services.checked import check_card, checked_generator, live, modes_compatible
from app.services.fsm import log_audit
from app.services.journal import align, history, utc
from app.services.git_sandbox import SandboxError, snapshot_hash, site_contents, safe_path, tracked_files
from app.services.agent_bridge import sandbox, run_clarifier_agent
from app.services.clarify_scope import (
    ScopeClarifyInput,
    create_clarified_task,
    mark_returned_for_clarification,
    scope_info,
)
from app.services.scope_extension import (
    ScopeExtensionDecisionInput,
    ScopeExtensionRequestInput,
    approve_scope_extension,
    cancel_scope_extension,
    extension_candidates,
    extension_state,
    has_pending_extension,
    request_scope_extension,
)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(default="", max_length=4000)
    project_id: int | None = Field(default=None, gt=0)
    request_mode: Literal["free", "strict"] = "strict"
    photo: str | None = Field(default=None, max_length=180)
    acceptance_checks: list[str] = Field(default_factory=list, max_length=20)


class ArchiveInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    archived: bool = Field(strict=True)


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: str = Field(max_length=200)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")


class BlockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    layout: Literal["note", "list", "table", "cards", "faq"] = "note"


class Visual(Selection):
    copies: list[str] | None = Field(default=None, max_length=15)
    layout: Literal["note", "list", "table", "cards", "faq"] | None = None
    effect: Literal["text", "background", "frame", "content", "move", "image", "background-image", "block"]
    placement: Literal["after", "before", "replace"] | None = None
    align: Literal["left", "center", "right"] | None = None
    width: int | None = Field(default=None, ge=10, le=100)
    offset_x: int | None = Field(default=None, ge=-2000, le=2000)
    offset_y: int | None = Field(default=None, ge=-2000, le=2000)


class Anchor(Selection):
    label: str = Field(max_length=240)


class VisualEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    visual: Visual
    page: str = Field(max_length=255)
    before: str = Field(max_length=240)
    after: str = Field(max_length=4000)
    all_pages: bool = False
    pages: list[str] | None = Field(default=None, max_length=MAX_MEMBERS)


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(max_length=160)
    page: str
    change: str
    expected_result: str
    acceptance_checks: list[str]
    answers: dict[str, str]
    before: str
    after: str
    operation: Literal["label", "color", "typo", "year", "filter", "form", "visual"] = "label"
    approved_targets: list[str] = Field(default_factory=list, max_length=16)
    visual: Visual | None = None
    visual_edits: list[VisualEdit] = Field(default_factory=list, max_length=16)
    anchor: Anchor | None = None
    scope_change: bool = False
    question_edits: dict[str, str] = Field(default_factory=dict)
    extra_questions: list[str] = Field(default_factory=list, max_length=12)


class Clarification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["auto", "mock"] = "auto"
    message: str = Field(default="", max_length=4000)
    answers: dict[str, str] = Field(default_factory=dict)


class DialogueInput(Clarification):
    photo: str | None = Field(default=None, max_length=180)


class Decision(BaseModel):
    reviewed_files: list[str] = Field(default_factory=list, max_length=MAX_MEMBERS)
    token: str
    marks: list[int] = Field(default_factory=list)


def event(db, task, name, summary, **details):
    log_audit(db, event_type=name, task_id=task.id, project_id=task.project_id,
              summary=summary, details=details)


def snapshot(task):
    return next((e.details for e in reversed(task.audit_logs) if e.event_type == "scope"), None)


def catalog_caption():
    labels = [x["caption"] for x in targets(live("open-city"), "index.html")
              if x.get("count") and x["kind"] == "Кнопка"]
    return labels[0] if len(labels)==1 else ""


def initial_card(project, message, source_id=""):
    training = project.slug == "open-city"
    card = draft(message, source_id if training else "")
    if not training:
        # Imported pages never inherit catalogue-specific operations or file names.
        card.update(files=[], page="", title="", change="", expected_result="",
                    acceptance_checks=[], before="", after="")
        for field in ("lesson", "lesson_id", "operation"):
            card.pop(field, None)
    known_details(card, training)
    return card


def status(task):
    info = next((e.details for e in reversed(task.audit_logs)
                 if e.event_type in ("scope", "draft_saved")), None)
    card = info["card"] if info else initial_card(task.project, task.source_message, task.source_message_id)
    out = tasks.serialize_task(task).model_dump()
    request = next((e.details for e in task.audit_logs if e.event_type=="request_mode"), {})
    reply = next((e.details.get("reply") for e in reversed(task.audit_logs) if e.event_type=="task_clarified"), request.get("reply",""))
    labels = {}
    for entry in task.audit_logs:
        if entry.event_type in ("questions_suggested", "questions_edited"):
            labels.update(entry.details["labels"])
    labels = distinct_labels(task.questions, labels)
    out["dialogue"] = [e.details for e in task.audit_logs if e.event_type=="dialogue"]
    out["request_photo"] = request.get("photo")
    out["photo"] = next((turn["photo"] for turn in reversed(out["dialogue"]) if turn.get("photo")), request.get("photo"))
    out["photo_effect"] = (card.get("chat_plan") or {}).get("photo_effect")
    out.update(structured=not task.questions or not initial_card(task.project, task.source_message, task.source_message_id)["questions"],
               has_suggestions=any(e.event_type=="questions_suggested" for e in task.audit_logs),
               question_labels=labels, request_mode=request.get("mode","strict"), helper_reply=reply,
               training=task.project.slug=="open-city")
    out.update(scope_change=card.get("scope_change", False), anchor=card.get("anchor"), visual=card.get("visual"), before=card["before"], after=card["after"], operation=card.get("operation", "label"),
               answers=card["answers"], lesson_id=card.get("lesson_id"), forbidden=forbidden(task.source_message),
               created_at=utc(task.created_at), updated_at=utc(task.updated_at))
    out["visual_edits"] = card.get("visual_edits", [])
    out["auto_planned"] = bool(card.get("chat_plan"))
    out["locations"] = (info or {}).get("locations", {})
    out["scope_clarification"] = scope_info(task)
    out["scope_extension"] = extension_state(task)
    out.update(history(task, out["attempts"]))
    return out


def prepare(t, body, db, *, confirming=False):
    require(t.status == "draft")
    labels = status(t)["question_labels"].copy()
    require(set(body.answers) <= set(t.questions) and set(body.question_edits) <= set(t.questions),
            "Проверьте список вопросов.")
    if body.question_edits or body.extra_questions:
        require(not confirming, "Сначала сохраните изменённые вопросы и проверьте ответы.")
        for key, text in body.question_edits.items():
            if labels.get(key, key) != text.strip():
                body.answers.pop(key, None)
                labels[key] = text.strip()
        questions = t.questions + [q.strip() for q in body.extra_questions]
        displayed = [labels.get(q,q) for q in questions]
        require(len(questions) <= 24 and len(set(questions)) == len(questions)
                and len(set(displayed)) == len(questions)
                and all(3 <= len(q) <= 240 for q in displayed), "Нужны разные вопросы длиной от 3 до 240 символов.")
        t.questions = questions
        event(db, t, "questions_edited", "Модератор изменил вопросы.", labels=labels)
    original = initial_card(t.project, t.source_message, t.source_message_id)
    visual_selected = bool(body.visual or body.visual_edits)
    require(not body.visual_edits or not (body.visual or body.anchor), "Подтвердите один список правок.")
    structured = not t.questions or not original["questions"]
    original["questions"] = list(t.questions)
    card = original.copy()
    require(not forbidden(t.source_message), "Запрос запрещён.")
    auto_resolved = None
    auto_visual_edits = None
    if confirming and not visual_selected and not body.anchor and not structured and body.operation == "label":
        site_files = live(t.project.slug)
        site_pages = pages_for(site_files)
        raw_page = " ".join(body.page.split())
        selected_page_files: list[str] = []
        if raw_page.casefold() in ("все страницы", "весь сайт", "все"):
            selected_page_files = list(site_pages.keys())
        elif raw_page:
            for token in re.split(r"[,;]+", raw_page):
                tok = token.strip()
                if not tok:
                    continue
                norm = normalize_page(tok)
                matched = next(
                    (
                        fname
                        for fname, title in site_pages.items()
                        if fname.casefold() == tok.casefold()
                        or title.casefold() == tok.casefold()
                        or (norm == "каталог" and fname == "index.html")
                        or (norm == "запись" and fname == "signup.html")
                    ),
                    None,
                )
                if matched and matched not in selected_page_files:
                    selected_page_files.append(matched)
        body_desc = " ".join(
            part.strip()
            for part in (body.change, body.expected_result, body.before, body.after)
            if part and part.strip()
        )
        combined_text = " ".join(
            part
            for part in (
                selected_page_files[0] if len(selected_page_files) == 1 else body.page.strip(),
                body_desc,
            )
            if part
        )
        if combined_text:
            if len(selected_page_files) > 1:
                single_probe = f"{selected_page_files[0]} {body_desc}".strip()
                tool = quick_tool(single_probe)
                if tool != "ask":
                    planned = plan_visual(
                        site_files,
                        tool,
                        single_probe,
                        "",
                        {},
                        {},
                        existing_checks=body.acceptance_checks,
                    )
                    probe_card = planned.get("card") if planned else None
                    if probe_card and probe_card.get("visual", {}).get("effect") in ("background", "text", "frame", "background-image"):
                        lessons = lesson_pages(site_files)
                        page_refs: list[str] = []
                        for fname in selected_page_files:
                            if fname == "lesson.html" and lessons:
                                page_refs.extend(f"lesson.html?id={item['id']}" for item in lessons)
                            else:
                                page_refs.append(fname)
                        first_body = next(
                            (it for it in targets(site_files, selected_page_files[0]) if it["selector"] == "body"),
                            None,
                        )
                        if first_body:
                            edit_visual = Visual(
                                target=first_body["id"],
                                revision=probe_card["visual"]["revision"],
                                effect=probe_card["visual"]["effect"],
                            )
                            auto_visual_edits = [
                                VisualEdit(
                                    visual=edit_visual,
                                    page=site_pages[selected_page_files[0]],
                                    before=probe_card["before"],
                                    after=probe_card["after"],
                                    pages=page_refs,
                                )
                            ]
                            auto_resolved = probe_card
            if not auto_resolved and t.project.slug == "open-city":
                auto_resolved = catalog_edit(combined_text, catalog_caption(), body.before, body.after)
            if not auto_resolved:
                tool = quick_tool(combined_text)
                if tool != "ask":
                    planned = plan_visual(
                        site_files,
                        tool,
                        combined_text,
                        "",
                        {},
                        {},
                        existing_checks=body.acceptance_checks,
                    )
                    if planned and planned.get("card"):
                        auto_resolved = planned["card"]
    if auto_visual_edits and auto_resolved:
        body = body.model_copy(update={
            "operation": "visual",
            "visual": None,
            "visual_edits": auto_visual_edits,
            "page": body.page.strip() or auto_resolved["page"],
            "before": body.before.strip() or auto_resolved["before"],
            "after": body.after.strip() or auto_resolved["after"],
        })
        visual_selected = True
    elif auto_resolved:
        if auto_resolved.get("operation") == "visual" and auto_resolved.get("visual"):
            body = body.model_copy(update={
                "operation": "visual",
                "visual": Visual(**auto_resolved["visual"]),
                "page": body.page.strip() or auto_resolved["page"],
                "before": body.before.strip() or auto_resolved["before"],
                "after": body.after.strip() or auto_resolved["after"],
            })
            visual_selected = True
        elif auto_resolved.get("operation") in ("label", "color"):
            body = body.model_copy(update={
                "operation": auto_resolved["operation"],
                "page": body.page.strip() or auto_resolved["page"],
                "before": body.before.strip() or auto_resolved["before"],
                "after": body.after.strip() or auto_resolved["after"],
            })
    if t.project.slug != "open-city":
        require(not body.anchor and (visual_selected or not confirming), "Для загруженного сайта выберите правку в редакторе или опишите точную правку в карточке.")
    if body.scope_change:
        require(bool(body.anchor) != visual_selected, "Проверьте выбранную правку.")
        card.pop("lesson", None)
        if body.anchor:
            reference = preset(live(t.project.slug), body.operation, year=body.after, lesson=original.get("lesson"))
            card.update(reference)
            original = dict(reference, questions=[])
    else:
        require(t.project.slug != "open-city" or not visual_selected or not structured, "Подтвердите смену правки.")
        require(body.operation == card.get("operation") if card.get("operation")
                else body.operation in ("label", "color", "form", "visual"),
                "Вид правки не соответствует запросу.")
    require((body.operation == "visual") == visual_selected, "Проверьте выбранный элемент.")
    default_files = ["signup.html"] if body.operation == "form" else (card["files"] or ["index.html"])
    card.update(body.model_dump(exclude_none=True, exclude={"question_edits","extra_questions","approved_targets"}), structured=structured, question_labels=labels, unresolved_critical_questions=[
        q for q in t.questions if not body.answers.get(q, "").strip()
    ], files=default_files if t.project.slug == "open-city" else [])
    # Resolve human-entered names against the site, preserving requested new copy.
    page_title = " ".join(body.page.split())
    if t.project.slug == "open-city" and normalize_page(page_title) == "каталог":
        page_title = "Каталог"
    elif t.project.slug == "open-city" and normalize_page(page_title) == "запись":
        page_title = "Запись"
    if t.project.slug == "open-city":
        known = [*PAGES.values(), "Все страницы", original.get("page", "")]
        card["page"] = next((title for title in known if title and title.casefold() == page_title.casefold()), page_title)
    elif visual_selected:
        # Spaces and case can distinguish real archive paths.
        card["page"] = body.page
    if t.project.slug == "open-city" and body.operation in ("label", "color") and body.before and not body.anchor:
        labels = [item["caption"] for item in targets(live(t.project.slug), "index.html")
                  if item.get("count") and item["kind"] == "Кнопка"]
        if len(labels) == 1 and labels[0].casefold() == body.before.strip().casefold():
            card["before"] = labels[0]
    if body.anchor:
        marked_page = verify_anchor(card, live(t.project.slug), dict(original, questions=[]) if structured else original)
        if marked_page:
            card["files"] = [marked_page]
    if body.visual_edits:
        for edit in body.visual_edits:
            if edit.visual.copies:
                require(edit.visual.effect in ("content", "background", "text", "frame"),
                        "Несколько мест доступны для текста и оформления.")
                selection = [edit.visual.target, *edit.visual.copies]
                require(not confirming or set(selection) <= set(body.approved_targets),
                        "Подтвердите выбранные элементы и дополнительные файлы.")
        card["files"] = list(compile_visual_batch(card["visual_edits"], live(t.project.slug)))
    elif body.visual:
        require(body.visual.layout is None or body.visual.effect == "block", "Проверьте формат блока.")
        site = live(t.project.slug)
        name, target = resolve(card, site)
        is_catalog_field = body.visual.effect == "content" and bool(target.get("catalog_field"))
        card["files"] = ["catalog.js"] if is_catalog_field else [name]
        if body.visual.copies:
            require(body.visual.effect in ("content", "background", "text", "frame"),
                    "Несколько мест доступны для текста и оформления.")
            selection = [body.visual.target, *body.visual.copies]
            require(not confirming or body.approved_targets == selection,
                    "Подтвердите выбранные элементы и дополнительные файлы.")
            if not is_catalog_field:
                card["files"] = list(dict.fromkeys(item.rsplit("/", 1)[0] for item in selection))
        if body.visual.effect in ("move","image","background-image","block") or body.visual.copies or is_catalog_field:
            visual_html(card, site)
    if body.operation == "label":
        card.pop("operation")
    for key in ("title", "page", "change", "expected_result", "files", "acceptance_checks",
                "unresolved_critical_questions"):
        setattr(t, key, card[key])
    return card


def require(ok, msg="Обновите карточку и проверьте состояние задачи."):
    if not ok:
        raise HTTPException(409, msg)


_SAFE_SUBDOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def _host_allowed(req_host: str, patterns: list[str]) -> bool:
    if not req_host:
        return False
    for pattern in patterns:
        if req_host == pattern:
            return True
        if pattern.startswith("*."):
            suffix = pattern[1:]
            if req_host.endswith(suffix):
                sub = req_host[: -len(suffix)]
                if _SAFE_SUBDOMAIN_RE.fullmatch(sub):
                    return True
    return False


def create_app(editor, access, port=8765, *, defense=False, allowed_hosts=None):
    @asynccontextmanager
    async def lifespan(_):
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            seed_initial_data(db)
            if defense and db.query(Project).filter(Project.slug != "open-city").first():
                raise RuntimeError("В профиле защиты разрешён только учебный проект.")
            for item in db.query(Task).filter_by(status="in_progress").all():
                item.status = "confirmed"
                db.add(Attempt(task_id=item.id, number=len(item.attempts) + 1, mode=editor.mode,
                               summary="Запуск прерван до получения результата.", decision="blocked",
                               decided_at=utc_now()))
                event(db, item, "interrupted", "Предыдущий запуск прерван. Можно повторить.")
            db.commit()
        yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    host = f"127.0.0.1:{port}"
    extra_hosts = [h.strip().lower() for h in (allowed_hosts or []) if h and h.strip()]
    allowed_patterns = list(dict.fromkeys([host, *extra_hosts]))
    preview = secrets.token_urlsafe(24)
    reviews = {}
    write = Lock()

    @app.middleware("http")
    async def guard(req: Request, call_next):
        req_host = (req.headers.get("host") or "").strip().lower()
        origin = (req.headers.get("origin") or "").strip().lower()
        is_preview = req.url.path.startswith("/view/")
        if not _host_allowed(req_host, allowed_patterns):
            return Response(status_code=403)
        if origin and not (is_preview and origin == "null"):
            allowed_origins = (f"http://{host}",) if not extra_hosts else (f"http://{req_host}", f"https://{req_host}")
            if origin not in allowed_origins:
                return Response(status_code=403)
        if req.method != "GET" or req.url.path.startswith("/api"):
            if not secrets.compare_digest(req.headers.get("x-mvp", "").encode(), access.encode()):
                return Response(status_code=403)
        res = await call_next(req)
        res.headers["Referrer-Policy"] = "no-referrer"
        res.headers["Cache-Control"] = "no-store"
        res.headers["X-Content-Type-Options"] = "nosniff"
        if is_preview:
            # Keep previews within the local cabinet, including images from ZIP files.
            policy = res.headers.get("Content-Security-Policy")
            if policy:
                res.headers["Content-Security-Policy"] = policy.replace(" https: http:", "")
        else:
            res.headers["Content-Security-Policy"] = ("default-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        return res

    @app.exception_handler(Blocked)
    async def invalid(_, err):
        return JSONResponse({"detail": str(err)}, status_code=422)

    @app.exception_handler(SandboxError)
    async def invalid_site(_, err):
        return JSONResponse({"detail": "Проверьте версию рабочей копии."}, status_code=err.status)

    if not defense:
        app.add_api_route("/api/projects/upload", project_api.upload_project, methods=["POST"], status_code=201)

    # Only route selected project operations through the authenticated cabinet.
    for path, handler in (("stats", project_api.get_project_stats),
                          ("journal", project_api.get_change_journal),
                          ("events", project_api.get_project_events),
                          ("diff/{commit_hash}", project_api.diff_commit_against_current),
                          ("", project_api.get_project)):
        app.add_api_route("/api/projects/{project_key}" + ("/" + path if path else ""),
                          handler, methods=["GET"])

    @app.post("/api/projects/{project_key}/assets", status_code=201)
    def asset(project_key: str, file: UploadFile):
        with write, SessionLocal() as db:
            result = project_api.upload_project_asset(project_key, file, "operator", db)
            result["preview_url"] = f"/view/{preview}" + result["preview_url"]
            return result

    @app.delete("/api/projects/{project_key}/assets")
    def remove_asset(project_key: str, path: str = Query(..., min_length=1, max_length=255)):
        with write, SessionLocal() as db:
            return project_api.delete_project_asset(project_key, path, "operator", db)

    @app.get("/api/projects/{project_key}/report")
    def report(project_key: str):
        with SessionLocal() as db:
            project = project_api.resolve_project(db, project_key)
            entries = []
            for t in db.query(Task).filter_by(project_id=project.id, status="accepted").order_by(Task.id):
                info = snapshot(t)
                card = info["card"] if info else {}
                entries.append(dict(id=t.id, title=t.title, request=t.source_message,
                                    page=t.page, change=t.change, result=t.expected_result,
                                    before=card.get("before",""), after=card.get("after",""),
                                    checks=t.acceptance_checks))
            return dict(site=project.name, items=entries)

    @app.get("/api/home")
    def home(project_id: int | None = None):
        with SessionLocal() as db:

            projects = (
                db.query(Project, func.max(Task.updated_at))
                .outerjoin(Task, Task.project_id == Project.id)
                .group_by(Project.id)
                .all()
            )

            sites = [
                {
                    "id": project.id,
                    "name": project.name,
                    "slug": project.slug,
                    "updated": utc(
                        last_update or project.created_at
                    ).timestamp()
                }
                for project, last_update in projects
            ]

            sites.sort(
                key=lambda site: site["updated"],
                reverse=True
            )

            available_ids = {site["id"] for site in sites}

            if project_id not in available_ids:
                project_id = next((s["id"] for s in sites if s["slug"] == "open-city"), None)

            active_tasks = []
            archived_tasks = []

            if project_id is not None:
                chats = (
                    db.query(Task, ArchivedChat.task_id)
                    .outerjoin(ArchivedChat, ArchivedChat.task_id == Task.id)
                    .filter(Task.project_id == project_id)
                    .order_by(Task.updated_at.desc(), Task.id.desc())
                )
                for task, archive_id in chats:
                    items = archived_tasks if archive_id is not None else active_tasks
                    items.append(dict(id=task.id, title=task.title or task.source_message,
                                      status=task.status, project_id=task.project_id))

            return {
                "mode": editor.mode,
                "preview": f"/view/{preview}",
                "sites": sites, "defense": defense,
                "active_project_id": project_id,

                "messages": [
                    {"id": m["id"], "text": m["message"]}
                    for m in load_case_messages() if any(s["id"] == project_id and s["slug"] == "open-city" for s in sites)
                ],

                "tasks": active_tasks,
                "archived_tasks": archived_tasks,
            }

    @app.get("/api/tasks/{tid}/elements")
    def elements(tid: int, unified: bool = False):
        with SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            require(t.status == "draft" and not forbidden(t.source_message))
            training = t.project.slug == "open-city"
            site = live(t.project.slug)
            original = draft(t.source_message)
            original["questions"] = t.questions if original["questions"] else []
            if unified or not training:
                return dict(editor_options(site, original, training), hint=quick_tool(t.source_message), blockDraft=editor.mode!="test")
            return task_options(site, original)

    @app.post("/api/tasks/{tid}/pick-tool")
    def pick_tool(tid: int):
        require(editor.mode != "test", "В тестовом режиме подбор с моделью недоступен.")
        with SessionLocal() as db:
            task = tasks._get_task_or_404(db, tid)
            require(task.status == "draft" and not forbidden(task.source_message))
            message, answers = task.source_message, status(task)["answers"]
        try:
            return dict(tool=classify(editor.generate, message, answers))
        except Exception:
            raise HTTPException(502, "Не удалось подобрать инструмент. Выберите его вручную.") from None

    @app.post("/api/tasks/{tid}/block-draft")
    def block_draft(tid: int, body: BlockRequest):
        # Advisory only. No site access, writes or automatic confirmation.
        require(editor.mode != "test", "В тестовом режиме подсказка модели недоступна.")
        with SessionLocal() as db:
            task = tasks._get_task_or_404(db, tid)
            require(task.status == "draft" and not forbidden(task.source_message))
            current = status(task)
            message = task.source_message
            answers = {q: current["answers"][q] for q in task.questions if current["answers"].get(q)}
        try:
            return suggest_block(editor.generate, message, answers, body.layout)
        except Blocked:
            raise
        except Exception:
            raise HTTPException(502, "Не удалось получить подсказку. Введите текст вручную.") from None

    @app.get("/api/tasks/{tid}")
    def get(tid: int):
        with SessionLocal() as db:
            return status(tasks._get_task_or_404(db, tid))

    @app.post("/api/tasks/{tid}/archive")
    def set_chat_archived(tid: int, body: ArchiveInput):
        with write, SessionLocal() as db:
            tasks._get_task_or_404(db, tid)
            entry = db.get(ArchivedChat, tid)
            if body.archived and entry is None:
                db.add(ArchivedChat(task_id=tid))
            elif not body.archived and entry is not None:
                db.delete(entry)
            db.commit()
        return {"archived": body.archived}

    def _create_draft(db, text: str, project_id: int | None, request_mode: str, photo: str | None = None,
                      acceptance_checks: list[str] | None = None) -> Task:
        mid = next((
            m["id"] for m in load_case_messages()
            if m["message"].strip().casefold() == text.strip().casefold()
        ), "")
        project = tasks._get_project_or_default(db, project_id)
        c = initial_card(project, text, mid)
        reply = ""
        automatic = None
        if photo:
            require(photo in images(live(project.slug)), "Фото не найдено в библиотеке этого сайта.")
            if not forbidden(text):
                questions = ["Где и что изменить?", "Как проверить результат?"]
                c.update(title="Фото для сайта", page="", files=[], change="", expected_result="",
                         acceptance_checks=[], questions=questions, unresolved_critical_questions=questions)
        if not photo and project.slug == "open-city" and not c["title"] and not forbidden(text):
            automatic = catalog_edit(text, catalog_caption())
            if automatic:
                missing = [] if c["page"] == "Каталог" else ["На какой странице находится кнопка?"]
                c.update(automatic)
                c.update(questions=missing, unresolved_critical_questions=missing)
                if missing:
                    c.update(page="", files=[])
        if (
            not photo
            and request_mode == "strict"
            and not forbidden(text)
            and not c["title"]
            and not automatic
            and c["questions"]
            and all(topic(q) in ("goal", "element", "page", "place") for q in c["questions"])
            and not any("заметность" in q for q in c["questions"])
        ):
            strict_tool = quick_tool(text)
            if strict_tool != "ask":
                site_files = live(project.slug)
                planned = plan_visual(
                    site_files,
                    strict_tool,
                    text,
                    "",
                    {},
                    {},
                    existing_checks=acceptance_checks,
                )
                proposal = planned.get("card") if planned else None
                if proposal:
                    c.update(proposal)
                    standard = {
                        "page": c["page"],
                        "element": c["before"],
                        "place": c["page"] + " · " + c["before"],
                        "goal": c["expected_result"],
                    }
                    answers = {q: standard[topic(q)] for q in c["questions"] if topic(q) in standard}
                    pending = [q for q in c["questions"] if q not in answers]
                    c.update(answers=answers, unresolved_critical_questions=pending)
                    if not pending:
                        check_card(c, site_files)
                    automatic = proposal
        if not photo and request_mode == "free" and not forbidden(text) and not c["title"]:
            result = run_clarifier_agent(source_message=text, current_card=c,
                requested_mode="mock", available_files=tracked_files(Path(project.repo_path)))
            # Keep specific questions. Never assume that the first HTML file is the intended page.
            generic = ["Где и что изменить?", "Как проверить результат?"]
            if not c["questions"] or c["questions"] == generic:
                c["questions"] = result.card.get("questions") or generic
                c["unresolved_critical_questions"] = c["questions"]
            c["title"] = result.card.get("title", "")
            reply = "Ответьте на вопросы или выберите элемент на сайте, чтобы уточнить задачу."
        if acceptance_checks:
            c["acceptance_checks"] = list(acceptance_checks)

        out = tasks.create_task(
            TaskCreate(**c, project_id=project_id),
            "operator",
            db
        )
        task = db.get(Task, out.id)
        event(db, task, "request_mode", "Свободный режим" if request_mode=="free" else "Строгий режим",
              mode=request_mode, reply=reply, **({"photo": photo} if photo else {}))
        if automatic:
            summary = (
                "Правка определена по тексту заявки."
                if automatic.get("operation") == "visual"
                else "Подписи определены по заявке и каталогу."
            )
            event(db, task, "draft_saved", summary, card=c)
        elif request_mode == "strict" and not photo and not forbidden(text) and not c["title"] and c["questions"]:
            initial_labels = {}
            if editor.mode != "test":
                try:
                    initial_labels = suggest_questions(editor.generate, text, {}, c["questions"])
                except Exception:
                    initial_labels = {}
            if not initial_labels:
                initial_labels = contextual_question_labels(text, c["questions"])
            if initial_labels and any(initial_labels.get(q, q) != q for q in c["questions"]):
                event(
                    db,
                    task,
                    "questions_suggested",
                    "Вопросы адаптированы под заявку. " + " ".join(initial_labels.values()),
                    mode=editor.mode,
                    labels=distinct_labels(c["questions"], initial_labels),
                )
        return task

    @app.post("/api/tasks")
    def create(body: Input):
        require(body.text.strip() or body.photo, "Напишите пожелание или прикрепите фото.")
        effective_mode = "free" if body.photo else body.request_mode
        clean_checks = normalize_acceptance_checks(body.acceptance_checks)
        if effective_mode == "strict" and "acceptance_checks" in body.model_fields_set and not clean_checks:
            raise Blocked("В строгом режиме укажите хотя бы один критерий проверки.")
        with write, SessionLocal() as db:
            task = _create_draft(db, body.text if body.text.strip() else "Прикреплено фото.", body.project_id,
                                 effective_mode, body.photo, acceptance_checks=clean_checks)
            db.commit()
            return status(task)

    @app.post("/api/tasks/{tid}/dialogue")
    def dialogue(tid:int, body:DialogueInput):
        with SessionLocal() as db:
            task=tasks._get_task_or_404(db,tid)
            state=status(task)
            photo = body.photo or state["photo"]
            reply=body.message.strip()
            preserve_selection = bool(
                state["visual_edits"]
                or state["anchor"]
                or (state["visual"] and not state["auto_planned"] and not body.photo)
            )
            require(state["request_mode"] in ("free", "strict") and task.status=="draft" and not state["forbidden"]
                    and (preserve_selection or photo or task.questions or bool(reply)))
            version=state["journal"][-1]["id"]
            history=state["dialogue"]
            require(not forbidden(reply), "Удаление, команды и публикация недоступны.")
            require(reply or body.photo or not history)
            if reply and not re.search(r"[a-zA-Zа-яА-ЯёЁ0-9#]", reply):
                require(False, "Напишите осмысленный ответ (текст, название элемента или цвет), а не знак препинания.")
            if state["after"] and reply.casefold().strip(" .!") in ("да","ок","окей","подтверждаю","согласен","сделай","запускай"):
                require(False,"Используйте кнопку подтверждения под описанием правки. Черновик пока не запускался.")
            relevant_history = [entry for entry in history if not entry.get("off_topic")]
            source_off_topic = bool(history and history[0].get("off_topic") and not history[0]["message"])
            turns = [] if source_off_topic else [task.source_message]
            turns.extend(entry["message"] for entry in relevant_history if entry["message"])
            if reply:
                turns.append(reply)
            first_turn = turns[0] if turns else ""
            last_rejection = next(
                (a["comment"] for a in reversed(state["attempts"]) if a.get("decision") == "rejected" and a.get("comment")),
                "",
            )
            previous = relevant_history[-1]["key"] if relevant_history else ""
            custom=any(e.event_type=="questions_edited" for e in task.audit_logs)
            prior = {}
            if state["auto_planned"]:
                saved = next(e.details["card"] for e in reversed(task.audit_logs) if e.event_type=="draft_saved")
                prior = saved["chat_plan"]
            slug = task.project.slug
            generic = (not custom and not state["structured"] and
                       all(topic(q) in ("goal","element","page","place") for q in task.questions)
                       and not any("заметность" in q for q in task.questions))
        if not photo and editor.mode != "test" and reply:
            files = live(slug)
            site_catalog = build_site_catalog(visual_catalog_options(files))
            pending_qs = [q for q in task.questions if not state["answers"].get(q, "").strip()]
            current_draft = {
                "page": state["page"],
                "title": state["title"],
                "before": state["before"],
                "after": state["after"],
                "change": state["change"],
                "operation": state["operation"],
                "visual_edits_count": len(state["visual_edits"]),
                "acceptance_checks": state["acceptance_checks"],
            }
            conv = None
            try:
                conv = converse(
                    editor.generate,
                    turns,
                    site_catalog,
                    current_draft=current_draft,
                    unresolved_questions=pending_qs,
                    last_rejection=last_rejection,
                    has_visual_edits=bool(state["visual_edits"]),
                )
            except Exception as exc:
                logging.getLogger(__name__).warning("converse() failed on reply turn: %s", exc)
                conv = None
            if conv is not None:
                with write, SessionLocal() as db:
                    t = tasks._get_task_or_404(db, tid)
                    require(t.status == "draft" and status(t)["journal"][-1]["id"] == version)
                    resolved_card = None
                    if conv["action"] == "propose" and not state["visual_edits"]:
                        candidate_card = resolve_chat_proposal(
                            files,
                            conv,
                            training=state["training"],
                            existing_checks=state["acceptance_checks"],
                        )
                        if candidate_card is not None:
                            card = initial_card(t.project, t.source_message, t.source_message_id)
                            card.update(candidate_card)
                            standard = {
                                "page": card["page"],
                                "element": card["before"],
                                "place": card["page"] + " · " + card["before"],
                                "goal": card["expected_result"],
                            }
                            answers = {
                                **state["answers"],
                                **{q: standard[topic(q)] for q in t.questions if topic(q) in standard},
                            }
                            pending = [q for q in t.questions if not answers.get(q, "").strip()]
                            card.update(
                                chat_plan=dict(tool=conv["tool"], location=reply, raw=conv["after"], need="value"),
                                answers=answers,
                                questions=t.questions,
                                unresolved_critical_questions=pending,
                                question_labels=state["question_labels"],
                            )
                            try:
                                if not pending:
                                    check_card(card, files)
                                resolved_card = card
                            except Blocked:
                                resolved_card = None
                    if resolved_card is not None:
                        require(
                            snapshot_hash(files) == snapshot_hash(live(slug)),
                            "Сайт изменился. Повторите уточнение.",
                        )
                        for name in ("title", "page", "change", "expected_result", "files", "acceptance_checks", "unresolved_critical_questions"):
                            setattr(t, name, resolved_card[name])
                        event(db, t, "dialogue", "Уточнение в свободном режиме.", message=reply, key="", response=conv["reply"], mode=editor.mode, tool=conv["tool"])
                        event(db, t, "draft_saved", "Подготовка карточки по диалогу.", card=resolved_card)
                    else:
                        event(db, t, "dialogue", "Уточнение в свободном режиме.",
                              message=reply, key="", response=conv["reply"], mode=editor.mode, tool=conv["tool"],
                              **({"off_topic": True} if conv["action"] == "off_topic" else {}))
                    db.commit()
                    return status(t)

        if preserve_selection:
            require(reply, "Напишите комментарий или уточните правку в чате.")
            tool = chat_tool(turns)
            mode = "rules"
            count = len(state["visual_edits"])
            if count:
                response = (
                    f"Учёл замечание в чате. Текущий список правок ({count} шт.) сохранён — "
                    "можете продолжить обсуждение здесь или скорректировать список в редакторе."
                )
            else:
                response = (
                    "Учёл замечание в чате. Текущая выбранная правка сохранена — "
                    "напишите, что изменить, или подтвердите карточку."
                )
            with write, SessionLocal() as db:
                t = tasks._get_task_or_404(db, tid)
                require(t.status == "draft" and status(t)["journal"][-1]["id"] == version)
                event(db, t, "dialogue", "Уточнение в свободном режиме.", message=reply, key="", response=response, mode=mode, tool=tool)
                db.commit()
                return status(t)
        facts, suggestion, mode={}, "", "rules"
        tool = chat_tool(turns)
        if not photo and editor.mode!="test":
            try:
                facts,suggestion,tool=extract(editor.generate,[first_turn,*turns[1:][-10:]])
                mode=editor.mode
            except Exception:
                mode="fallback"
        if tool == "off_topic":
            with write, SessionLocal() as db:
                t = tasks._get_task_or_404(db, tid)
                require(t.status == "draft" and status(t)["journal"][-1]["id"] == version)
                event(db, t, "dialogue", "Сообщение вне темы правки.",
                      message=reply, key="", response=OFF_TOPIC_REPLY, mode=mode, tool="ask", off_topic=True)
                db.commit()
                return status(t)
        # Work from one read-only snapshot, without holding the write lock during inference.
        if prior:
            tool = prior["tool"]
        planned = None
        if photo:
            files = live(slug)
            require(photo in images(files), "Фото не найдено в библиотеке этого сайта.")
            location = " ".join(filter(None, (prior.get("photo_location") or prior.get("location") or first_turn, reply)))
            planned = plan_photo(files, photo, location, existing_checks=state["acceptance_checks"])
            tool = "image"
        elif generic and tool!="ask" and not (state["training"] and tool in ("style","content")
                and any("кноп" in m.casefold() or "далее" in m.casefold() for m in turns)
                and not any(re.search(r"перв\w*|основ\w*|python|вёрстк|скетчинг|нейросет|фото|робот", m, re.I) for m in turns)):
            files = live(slug)
            if state["visual"]:
                require(state["visual"]["revision"]==snapshot_hash(files),
                        "Сайт изменился. Повторно выберите элемент в редакторе.")
            try:
                planned = plan_visual(files,tool,first_turn,reply,prior,facts,
                                      editor.generate if editor.mode!="test" else None,
                                      existing_checks=state["acceptance_checks"])
            except Blocked:
                planned = None
        quick_catalog = None
        if not photo and not reply and state["training"]:
            _, _, _, quick_catalog = interpret(
                turns, facts, catalog_caption(), previous, reply, state["answers"].copy(), task.page
            )
        if not photo and not reply and editor.mode != "test" and mode != "fallback" and tool != "ask" and not (planned and planned.get("card")) and not quick_catalog:
            files = live(slug)
            site_catalog = build_site_catalog(visual_catalog_options(files))
            pending_qs = [q for q in task.questions if not state["answers"].get(q, "").strip()]
            try:
                conv = converse(
                    editor.generate,
                    turns,
                    site_catalog,
                    current_draft={"page": state["page"], "title": state["title"]},
                    unresolved_questions=pending_qs,
                )
            except Exception as exc:
                logging.getLogger(__name__).warning("converse() failed on initial turn: %s", exc)
                conv = None
            if conv is not None:
                with write, SessionLocal() as db:
                    t = tasks._get_task_or_404(db, tid)
                    require(t.status == "draft" and status(t)["journal"][-1]["id"] == version)
                    resolved_card = None
                    if conv["action"] == "propose":
                        candidate_card = resolve_chat_proposal(
                            files,
                            conv,
                            training=state["training"],
                            existing_checks=state["acceptance_checks"],
                        )
                        if candidate_card is not None:
                            card = initial_card(t.project, t.source_message, t.source_message_id)
                            card.update(candidate_card)
                            standard = {
                                "page": card["page"],
                                "element": card["before"],
                                "place": card["page"] + " · " + card["before"],
                                "goal": card["expected_result"],
                            }
                            answers = {q: standard[topic(q)] for q in t.questions if topic(q) in standard}
                            pending = [q for q in t.questions if q not in answers]
                            card.update(
                                chat_plan=dict(tool=conv["tool"], location=turns[0], raw=conv["after"], need="value"),
                                answers=answers,
                                questions=t.questions,
                                unresolved_critical_questions=pending,
                                question_labels=state["question_labels"],
                            )
                            try:
                                if not pending:
                                    check_card(card, files)
                                resolved_card = card
                            except Blocked:
                                resolved_card = None
                    if resolved_card is not None:
                        require(
                            snapshot_hash(files) == snapshot_hash(live(slug)),
                            "Сайт изменился. Повторите уточнение.",
                        )
                        for name in ("title", "page", "change", "expected_result", "files", "acceptance_checks", "unresolved_critical_questions"):
                            setattr(t, name, resolved_card[name])
                        event(db, t, "dialogue", "Уточнение в свободном режиме.", message="", key="", response=conv["reply"], mode=editor.mode, tool=conv["tool"])
                        event(db, t, "draft_saved", "Подготовка карточки по диалогу.", card=resolved_card)
                    else:
                        event(db, t, "dialogue", "Уточнение в свободном режиме.",
                              message="", key="", response=conv["reply"], mode=editor.mode, tool=conv["tool"],
                              **({"off_topic": True} if conv["action"] == "off_topic" else {}))
                    db.commit()
                    return status(t)
        fallback_response = None
        if planned and not planned.get("card"):
            raw_question = planned.get("question", "")
            prev_resp = relevant_history[-1]["response"] if relevant_history else ""
            if not photo and raw_question == prev_resp:
                fallback_response = (
                    "Не удалось автоматически сопоставить элемент. "
                    "Напишите страницу и точную надпись элемента или цвет — я соберу карточку прямо здесь."
                )
        with write, SessionLocal() as db:
            t=tasks._get_task_or_404(db,tid)
            require(t.status=="draft" and status(t)["journal"][-1]["id"]==version)
            if planned:
                require(snapshot_hash(files)==snapshot_hash(live(slug)),
                        "Сайт изменился. Повторите уточнение.")
                card=initial_card(t.project,t.source_message,t.source_message_id)
                proposal=planned.pop("card",None)
                question=planned.pop("question","")
                if proposal:
                    card.update(proposal)
                    if photo and (state["structured"] or state["scope_change"]):
                        card["scope_change"] = True
                    standard = {"page":card["page"], "element":card["before"],
                                "place":card["page"]+" · "+card["before"], "goal":card["expected_result"]}
                    answers={q:standard[topic(q)] for q in t.questions if topic(q) in standard}
                    pending=[q for q in t.questions if q not in answers]
                    response=("Проверьте место для фото. Его можно изменить в редакторе."
                              if photo else "Проверьте выбранное место и результат. Если нужно, напишите новое значение.")
                else:
                    answers={}
                    pending=list(t.questions)
                    response=fallback_response or question
                card.update(chat_plan=planned,answers=answers,questions=t.questions,
                            unresolved_critical_questions=pending,question_labels=state["question_labels"])
                if proposal and not pending:
                    check_card(card,files)
                for name in ("title","page","change","expected_result","files","acceptance_checks","unresolved_critical_questions"):
                    setattr(t,name,card[name])
                event(db,t,"dialogue","Выбор инструмента по диалогу.",message=reply,key="",response=response,mode=mode,tool=tool,
                      **({"photo": body.photo} if body.photo else {}))
                event(db,t,"draft_saved","Подготовка карточки по диалогу.",card=card)
                db.commit()
                return status(t)
            require(not state["visual"], "Уточните правку в редакторе.")
            answers=state["answers"].copy()
            if previous and reply and reply.casefold() not in ("не знаю","не уверен","не понял","?"):
                answers[previous]=reply
            training=state["training"]
            page,element,goal,proposal=interpret(turns,facts,catalog_caption() if training else "",
                                                  previous,reply,answers,t.page)
            if not previous and reply and state["after"] and training and state["operation"] in ("label","color"):
                proposal = catalog_edit(reply,catalog_caption()) or catalog_edit("",catalog_caption(),state["before"],reply)
                if not proposal and goal and (facts.get("label","") or facts.get("background","")) in reply:
                    proposal = catalog_edit("",catalog_caption(),state["before"],goal)
                require(proposal, "Укажите новую подпись в кавычках или цвет фона. Для смены элемента откройте карточку.")
            if tool in ("table","note","cards","list","faq","move","image") or custom or any(topic(q)=="other" for q in t.questions):
                proposal=None
            if not custom and training:
                for q in t.questions:
                    value={"page":page,"element":element,"goal":goal if proposal else "",
                           "place":(page+" · "+element) if proposal else ""}.get(topic(q))
                    if value and not answers.get(q):
                        answers[q]=value
            block = tool in BLOCK_QUESTIONS and not custom
            if block:
                location = placement(t.source_message)
                for q in t.questions:
                    if location and topic(q) in ("place","element") and not answers.get(q):
                        answers[q] = location
            pending=[q for q in t.questions if not answers.get(q,"").strip()]
            key=pending[0] if pending else ""
            if training and not pending and not custom and is_signup_form_task(t.source_message, t.questions):
                try:
                    proposal = form_fields(answers)
                except Blocked:
                    proposal = None
            card=initial_card(t.project,t.source_message,t.source_message_id)
            for k in ("title","page","change","expected_result","acceptance_checks","files","before","after","operation"):
                card[k]=state[k]
            if proposal and not pending:
                card.update(proposal)
                response = (
                    proposal["change"] + " Подтверждаете?"
                    if proposal.get("operation") == "form"
                    else proposal["change"] + " Ссылки останутся прежними. Подтверждаете?"
                )
            else:
                if not custom:
                    if training and element and element==catalog_caption():
                        card["before"]=element
                    card["page"]=page or next((v for q,v in answers.items() if topic(q)=="page"),"")
                    if element:
                        card["title"]=element[:160]
                    if goal:
                        card.update(change=" · ".join(filter(None,[element,goal])),expected_result=goal,
                                    acceptance_checks=[goal])
                if key:
                    response=state["question_labels"].get(key,key)
                    if (not custom and matches_topic(suggestion,key) and suggestion.endswith("?") and len(suggestion)<=220
                            and suggestion.count("?")==1 and not forbidden(suggestion)
                            and not any(e["response"].casefold()==suggestion.casefold() for e in history)):
                        response=suggestion
                    if block and topic(key)=="goal":
                        response=BLOCK_QUESTIONS[tool]
                    elif block and topic(key) in ("place","element"):
                        response="Под каким заголовком или абзацем разместить блок?"
                else:
                    response=(
                        "Уточните, что и на какой странице изменить (текст, цвет, блок или картинку), "
                        "и я соберу карточку прямо в чате."
                    )
            card.update(answers=answers,questions=t.questions,unresolved_critical_questions=pending,
                        question_labels=state["question_labels"])
            for name in ("title","page","change","expected_result","files","acceptance_checks","unresolved_critical_questions"):
                setattr(t,name,card[name])
            event(db,t,"dialogue","Уточнение в свободном режиме.",message=reply,key=key,response=response,mode=mode,tool=tool)
            event(db,t,"draft_saved","Карточка обновлена по диалогу.",card=card)
            db.commit()
            return status(t)

    @app.post("/api/tasks/{tid}/return-for-clarification")
    def return_for_clarification(tid: int):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            mark_returned_for_clarification(db, t)
            return status(t)

    @app.post("/api/tasks/{tid}/clarify-scope")
    def clarify_scope(tid: int, body: ScopeClarifyInput):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            new_task, duplicate = create_clarified_task(db, t, body, _create_draft)
            return dict(source_task=status(t), new_task=status(new_task), duplicate=duplicate)

    @app.post("/api/tasks/{tid}/questions")
    def questions(tid: int):
        # Never pass the project, card, files or the editing prompt to this call.
        require(editor.mode != "test", "В тестовом режиме нет модели.")
        with SessionLocal() as db:
            task = tasks._get_task_or_404(db, tid)
            current = status(task)
            require(task.status == "draft" and not forbidden(task.source_message)
                    and not current["visual"] and not current["visual_edits"] and not current["anchor"])
            answers = {current["question_labels"].get(q, q): current["answers"][q]
                       for q in task.questions if current["answers"].get(q, "").strip()}
            pending = [q for q in task.questions if not current["answers"].get(q, "").strip()]
            require(pending, "Нет открытых вопросов.")
            version = current["journal"][-1]["id"]
            message = task.source_message
        try:
            labels = suggest_questions(editor.generate, message, answers, pending)
        except Exception:
            raise HTTPException(502, "Не удалось получить вопросы от модели. Оставили прежние вопросы.") from None
        # The moderator may have changed the draft while the model was running.
        with write, SessionLocal() as db:
            task = tasks._get_task_or_404(db, tid)
            require(task.status == "draft" and status(task)["journal"][-1]["id"] == version)
            labels = distinct_labels(task.questions, {**current["question_labels"], **labels})
            event(db, task, "questions_suggested", "Модель предложила вопросы. " + " ".join(labels.values()),
                  mode=editor.mode, labels=labels)
            db.commit()
            return status(task)

    @app.post("/api/tasks/{tid}/clarify")
    def clarify(tid: int, body: Clarification):
        # Before confirmation, use the team's local clarifier without disclosing any files.
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            current = status(t)
            require(t.status=="draft" and not forbidden(t.source_message)
                    and not current["visual"] and not current["visual_edits"] and not current["anchor"],
                    "Уточняйте задачу до выбора правки.")
            require(set(body.answers) <= set(t.questions))
            require(not forbidden(body.message) and not any(forbidden(v) for v in body.answers.values()),
                    "Удаление, команды и публикация недоступны.")
            answers = {**current["answers"], **body.answers}
            pending = [q for q in t.questions if not answers.get(q, "").strip()]
            if pending and body.message.strip():
                answers[pending.pop(0)] = body.message.strip()
            reply = " ".join(answers.get(q,"").strip() for q in t.questions).strip() or body.message.strip()
            result = run_clarifier_agent(source_message=t.source_message,
                current_card={k:current[k] for k in ("title","page","files","change","expected_result","acceptance_checks","questions")},
                user_reply=reply,requested_mode="mock",available_files=tracked_files(Path(t.project.repo_path)))
            card = initial_card(t.project, t.source_message, t.source_message_id)
            automatic = None
            if not card["title"]:
                # A description is useful to a human, but does not authorize file access.
                # A visual choice below will bind the actual file and exact edit.
                def answer_for(*starts):
                    return next((answers[q].strip() for q in t.questions
                                 if q.startswith(starts) and answers.get(q, "").strip()), "")

                page = answer_for("На какой")
                element = answer_for("Какой конкретно элемент", "Какую кнопку")
                goal = answer_for("Какой точный результат", "Как проверить", "Что именно изменить", "Какой результат")
                t.page = page or t.page
                if t.project.slug=="open-city" and normalize_page(t.page)=="каталог":
                    t.page="Каталог"
                if element and (not t.title or t.title == "Уточнение запроса заказчика"):
                    t.title = element[:160]
                elif not t.title:
                    t.title = result.card.get("title", "")
                t.change = answer_for("Где и что") or " · ".join(filter(None,[element, goal])) or t.change
                if not current["before"] and t.project.slug == "open-city" and element:
                    labels = [x["caption"] for x in targets(live(t.project.slug), "index.html")
                              if x.get("count") and x["kind"] == "Кнопка"]
                    current["before"] = next((x for x in labels if x.casefold() == element.strip(' «»"').casefold()), "")
                if t.project.slug=="open-city" and t.page=="Каталог" and not pending:
                    automatic = catalog_edit(t.source_message, catalog_caption(), element or current["before"], goal)
                elif t.project.slug == "open-city" and not pending and is_signup_form_task(t.source_message, t.questions):
                    try:
                        automatic = form_fields(answers)
                    except Blocked:
                        automatic = None
                if not automatic and not pending:
                    combined = " ".join(part for part in (t.source_message, reply) if part).strip()
                    clarify_tool = quick_tool(combined)
                    if clarify_tool != "ask":
                        site_files = live(t.project.slug)
                        planned = plan_visual(
                            site_files,
                            clarify_tool,
                            combined,
                            "",
                            {},
                            {},
                            existing_checks=current.get("acceptance_checks"),
                        )
                        if planned and planned.get("card"):
                            automatic = planned["card"]
                            card.update(automatic)
                if automatic:
                    current.update(automatic)
                    for key in ("title","page","files","change","expected_result","acceptance_checks"):
                        setattr(t, key, automatic[key])
                elif goal and goal.casefold() not in ("кнопка", "кнопку", "текст", "заголовок"):
                    t.expected_result = goal
                    t.acceptance_checks = [goal]
            card.update({k:getattr(t,k) for k in ("title","page","files","change","expected_result","acceptance_checks")})
            t.unresolved_critical_questions=pending
            card.update(question_labels=current["question_labels"],answers=answers,questions=t.questions,unresolved_critical_questions=pending,
                        before=current["before"],after=current["after"],operation=current["operation"])
            message = pending[0] if pending else "Ответы учтены. Проверьте карточку и выберите точную правку."
            if automatic:
                message = "Ответы учтены. Карточка заполнена. Проверьте правку перед подтверждением."
            event(db,t,"task_clarified","Уточнения сохранены.",mode=result.mode,reply=message)
            event(db,t,"draft_saved","Сохранена карточка с ответами.",card=card)
            db.commit()
            return dict(task=status(t), assistant_reply=message, questions=pending,
                        needs_clarification=bool(pending), mode=result.mode)

    @app.post("/api/tasks/{tid}/save")
    def save(tid: int, body: Fields):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            card = prepare(t, body, db)
            event(db, t, "draft_saved", "Сохранён черновик.", card=card)
            db.commit()
            return status(t)

    @app.post("/api/tasks/{tid}/decline")
    def decline(tid: int, body: TaskDeclineRequest):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            tasks.decline_task(tid, body, "operator", db)
            reviews.pop(tid, None)
            return status(t)

    @app.post("/api/tasks/{tid}/confirm")
    def confirm(tid: int, body: Fields):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            require(set(body.answers) == set(t.questions), "Ответьте на все вопросы.")
            card = prepare(t, body, db, confirming=True)
            site = live(t.project.slug)
            check_card(card, site)
            card.update(human_confirmed=True, status="confirmed")
            event(db, t, "scope", "Зафиксированы ответы, объём правки и версия сайта.",
                  card=card, base=snapshot_hash(site), mode=editor.mode, locations=review_locations(card, site))
            tasks.confirm_task_card(tid, "operator", db)
            return status(t)

    @app.post("/api/tasks/{tid}/edit")
    def edit(tid: int):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            require(t.status in ("confirmed", "rejected"))
            tasks.unconfirm_task_card(tid, "operator", db)
            return status(t)

    @app.post("/api/tasks/{tid}/run")
    def run(tid: int):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            require(not forbidden(t.source_message), "Запрещённую заявку нельзя передать редактору.")
            require(not has_pending_extension(t), "Сначала завершите согласование расширения объёма правки.")
            info = snapshot(t)
            require(info and t.human_confirmed and t.status in ("confirmed", "rejected"),
                    "Сначала подтвердите заполненную карточку.")
            require(modes_compatible(info["mode"], editor.mode),
                    "Нельзя смешивать тестовый режим и живую модель. Создайте новую карточку.")
            try:
                tasks.execute_attempt(tid, None, "operator", db, checked_generator(
                    editor, info["card"], info["base"], info["mode"], full_files=defense))
            except HTTPException as error:
                if t.status in ("confirmed", "rejected"):
                    db.add(Attempt(task_id=tid, number=len(t.attempts) + 1, mode=editor.mode,
                                   summary=str(error.detail), decision="blocked", decided_at=utc_now()))
                    db.commit()
                raise
            return status(t)

    def verify(t, a):
        info = snapshot(t)
        before = live(t.project.slug)
        stage = sandbox._stage(a.staging_name)
        metadata = json.loads(safe_path(stage, "metadata.json").read_text(encoding="utf-8"))
        require(info and snapshot_hash(before) == info["base"]
                and metadata["base_commit"] == sandbox._head(sandbox._project(t.project.slug)),
                "Сайт изменился. Верните попытку на доработку и заново подтвердите карточку.")
        changes = check_card(info["card"], before)
        expected = {**before, **changes}
        actual = site_contents(safe_path(stage, "site"))
        diffs = a.file_diffs
        require(actual == expected and not a.warnings and len(diffs) == len(changes)
                and {f["path"] for f in diffs} == changes.keys()
                and all(f["before"] == before[f["path"]] and f["after"] == changes[f["path"]] for f in diffs),
                "Черновик изменился. Верните его с комментарием.")
        return snapshot_hash(actual)

    def current(db, tid, aid):
        t = tasks._get_task_or_404(db, tid)
        require(t.status == "review" and t.attempts and t.attempts[-1].id == aid
                and t.attempts[-1].decision == "pending")
        return t, t.attempts[-1]

    @app.post("/api/tasks/{tid}/{aid}/review")
    def review(tid: int, aid: int):
        with write, SessionLocal() as db:
            t, a = current(db, tid, aid)
            digest = verify(t, a)
            token = secrets.token_urlsafe()
            reviews[tid] = (aid, digest, token)
            checks = automatic_checks(snapshot(t)["card"], a.file_diffs, live(t.project.slug).get("catalog.js",""))
            previous = next((e.details["opinion"] for e in reversed(t.audit_logs)
                             if e.event_type=="model_review" and e.details["attempt_id"]==aid), None)
            event(db, t, "review", f"Открыт просмотр попытки №{a.number}.", checks=checks)
            db.commit()
            return dict(token=token, task=status(t), checks=checks, opinion=previous)

    @app.post("/api/tasks/{tid}/{aid}/examine")
    def examine_attempt(tid: int, aid: int, body: Decision):
        require(editor.mode != "test", "Тестовый режим не вызывает модель.")
        with write, SessionLocal() as db:
            t, a = current(db, tid, aid)
            require(reviews.get(tid) == (aid, verify(t, a), body.token))
            require(modes_compatible(a.mode, editor.mode), "Тестовый режим не проверяется живой моделью.")
            card, changes = snapshot(t)["card"], a.file_diffs
        try:
            opinion = examine(editor.generate, card, changes)
        except Exception:
            raise HTTPException(502, "Проверяющий не ответил. Сравните версии вручную или повторите.") from None
        with write, SessionLocal() as db:
            t, a = current(db, tid, aid)
            require(reviews.get(tid) == (aid, verify(t, a), body.token), "Откройте актуальную попытку.")
            event(db, t, "model_review", f"Проверка ИИ · попытка №{a.number}. " + opinion["note"],
                  attempt_id=aid, opinion=opinion, mode=editor.mode)
            db.commit()
            return opinion

    @app.post("/api/tasks/{tid}/{aid}/accept")
    def accept(tid: int, aid: int, body: Decision):
        with write, SessionLocal() as db:
            t, a = current(db, tid, aid)
            require(reviews.get(tid) == (aid, verify(t, a), body.token),
                    "Откройте актуальную попытку для просмотра.")
            card = snapshot(t)["card"]
            if card.get("visual_edits") or (card.get("visual") or {}).get("copies"):
                files = [f["path"] for f in a.file_diffs]
                require(sorted(body.reviewed_files) == sorted(files),
                        "Отметьте просмотр каждого изменённого файла.")
                event(db, t, "files_reviewed", "Подтверждён просмотр файлов: " + ", ".join(files),
                      attempt_id=aid, files=files)
            if body.marks:
                criteria = snapshot(t)["card"]["acceptance_checks"]
                require(all(0 <= i < len(criteria) for i in body.marks))
                checked = [criteria[i] for i in sorted(set(body.marks))]
                event(db, t, "manual_checks", f"Проверено человеком · попытка №{a.number}. " + " · ".join(checked),
                      attempt_id=aid, marks=checked)
            tasks.accept_attempt(tid, aid, None, "operator", db)
            reviews.pop(tid, None)
            return status(t)

    @app.post("/api/tasks/{tid}/{aid}/reject")
    def reject(tid: int, aid: int, body: AttemptRejectRequest):
        with write, SessionLocal() as db:
            t, _ = current(db, tid, aid)
            require(3 <= len(body.comment.strip()) <= 1500, "Опишите, что надо исправить.")
            tasks.reject_attempt(tid, aid, body, "operator", db)
            reviews.pop(tid, None)
            return status(t)

    @app.get("/api/tasks/{tid}/scope-extension/candidates")
    def get_scope_extension_candidates(tid: int):
        with SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            return extension_candidates(t, live(t.project.slug))

    @app.post("/api/tasks/{tid}/scope-extension/request")
    def create_scope_extension_request(tid: int, body: ScopeExtensionRequestInput):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            request_scope_extension(db, t, live(t.project.slug), body)
            return status(t)

    @app.post("/api/tasks/{tid}/scope-extension/cancel")
    def cancel_scope_extension_request(tid: int, body: ScopeExtensionDecisionInput):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            cancel_scope_extension(db, t, body)
            return status(t)

    @app.post("/api/tasks/{tid}/scope-extension/approve")
    def approve_scope_extension_request(tid: int, body: ScopeExtensionDecisionInput):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            target_task, _ = approve_scope_extension(db, t, live(t.project.slug), body, reviews)
            return status(target_task)

    @app.post("/api/tasks/{tid}/rollback/undo/preview")
    @app.post("/api/tasks/{tid}/rollback/preview")
    @app.post("/api/tasks/{tid}/undo")
    def undo(tid: int, request: Request):
        with write, SessionLocal() as db:
            action = tasks.preview_undo_rollback if "/rollback/undo/" in request.url.path else tasks.preview_task_rollback
            result = action(tid, "operator", db).model_dump()
            align(result["file_diffs"])
            return result

    @app.post("/api/tasks/{tid}/rollback/undo/confirm")
    @app.post("/api/tasks/{tid}/rollback/confirm")
    @app.post("/api/tasks/{tid}/restore")
    def restore(tid: int, body: RollbackConfirmRequest, request: Request):
        with write, SessionLocal() as db:
            require(body.stage_id, "Повторно откройте предпросмотр отката.")
            action = tasks.confirm_undo_rollback if "/rollback/undo/" in request.url.path else tasks.confirm_task_rollback
            action(tid, body, "operator", db)
            return status(tasks._get_task_or_404(db, tid))

    @app.get("/view/{key}/preview/{kind}/{owner}/{name:path}")
    def view(key: str, kind: Literal["live","staging"], owner: str, name: str, pick: bool = False, measure: bool = False, compare: bool = False):
        if key != preview:
            raise HTTPException(404)
        if kind == "live":
            with SessionLocal() as db:
                response = serve_live_project_preview(owner, name, db)
                if pick and name.lower().endswith((".html", ".htm")):
                    bridge = (BACKEND_DIR / "app" / "preview_scripts" / "picker.js").read_bytes()
                    html = response.body + b"<script>" + bridge + b"</script>"
                    return Response(html, media_type="text/html", headers=PREVIEW_HEADERS)
        else:
            response = serve_staging_preview(owner, name)
        if compare and name.lower().endswith((".html", ".htm")):
            bridge = (BACKEND_DIR / "app" / "preview_scripts" / "compare.js").read_bytes()
            return Response(response.body + b"<script>" + bridge + b"</script>",
                            media_type="text/html", headers=PREVIEW_HEADERS)
        if measure and name.lower().endswith((".html", ".htm")):
            bridge = (BACKEND_DIR / "app" / "preview_scripts" / "measure.js").read_bytes()
            return Response(response.body + b"<script>" + bridge + b"</script>",
                            media_type="text/html", headers=PREVIEW_HEADERS)
        return response

    dist = REPO_DIR / "dist"
    @app.get("/")
    def front():
        return FileResponse(dist / "index.html")
    app.mount("/assets", StaticFiles(directory=dist / "assets", check_dir=False))
    return app
