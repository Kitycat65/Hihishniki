"""Loopback-only MVP. Reuses the team's Task, Attempt, audit, Git and preview code."""
from sqlalchemy import func
from app.models import Project, AuditLog
from app.routers.projects import upload_project

import json
import secrets
from contextlib import asynccontextmanager
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from agent.cards import Blocked, draft, forbidden
from app.config import REPO_DIR
from app.database import Base, SessionLocal, engine
from app.main import serve_live_project_preview, serve_staging_preview
from app.models import Task, Attempt, utc_now
from app.routers import tasks
from app.schemas import AttemptRejectRequest, RollbackConfirmRequest, TaskCreate, TaskDeclineRequest
from app.seed import seed_initial_data, load_case_messages
from app.services.checked import check_card, checked_generator, live
from app.services.fsm import log_audit
from app.services.journal import align, history, utc
from app.services.git_sandbox import SandboxError, snapshot_hash, site_contents, safe_path
from app.services.agent_bridge import sandbox, run_clarifier_agent
from app.services.git_sandbox import tracked_files
from pathlib import Path

class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=4000)
    project_id: int = Field(gt=0)
    request_mode: Literal["free", "strict"] = "strict"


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
    operation: Literal["label", "color", "typo", "year", "filter"] = "label"


class Decision(BaseModel):
    token: str


def event(db, task, name, summary, **details):
    log_audit(db, event_type=name, task_id=task.id, project_id=task.project_id,
              summary=summary, details=details)


def snapshot(task):
    return next((e.details for e in reversed(task.audit_logs) if e.event_type == "scope"), None)


def status(task):
    info = next((e.details for e in reversed(task.audit_logs)
                 if e.event_type in ("scope", "draft_saved")), None)
    card = info["card"] if info else draft(task.source_message, task.source_message_id)
    out = tasks.serialize_task(task).model_dump()
    out.update(before=card["before"], after=card["after"], operation=card.get("operation", "label"),
               answers=card["answers"], lesson_id=card.get("lesson_id"), forbidden=forbidden(task.source_message),
               created_at=utc(task.created_at), updated_at=utc(task.updated_at))
    out.update(history(task, out["attempts"]))
    return out


def prepare(t, body):
    require(t.status == "draft")
    require(set(body.answers) <= set(t.questions), "Проверьте список вопросов.")
    card = draft(t.source_message, t.source_message_id)
    card["questions"] = list(t.questions)
    card["files"] = list(t.files) or card["files"]
    require(body.operation == card.get("operation") if card.get("operation")
            else body.operation in ("label", "color"),
            "Вид правки не соответствует запросу.")
    card.update(body.model_dump(), unresolved_critical_questions=[
        q for q in t.questions if not body.answers.get(q, "").strip()
    ], files=card["files"] or ["index.html"])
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
        if not is_preview:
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
        upload_project,
        methods=["POST"],
        status_code=201,
    )

    @app.get("/api/home")
    def home(project_id: int | None = None):
        with SessionLocal() as db:

            # Только проекты, загруженные через ZIP
            uploaded_ids = db.query(AuditLog.project_id).filter(
                AuditLog.event_type == "project_uploaded"
            )

            projects = (
                db.query(Project, func.max(Task.updated_at))
                .outerjoin(Task, Task.project_id == Project.id)
                .filter(Project.id.in_(uploaded_ids))
                .group_by(Project.id)
                .all()
            )

            sites = [
                {
                    "id": project.id,
                    "name": project.name,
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
                project_id = sites[0]["id"] if sites else None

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
                    for m in load_case_messages()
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
            uploaded = db.query(AuditLog.id).filter(
                AuditLog.project_id == body.project_id,
                AuditLog.event_type == "project_uploaded"
            ).first()

            if not uploaded:
                raise HTTPException(
                    status_code=400,
                    detail="Выберите сайт, загруженный через ZIP."
                )

            c = draft(body.text, mid)

            # Свободный режим для нестандартных заявок
            if (
                body.request_mode == "free"
                and not mid
                and not c["title"]
                and not forbidden(body.text)
                and editor.mode == "test"
            ):
                project = db.get(Project, body.project_id)

                if not project:
                    raise HTTPException(
                        status_code=404,
                        detail="Сайт не найден"
                    )

                available_files = tracked_files(
                    Path(project.repo_path)
                )

                result = run_clarifier_agent(
                    source_message=body.text,
                    current_card={},
                    requested_mode="mock",
                    available_files=available_files
                )

                c.update(result.card)

            out = tasks.create_task(
                TaskCreate(**c, project_id=body.project_id),
                "operator",
                db
            )
            return status(db.get(Task, out.id))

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
            card = prepare(t, body)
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

    @app.post("/api/tasks/{tid}/undo")
    def undo(tid: int):
        with write, SessionLocal() as db:
            result = tasks.preview_task_rollback(tid, "operator", db).model_dump()
            align(result["file_diffs"])
            return result

    @app.post("/api/tasks/{tid}/restore")
    def restore(tid: int, body: RollbackConfirmRequest):
        with write, SessionLocal() as db:
            t = tasks._get_task_or_404(db, tid)
            require(body.stage_id and body.stage_id == t.rollback_staging_name,
                    "Повторно откройте предпросмотр отката.")
            tasks.confirm_task_rollback(tid, body, "operator", db)
            return status(t)

    @app.get("/view/{key}/preview/{kind}/{owner}/{name}")
    def view(key: str, kind: Literal["live","staging"], owner: str, name: str):
        if key != preview:
            raise HTTPException(404)
        if kind == "live":
            with SessionLocal() as db:
                return serve_live_project_preview(owner, name, db)
        return serve_staging_preview(owner, name)

    dist = REPO_DIR / "dist"
    @app.get("/")
    def front():
        return FileResponse(dist / "index.html")
    app.mount("/assets", StaticFiles(directory=dist / "assets", check_dir=False))
    return app
