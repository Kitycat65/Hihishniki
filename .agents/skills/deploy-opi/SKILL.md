---
name: deploy-opi
description: Безопасный деплой и проверка кабинета «Открытый город» на Orange Pi 3 LTS (Armbian).
---

# Деплой на Orange Pi 3 LTS

1. **Перед выкладкой:**
   - Убедитесь, что `npm run lint`, `npm run build` и `backend/tests` зелёные.
   - Убедитесь, что целевой коммит уже запушен в `origin/main` (или используйте `--push`).
   - Проверьте локальный git-ignored файл `.deploy.env` (`OPI_HOST=root@<IP>`, `OPI_DIR=/opt/hihishniki`).
2. **Выкладка одной командой:**
   - Обычный деплой: `python deploy_opi.py` (или двойной клик `DEPLOY_OPI.bat`).
   - С предварительным пушем: `python deploy_opi.py --push`.
   - Обновить `.env` на плате (не потеряв `OPEN_CITY_ACCESS_TOKEN`): `python deploy_opi.py --sync-env`.
   - Не перезапускайте `open-city-tunnel` без `--restart-tunnel`, чтобы не менять активный `https://*.trycloudflare.com` URL.
3. **Проверка после деплоя:**
   - Скрипт должен вернуть `Healthcheck: 8786=200, 8787=200` и вывести `opencity-url`.
   - На плате работают 3 сервиса: `open-city-gemini` (`8786`, ходит в Gemini через локальный `xray` `127.0.0.1:10809`), `open-city-test` (`8787`, оффлайн-резерв) и `open-city-tunnel`.
   - Для голосового ввода без VPN с ноутбука используйте SSH-проброс: `ssh -L 8786:127.0.0.1:8786 root@<IP>` → `http://127.0.0.1:8786/#<токен>`.
4. **Безопасность:** никогда не публикуйте `#<OPEN_CITY_ACCESS_TOKEN>`, `backend/.env` или SSH-пароли в чатах, отчётах и Git.
