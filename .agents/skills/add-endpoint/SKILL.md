---
name: add-endpoint
description: Step-by-step procedure for safely adding a new API endpoint to the Open City cabinet.
---

# Add API Endpoint

1. **Choose the right file:**
   - Project-level endpoints (`/api/projects/{project_key}/*`) belong in `backend/app/routers/projects.py` and must be registered in `backend/app/moderator.py::create_app` (only selected routes are exposed in the authenticated cabinet).
   - Task-lifecycle endpoints (`/api/tasks/{tid}/*`) belong in `backend/app/moderator.py::create_app`.
2. **Validation & security:**
   - Define an input Pydantic model with `model_config = ConfigDict(extra="forbid")` and explicit `max_length` / `Literal` constraints.
   - Wrap any DB or GitSandbox mutation in `with write, SessionLocal() as db:`.
   - Verify the `guard` middleware automatically protects the route (`x-mvp` + `Host`/`Origin`).
   - Never send raw site files to an LLM before card confirmation (`handover_rule`).
3. **Frontend & docs:**
   - Add a typed API call in `src/shared/api.ts` (relative `/api/...` path only — never hardcode `127.0.0.1`).
   - Document the new endpoint in `docs/agents/api-contracts.md`.
4. **Tests:**
   - Add an integration test in `backend/tests/test_mvp.py` (or a dedicated `test_*.py` using `detach_app` + `engine.dispose` isolation).
   - Run `cd backend && python -m unittest discover -s tests -p "test_*.py"` and `npm run lint && npm run build`.
