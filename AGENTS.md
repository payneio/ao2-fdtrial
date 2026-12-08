# ao2-fdtrial

Team sign-in sheet: people sign in (Microsoft corporate tenant, via the
platform's `auth: login`), click **Sign in** with an optional note, and see the
50 most recent sign-ins. FastAPI app in `app/main.py`; data in managed Postgres
(table `signins`, created lazily on first request).

## Amplifier Online

- Project: `ao2-fdtrial` (manifest `amplifier-online.yaml`; design notes in
  `.amplifier-online/advice.md` and `.agents/skills/ao2-fdtrial-online/`).
- Service `web`: https://ao2-fdtrial-web.livelysea-7d934004.westus2.azurecontainerapps.io
  (`/health` is the only path that works without sign-in and returns the deployed commit).
- Resource: `postgres` (keyless; `DB_HOST`/`DB_NAME`/`DB_USER` + Entra token).
- Access: anyone in the organization who signs in (no per-team allow list).
- Owner: papayne@microsoft.com (add more: `amplifier-online owners add <upn>`).

## Deploy and operate

- Ship code: commit, `git push`, then `amplifier-online deploy --ref main`.
- Manifest changed: `amplifier-online manifest validate`, then `amplifier-online up`.
- Inspect: `amplifier-online status`, `amplifier-online logs`, `amplifier-online deploy status`.
- Dependencies are pinned in `requirements.txt` (compiled from `requirements.in`
  with `uv pip compile --exclude-newer <a date ~1 week ago>`; the build feed lags pypi).
