from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
WORKSPACE_DIR = REPO_DIR.parent

load_dotenv(BACKEND_DIR / ".env")

STORAGE_DIR = Path(os.getenv("STORAGE_DIR", str(BACKEND_DIR / "storage"))).resolve()
PROJECTS_DIR = STORAGE_DIR / "projects"
ORIGINALS_DIR = STORAGE_DIR / "originals"
STAGING_DIR = STORAGE_DIR / "staging"
CASE_DATA_DIR = STORAGE_DIR / "case_data"
DB_PATH = STORAGE_DIR / "app.db"

# Path to original hackathon archive for initial seeding
CASE_ZIP_PATH = Path(
    os.getenv("CASE_ZIP_PATH", str(WORKSPACE_DIR / "Кейс_агент.zip"))
).resolve()

# LLM / Agent configuration (for Backend Developer 2 / Qwen integration)
AGENT_MODE = os.getenv("AGENT_MODE", "auto")  # "auto" | "llm" | "mock"
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "").strip()
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "qwen").strip()
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "90"))

for directory in (STORAGE_DIR, PROJECTS_DIR, ORIGINALS_DIR, STAGING_DIR, CASE_DATA_DIR):
    directory.mkdir(parents=True, exist_ok=True)
