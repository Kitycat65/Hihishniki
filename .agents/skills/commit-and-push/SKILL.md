---
name: commit-and-push
description: Fast, low-token Git commit and push workflow (Conventional Commits, secret check, rebase, single PowerShell command). Use when asked to commit or push to main.
---

# Commit & Push (low-token)

Execute in a **single** `run_command` call without redundant re-checks.

1. **Security:** check `git status -s`; never stage `.env`, `.deploy.env`, `*.db`, `*.sqlite`, `dist/`, `node_modules/`, `.venv/`, `.vs/`, or `.worktrees/`.
2. **Staging:** stage only the task's files (`git add <paths>`); avoid blind `git add -A` when unrelated untracked files exist.
3. **Do not re-run tests** if `lint`/`build`/tests already passed on the exact current diff with no subsequent edits.
4. **Single command from repo root (Windows PowerShell 5.1 — no `&&`, check `$LASTEXITCODE`; always include a commit body via a second `-m`):**
   ```powershell
   git add <files>; git commit -m "<type>(<scope>): <short title> (T-XX)" -m "- <what changed and why>`n- <key details/files>`n- Verified: <lint/build/tests>"; $c=$LASTEXITCODE; if ($c -eq 0) { git pull --rebase origin main; $r=$LASTEXITCODE; if ($r -eq 0) { git push origin main; $p=$LASTEXITCODE } else { $p=-1 } } else { $r=-1; $p=-1 }; Write-Host "EXIT: c=$c r=$r p=$p"; git log -1 --oneline
   ```
5. **Commit message format:**
   - **Subject:** Conventional Commits (`feat`, `fix`, `refactor`, `docs`, `chore`), max ~72 chars; append `(T-XX)` if tied to a Discord task.
   - **Body (mandatory, second `-m`):** 2–4 concise bullets (`- ...`) covering the change, user impact, and verification results (`lint`, `build`, tests). No fluff, no secrets.
6. **Reply to user:** at most 2 lines — short SHA, commit subject, and links to changed files. Do not re-summarize the diff.
