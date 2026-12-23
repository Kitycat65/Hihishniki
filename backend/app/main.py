from __future__ import annotations

from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from app.config import AGENT_MODE, LLM_BASE_URL, LLM_MODEL
from app.database import Base, SessionLocal, engine, get_db
from app.models import Project
from app.routers import case, projects, tasks
from app.seed import seed_initial_data
from app.services.agent_bridge import sandbox
from app.services.git_sandbox import SandboxError, tracked_files
from app.services.site_files import SITE_TYPES, extension, site_entry

PREVIEW_CSP = (
    "sandbox allow-scripts; default-src 'none'; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data: https: http:; font-src 'self' data:; connect-src 'none'; "
    "form-action 'none'; base-uri 'none'"
)

PREVIEW_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": PREVIEW_CSP,
    "Referrer-Policy": "no-referrer",
}


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_initial_data(db)
    yield


app = FastAPI(
    title="Hihishniki — Human-in-the-Loop Website Change Agent API",
    description=(
        "Единый бэкенд сервиса контролируемого внесения изменений на сайт с помощью ИИ-агента "
        "(FastAPI + SQLite + GitSandbox с атомарными коммитами, CSP и двухшаговым выборочным откатом)."
    ),
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects.router)
app.include_router(tasks.router)
app.include_router(case.router)


@app.get("/api/health", tags=["System"])
def healthcheck() -> dict[str, str | bool]:
    return {
        "status": "ok",
        "sandbox_engine": "GitSandbox (unified)",
        "agent_mode": AGENT_MODE,
        "llm_configured": bool(LLM_BASE_URL),
        "llm_model": LLM_MODEL,
    }


@app.get("/preview/live/{project_slug}", include_in_schema=False)
@app.get("/preview/live/{project_slug}/{file_path:path}", tags=["Live & Staging Previews"])
def serve_live_project_preview(
    project_slug: str,
    file_path: str = "",
    db: Session = Depends(get_db),
) -> Response:
    proj = db.query(Project).filter(Project.slug == project_slug).first()
    if not proj:
        raise HTTPException(status_code=404, detail=f"Проект {project_slug!r} не найден")

    if not file_path:
        entry = site_entry(tracked_files(sandbox._project(proj.slug)))
        return RedirectResponse(f"/preview/live/{proj.slug}/{quote(entry or 'index.html')}")
    name = file_path
    try:
        raw = sandbox.read_site_file("live", proj.slug, name)
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc

    return _preview_response(name, raw)


@app.get("/preview/staging/{stage_id}", include_in_schema=False)
@app.get("/preview/staging/{stage_id}/{file_path:path}", tags=["Live & Staging Previews"])
def serve_staging_preview(
    stage_id: str,
    file_path: str = "index.html",
) -> Response:
    name = file_path or "index.html"
    try:
        raw = sandbox.read_site_file("preview", stage_id, name)
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc

    return _preview_response(name, raw)


def _preview_response(name: str, raw: bytes) -> Response:
    suffix = extension(name)
    media_type = SITE_TYPES[suffix]
    if suffix in {".js", ".mjs", ".json"}:
        media_type += "; charset=utf-8"
    headers = PREVIEW_HEADERS
    if suffix == ".svg":
        headers = {**PREVIEW_HEADERS, "Content-Security-Policy": "sandbox; default-src 'none'"}
    return Response(content=raw, media_type=media_type, headers=headers)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def root_landing_page() -> str:
    llm_badge = (
        f"<span style='color:#15803d;font-weight:600;'>Qwen подключён ({LLM_BASE_URL})</span>"
        if LLM_BASE_URL
        else "<span style='color:#b45309;font-weight:600;'>Mock/Auto (пропишите LLM_BASE_URL в backend/.env когда выдадут ключ Qwen)</span>"
    )
    return f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <title>Hihishniki Unified Backend — Notamedia Case</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 860px; margin: 40px auto; padding: 0 20px; color: #1e293b; line-height: 1.55; }}
    .card {{ border: 1px solid #e2e8f0; border-radius: 12px; padding: 20px 24px; margin-bottom: 18px; background: #f8fafc; }}
    a {{ color: #2563eb; text-decoration: none; font-weight: 500; }}
    a:hover {{ text-decoration: underline; }}
    ul {{ margin: 8px 0 0; padding-left: 20px; }}
    li {{ margin-bottom: 6px; }}
  </style>
</head>
<body>
  <h1>Hihishniki — Unified Backend API (FastAPI + GitSandbox)</h1>
  <div class="card">
    <div><strong>Статус сервера:</strong> <span style="color:#15803d;font-weight:600;">Online</span></div>
    <div><strong>Движок песочницы:</strong> GitSandbox (атомарные git-bundle коммиты, snapshot_hash, CSP, выборочный откат)</div>
    <div><strong>Режим ИИ-агента:</strong> {llm_badge}</div>
  </div>
  <div class="card">
    <h3 style="margin-top:0;">Быстрые ссылки для команды</h3>
    <ul>
      <li><a href="/docs" target="_blank">/docs</a> — Интерактивный Swagger UI (все эндпоинты и JSON-схемы)</li>
      <li><a href="/preview/live/open-city/index.html" target="_blank">/preview/live/open-city/index.html</a> — Живое превью рабочей копии сайта «Открытый город»</li>
      <li><a href="/api/projects" target="_blank">/api/projects</a> — Список проектов и их Git HEAD</li>
      <li><a href="/api/tasks" target="_blank">/api/tasks</a> — Список карточек задач</li>
      <li><a href="/api/case/messages" target="_blank">/api/case/messages</a> — 8 исходных сообщений заказчика (T1–T8)</li>
      <li><a href="/api/case/stats" target="_blank">/api/case/stats</a> — Статистика сервиса и журнала</li>
    </ul>
  </div>
</body>
</html>"""
