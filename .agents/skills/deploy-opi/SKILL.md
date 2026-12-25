---
name: deploy-opi
description: Safe deployment and health verification of the Open City cabinet on Orange Pi 3 LTS (Armbian).
---

# Deploy to Orange Pi 3 LTS

1. **Pre-deploy checks:**
   - Ensure `npm run lint`, `npm run build`, and `backend/tests` are green.
   - Ensure the target commit is pushed to `origin/main` (or pass `--push`).
   - Check the local git-ignored `.deploy.env` (`OPI_HOST=root@<IP>`, `OPI_DIR=/opt/hihishniki`).
2. **One-command deploy:**
   - Standard deploy: `python deploy_opi.py` (or double-click `DEPLOY_OPI.bat`).
   - Push first, then deploy: `python deploy_opi.py --push`.
   - Sync `.env` to the board (preserving remote `OPEN_CITY_ACCESS_TOKEN`): `python deploy_opi.py --sync-env`.
   - Never restart `open-city-tunnel` unless `--restart-tunnel` is explicitly needed, so the active `https://*.trycloudflare.com` URL stays unchanged.
3. **Post-deploy verification:**
   - The script must report `Healthcheck: 8786=200, 8787=200` and print `opencity-url`.
   - Three cabinet services run on the board: `open-city-gemini` (`8786`, uses local `xray` proxy `127.0.0.1:10809`), `open-city-test` (`8787`, offline fallback), and `open-city-tunnel`.
   - For microphone/voice input from a laptop without VPN, use SSH port forwarding: `ssh -L 8786:127.0.0.1:8786 root@<IP>` -> `http://127.0.0.1:8786/#<token>`.
4. **Security:** never post `#<OPEN_CITY_ACCESS_TOKEN>`, `backend/.env`, or SSH passwords in chats, reports, or Git.
