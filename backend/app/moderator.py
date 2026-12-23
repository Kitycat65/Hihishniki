"""Loopback-only MVP. Reuses the team's Task, Attempt, audit, Git and preview code."""
import json
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Literal

from sqlalchemy import func
from fastapi import UploadFile, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from agent.cards import Blocked, draft, forbidden, normalize_page
from app.config import REPO_DIR, BACKEND_DIR
from app.services.visual import task_options, editor_options, preset, verify_anchor, resolve, visual_html, targets, PAGES
from app.database import Base, SessionLocal, engine
from app.main import PREVIEW_HEADERS, serve_live_project_preview, serve_staging_preview
from app.models import Task, Attempt, Project, utc_now
from app.routers import projects as project_api
from app.routers import tasks
from app.schemas import AttemptRejectRequest, RollbackConfirmRequest, TaskCreate, TaskDeclineRequest
from app.seed import seed_initial_data, load_case_messages
from app.services.checked import check_card, checked_generator, live
from app.services.fsm import log_audit
from app.services.journal import align, history, utc
from app.services.git_sandbox import SandboxError, snapshot_hash, site_contents, safe_path, tracked_files
from app.services.agent_bridge import sandbox, run_clarifier_agent


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=4000)
    project_id: int | None = Field(default=None, gt=0)
    request_mode: Literal["free", "strict"] = "strict"


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: str = Field(max_length=200)
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")


class Visual(Selection):
    effect: Literal["text", "background", "frame", "content", "move", "image"]


class Anchor(Selection):
    label: str = Field(max_length=240)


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
    operation: Literal["label", "color", "typo", "year", "filter", "visual"] = "label"
    visual: Visual | None = None
    anchor: Anchor | None = None
    scope_change: bool = False


class Clarification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["auto", "mock"] = "auto"
    message: str = Field(default="", max_length=4000)
    answers: dict[str, str] = Field(default_factory=dict)


class Decision(BaseModel):
    token: str


def event(db, task, name, summary, **details):
    log_audit(db, event_type=name, task_id=task.id, project_id=task.project_id,
              summary=summary, details=details)


def snapshot(task):
    return next((e.details for e in reversed(task.audit_logs) if e.event_type == "scope"), None)


def initial_card(project, message, source_id=""):
    training = project.slug == "open-city"
    card = draft(message, source_id if training else "")
    if not training:
        # Imported pages never inherit catalogue-specific operations or file names.
        card.update(files=[], page="", title="", change="", expected_result="",
                    acceptance_checks=[], before="", after="")
        for field in ("lesson", "lesson_id", "operation"):
            card.pop(field, None)
    return card


def status(task):
    info = next((e.details for e in reversed(task.audit_logs)
                 if e.event_type in ("scope", "draft_saved")), None)
    card = info["card"] if info else initial_card(task.project, task.source_message, task.source_message_id)
    out = tasks.serialize_task(task).model_dump()
    request = next((e.details for e in task.audit_logs if e.event_type=="request_mode"), {})
    reply = next((e.details.get("reply") for e in reversed(task.audit_logs) if e.event_type=="task_clarified"), request.get("reply",""))
    out.update(request_mode=request.get("mode","strict"), helper_reply=reply,
               training=task.project.slug=="open-city")
    out.update(scope_change=card.get("scope_change", False), anchor=card.get("anchor"), visual=card.get("visual"), before=card["before"], after=card["after"], operation=card.get("operation", "label"),
               answers=card["answers"], lesson_id=card.get("lesson_id"), forbidden=forbidden(task.source_message),
               created_at=utc(task.created_at), updated_at=utc(task.updated_at))
    out.update(history(task, out["attempts"]))
    return out


def prepare(t, body, *, confirming=False):
    require(t.status == "draft")
    require(set(body.answers) <= set(t.questions), "Проверьте список вопросов.")
    original = initial_card(t.project, t.source_message, t.source_message_id)
    if t.project.slug != "open-city":
        require(not body.anchor and (body.visual or not confirming), "Для загруженного сайта выберите правку в редакторе.")
    original["questions"] = list(t.questions)
    card = original.copy()
    require(not forbidden(t.source_message), "Запрос запрещён.")
    if body.scope_change:
        require(bool(body.anchor) != bool(body.visual), "Выберите одну правку.")
        card.pop("lesson", None)
        if body.anchor:
            reference = preset(live(t.project.slug), body.operation, year=body.after, lesson=original.get("lesson"))
            card.update(reference)
            original = dict(reference, questions=[])
    else:
        require(t.project.slug != "open-city" or not body.visual or original["questions"], "Подтвердите смену правки.")
        require(body.operation == card.get("operation") if card.get("operation")
                else body.operation in ("label", "color", "visual"),
                "Вид правки не соответствует запросу.")
    require((body.operation == "visual") == bool(body.visual), "Проверьте выбранный элемент.")
    card.update(body.model_dump(exclude_none=True), unresolved_critical_questions=[
        q for q in t.questions if not body.answers.get(q, "").strip()
    ], files=(card["files"] or ["index.html"]) if t.project.slug == "open-city" else [])
    # Resolve human-entered names against the site, preserving requested new copy.
    page_title = " ".join(body.page.split())
    if t.project.slug == "open-city" and normalize_page(page_title) == "каталог":
        page_title = "Каталог"
    if t.project.slug == "open-city":
        known = [*PAGES.values(), "Все страницы", original.get("page", "")]
        card["page"] = next((title for title in known if title and title.casefold() == page_title.casefold()), page_title)
    elif body.visual:
        # Spaces and case can distinguish real archive paths.
        card["page"] = body.page
    if t.project.slug == "open-city" and body.operation in ("label", "color") and body.before and not body.anchor:
        labels = [item["caption"] for item in targets(live(t.project.slug), "index.html")
                  if item.get("count") and item["kind"] == "Кнопка"]
        if len(labels) == 1 and labels[0].casefold() == body.before.strip().casefold():
            card["before"] = labels[0]
    if body.anchor:
        marked_page = verify_anchor(card, live(t.project.slug), original)
        if marked_page:
            card["files"] = [marked_page]
    if body.visual:
        site = live(t.project.slug)
        name, _ = resolve(card, site)
        card["files"] = [name]
        if body.visual.effect in ("move","image"):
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


def create_app(editor, access, port=8765):
    @asynccontextmanager
    async def lifespan(_):
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            seed_initial_data(db)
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
    preview = secrets.token_urlsafe(24)
    reviews = {}
    write = Lock()

    @app.middleware("http")
    async def guard(req: Request, call_next):
        origin = req.headers.get("origin")
        is_preview = req.url.path.startswith("/view/")
        if req.headers.get("host") != host or (origin and origin != "http://" + host
                                                and not (is_preview and origin == "null")):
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

    app.add_api_route(
        "/api/projects/upload",
        project_api.upload_project,
        methods=["POST"],
        status_code=201,
    )

    # Only route selected project operations through the authenticated cabinet.
    for path, handler in (("stats", project_api.get_project_stats),
                          ("journal", project_api.get_change_journal),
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

            tasks_list = []

            if project_id is not None:
                tasks_list = (
                    db.query(Task)
                    .filter(Task.project_id == project_id)
                    .order_by(Task.updated_at.desc())
                    .all()
                )

            return {
                "mode": editor.mode,
                "preview": f"/view/{preview}",
                "sites": sites,
                "active_project_id": project_id,

                "messages": [
                    {"id": m["id"], "text": m["message"]}
                    for m in load_case_messages() if any(s["id"] == project_id and s["slug"] == "open-city" for s in sites)
                ],

                "tasks": [
                    {
                        "id": t.id,
                        "title": t.title or t.source_message,
                        "status": t.status,
                        "project_id": t.project_id
                    }
                    for t in tasks_list
                ]
            }

    @app.get("/api/tasks/{tid}/elements")
    def elements(tid: int, unified: bool = False):
        with SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            require(t.status == "draft" and not forbidden(t.source_message))
            training = t.project.slug == "open-city"
            site = live(t.project.slug)
            original = draft(t.source_message)
            original["questions"] = t.questions
            if unified or not training:
                return editor_options(site, original, training)
            return task_options(site, original)

    @app.get("/api/tasks/{tid}")
    def get(tid: int):
        with SessionLocal() as db:
            return status(tasks._get_task_or_404(db, tid))

    @app.post("/api/tasks")
    def create(body: Input):
        with write, SessionLocal() as db:
            mid = next((
                m["id"] for m in load_case_messages()
                if m["message"].strip().casefold() == body.text.strip().casefold()
            ), "")
            project = tasks._get_project_or_default(db, body.project_id)
            c = initial_card(project, body.text, mid)
            reply = ""
            if body.request_mode == "free" and not forbidden(body.text) and not c["title"]:
                result = run_clarifier_agent(source_message=body.text, current_card=c,
                    requested_mode="mock", available_files=tracked_files(Path(project.repo_path)))
                # Keep specific questions. Never assume that the first HTML file is the intended page.
                generic = ["Где и что изменить?", "Как проверить результат?"]
                if not c["questions"] or c["questions"] == generic:
                    c["questions"] = result.card.get("questions") or generic
                    c["unresolved_critical_questions"] = c["questions"]
                c["title"] = result.card.get("title", "")
                reply = "Ответьте на вопросы или выберите элемент на сайте, чтобы уточнить задачу."

            out = tasks.create_task(
                TaskCreate(**c, project_id=body.project_id),
                "operator",
                db
            )
            task = db.get(Task, out.id)
            event(db, task, "request_mode", "Свободный режим" if body.request_mode=="free" else "Строгий режим",
                  mode=body.request_mode, reply=reply)
            db.commit()
            return status(task)

    @app.post("/api/tasks/{tid}/clarify")
    def clarify(tid: int, body: Clarification):
        # Before confirmation, use the team's local clarifier without disclosing any files.
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            current = status(t)
            require(t.status=="draft" and not forbidden(t.source_message)
                    and not current["visual"] and not current["anchor"],
                    "Уточняйте задачу до выбора правки.")
            require(set(body.answers) <= set(t.questions))
            answers = {**current["answers"], **body.answers}
            pending = [q for q in t.questions if not answers.get(q, "").strip()]
            if pending and body.message.strip():
                answers[pending.pop(0)] = body.message.strip()
            reply = " ".join(answers.get(q,"").strip() for q in t.questions).strip() or body.message.strip()
            result = run_clarifier_agent(source_message=t.source_message,
                current_card={k:current[k] for k in ("title","page","files","change","expected_result","acceptance_checks","questions")},
                user_reply=reply,requested_mode="mock",available_files=tracked_files(Path(t.project.repo_path)))
            card = initial_card(t.project, t.source_message, t.source_message_id)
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
                t.change = answer_for("Где и что") or " · ".join(filter(None,[element, goal])) or result.card.get("change","")
                if goal:
                    t.expected_result = goal
                    t.acceptance_checks = [goal]
            card.update({k:getattr(t,k) for k in ("title","page","files","change","expected_result","acceptance_checks")})
            t.unresolved_critical_questions=pending
            card.update(answers=answers,questions=t.questions,unresolved_critical_questions=pending,
                        before=current["before"],after=current["after"],operation=current["operation"])
            message = pending[0] if pending else "Ответы учтены. Проверьте карточку и выберите точную правку."
            event(db,t,"task_clarified","Уточнения сохранены.",mode=result.mode,reply=message)
            event(db,t,"draft_saved","Сохранена карточка с ответами.",card=card)
            db.commit()
            return dict(task=status(t), assistant_reply=message, questions=pending,
                        needs_clarification=bool(pending), mode=result.mode)

    @app.post("/api/tasks/{tid}/save")
    def save(tid: int, body: Fields):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            card = prepare(t, body)
            event(db, t, "draft_saved", "Сохранён черновик.", card=card)
            db.commit()
            return status(t)

    @app.post("/api/tasks/{tid}/decline")
    def decline(tid: int, body: TaskDeclineRequest):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            require(t.status == "draft" and len(body.reason.strip()) >= 3)
            tasks.decline_task(tid, body, "operator", db)
            return status(t)

    @app.post("/api/tasks/{tid}/confirm")
    def confirm(tid: int, body: Fields):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            require(set(body.answers) == set(t.questions), "Ответьте на все вопросы.")
            card = prepare(t, body, confirming=True)
            site = live(t.project.slug)
            check_card(card, site)
            card.update(human_confirmed=True, status="confirmed")
            event(db, t, "scope", "Зафиксированы ответы, объём правки и версия сайта.",
                  card=card, base=snapshot_hash(site), mode=editor.mode)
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
            info = snapshot(t)
            require(info and t.human_confirmed and t.status in ("confirmed", "rejected"),
                    "Сначала подтвердите заполненную карточку.")
            require(info["mode"] == editor.mode, "Модель изменилась. Создайте новую карточку.")
            try:
                tasks.execute_attempt(tid, None, "operator", db, checked_generator(editor, **info))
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
            event(db, t, "review", f"Открыт просмотр попытки №{a.number}.")
            db.commit()
            return dict(token=token, task=status(t))

    @app.post("/api/tasks/{tid}/{aid}/accept")
    def accept(tid: int, aid: int, body: Decision):
        with write, SessionLocal() as db:
            t, a = current(db, tid, aid)
            require(reviews.get(tid) == (aid, verify(t, a), body.token),
                    "Откройте актуальную попытку для просмотра.")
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
    def view(key: str, kind: Literal["live","staging"], owner: str, name: str, pick: bool = False):
        if key != preview:
            raise HTTPException(404)
        if kind == "live":
            with SessionLocal() as db:
                response = serve_live_project_preview(owner, name, db)
                if pick and name.lower().endswith((".html", ".htm")):
                    bridge = (BACKEND_DIR / "app" / "picker.js").read_bytes()
                    html = response.body + b"<script>" + bridge + b"</script>"
                    return Response(html, media_type="text/html", headers=PREVIEW_HEADERS)
                return response
        return serve_staging_preview(owner, name)

    dist = REPO_DIR / "dist"
    @app.get("/")
    def front():
        return FileResponse(dist / "index.html")
    app.mount("/assets", StaticFiles(directory=dist / "assets", check_dir=False))
    return app
