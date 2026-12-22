from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def resolve_git_executable() -> str:
    found = shutil.which("git")
    if found:
        return found
    for candidate in (
        r"C:\Program Files\Git\cmd\git.exe",
        r"C:\Program Files (x86)\Git\cmd\git.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Git\cmd\git.exe"),
    ):
        if Path(candidate).exists():
            return candidate
    raise RuntimeError("Git executable not found. Please install Git for Windows.")


def run_git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    git_bin = resolve_git_executable()
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    result = subprocess.run(
        [git_bin, *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and result.returncode != 0:
        raise RuntimeError(
            f"Git command failed ({' '.join(args)}): {result.stderr.strip() or result.stdout.strip()}"
        )
    return result


def ensure_git_repo(repo_dir: Path, initial_message: str = "Initial site snapshot") -> str:
    repo_dir.mkdir(parents=True, exist_ok=True)
    git_dir = repo_dir / ".git"
    if not git_dir.exists():
        run_git(repo_dir, "init", "-b", "main")
        run_git(repo_dir, "config", "user.name", "Notamedia Agent Service")
        run_git(repo_dir, "config", "user.email", "agent-service@local")
        run_git(repo_dir, "add", "-A")
        run_git(repo_dir, "commit", "--allow-empty", "-m", initial_message)
    return get_head_commit(repo_dir)


def get_head_commit(repo_dir: Path) -> str:
    res = run_git(repo_dir, "rev-parse", "HEAD")
    return res.stdout.strip()


def get_git_log(repo_dir: Path, limit: int = 30) -> list[dict[str, str]]:
    if not (repo_dir / ".git").exists():
        return []
    res = run_git(
        repo_dir,
        "log",
        f"-n{limit}",
        "--pretty=format:%H%x1f%h%x1f%an%x1f%aI%x1f%s",
        check=False,
    )
    if res.returncode != 0 or not res.stdout.strip():
        return []
    commits: list[dict[str, str]] = []
    for line in res.stdout.strip().splitlines():
        parts = line.split("\x1f")
        if len(parts) == 5:
            commits.append(
                {
                    "hash": parts[0],
                    "short_hash": parts[1],
                    "author": parts[2],
                    "date": parts[3],
                    "subject": parts[4],
                }
            )
    return commits


def list_site_files(site_dir: Path) -> list[str]:
    files: list[str] = []
    if not site_dir.exists():
        return files
    for path in sorted(site_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(site_dir).as_posix()
        if rel == ".git" or rel.startswith(".git/"):
            continue
        files.append(rel)
    return files
