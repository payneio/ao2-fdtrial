# Amplifier Online advice

**Asked:** a small sign-in page with a database for my team

**Verdict:** supported. Amplifier Online runs this as asked.

Build one small web app with built-in sign-in and a managed PostgreSQL database for your app’s data. By default, anyone in your organization can open the app after signing in; access is not limited to your team.

## Why this shape

The web service serves the page and handles database-backed actions at one address behind one sign-in. The managed PostgreSQL database stores app data across restarts without a database password to manage.

## Ask the builder first

- Should everyone in your organization who signs in be able to use the app, or should access be limited to your team?

## amplifier-online.yaml

```yaml
name: ao2-fdtrial
resources:
  - postgres
services:
  web:
    build: .
    ingress: public
    auth: login
    port: 8080
    uses:
      - postgres
```

## Code changes

- Scaffold a server-rendered app and a root Dockerfile using an approved base image and pinned dependencies.
- Serve the page at `/` and rely on platform sign-in instead of collecting or storing users’ passwords.
- Listen on `0.0.0.0:8080` and return HTTP 200 from `GET /health` without querying PostgreSQL; include the build commit in the response.
- Connect to PostgreSQL over TLS using `DB_HOST`, `DB_NAME`, `DB_USER`, and a token from the service identity; obtain a fresh token when opening new connections rather than configuring `DATABASE_URL`.
- Add schema migrations for the app’s data and retry database setup if the database is not ready yet.

## Alternatives

- If you prefer a separate browser frontend, use a static site with a backend routed under `/api` on the same address and behind the same sign-in.

## How the platform runs this project

- **One manifest, `amplifier-online.yaml`,** describes the project. Each entry
  under `services` becomes one app with its own URL (`https://<project>-<service>.<env>`),
  except services another service `routes` to, which share its URL.
- **Each service has a source:** `build:` (a Dockerfile the platform builds
  from the GitHub repo), `static:` (a website the platform builds and serves)
  or `image:` (rare: a prebuilt public image).
- **The platform does sign-in and authorization.** `auth: login` (people in a
  browser), `auth: token` (APIs called with a token) or, internal only,
  `auth: none`. Requests that fail the check never reach the code; the code
  reads who the caller is from headers. Don't write sign-in or token-validation
  code.
- **Resources are keyless.** A database or other resource is listed in
  `resources` and in the service's `uses`; the service gets variables naming
  it and connects with its own identity. There are no passwords, keys or
  connection strings to configure.
- **Configuration comes from the environment.** The platform injects each
  service's URLs, IDs and resource names; read them from the environment, never
  hard-code them.

## Steps

1. Write or change `amplifier-online.yaml` (start from the advised one).
2. Make the code match it (the pieces below say how).
3. `amplifier-online manifest validate`: fix every error.
4. Commit and push; then `amplifier-online up` (creates or updates the
   project; ask the user before the first one) and `amplifier-online deploy`
   (builds what is on GitHub and rolls it out).
5. Open the URL `up` printed and check it works.

## This environment: the Microsoft corporate tenant

- **Who can sign in:** Microsoft employees (the corporate tenant). There is no
  way to admit guests or the public.
- **Code comes from GitHub.** Repositories in `microsoft/` work as they are;
  other repositories need the Azure Pipelines GitHub App, installed by the
  repository's owner (`amplifier-online deploy check` says what's missing).
- **Builds run on an isolated build pool** that reaches Microsoft's container
  registry (`mcr.microsoft.com`) and the platform's package feed (npm, pip)
  and nothing else: no Docker Hub, pypi.org, npmjs.org or GitHub downloads
  during the build. Dockerfiles must follow the build rules
  (dockerfile-build-rules).
- **Static sites** are built with the agent's Node.js and npm only (commit a
  `package-lock.json`; pnpm and yarn builds fail).
- **`image:`** only for public images on `mcr.microsoft.com`; for anything
  else, `build:` a Dockerfile `FROM` an MCR image.
- Don't replace the platform's token check with hand-written JWT validation:
  compliance (S360 MISE) counts the platform's check.

## One container serving UI and API

```yaml
name: planner
services:
  app:
    build: .
    port: 8501
    auth: login
```

- Same origin for pages and API calls: the browser's sign-in covers both. No
  tokens, no CORS.
- The server reads the user from headers (reading-the-caller).
- `port` is the port the server listens on (Streamlit 8501, Next.js 3000,
  Django/gunicorn 8000); it must listen on `0.0.0.0`, not `localhost`.
- Paths that must work without sign-in (a webhook) go in `auth_exclude`.
- Streamlit and Gradio use websockets; they work behind the sign-in.
- A static frontend plus a separate API gets the same effect with
  static-site-with-api, without merging the two.

## What every container service needs

- **Listen on `0.0.0.0:<port>`**, where `<port>` is the manifest's `port`
  (default 8080). `localhost`/`127.0.0.1` can't be reached.
- **Answer `GET /health` with 200**, quickly and without database calls. A
  deploy waits for it and fails without it. Return the commit, so anyone can
  tell which code runs: declare `ARG GIT_COMMIT` in the Dockerfile, set
  `ENV GIT_COMMIT=${GIT_COMMIT}`, and return it.
- **Don't set CORS** (no `CORSMiddleware(allow_origins=["*"])`, no `cors()`):
  the platform sets the right origins; two sets of headers break browsers.
- **Read configuration from the environment** (URLs, client IDs, resource
  names); never hard-code hosts.
- **Start even when a resource isn't ready**: create tables lazily or retry;
  don't exit at startup.
- Pin dependency versions (a lockfile): the platform rebuilds the same commit
  weekly for security fixes, and it must still build.

```python
import os
from fastapi import FastAPI
app = FastAPI()

@app.get("/health")
def health():
    return {"status": "ok", "commit": os.environ.get("GIT_COMMIT", "unknown")}
```

```js
app.get("/health", (_req, res) => res.json({ status: "ok", commit: process.env.GIT_COMMIT ?? "unknown" }));
app.listen(3000, "0.0.0.0"); // the manifest's `port: 3000`
```

## Databases and other resources, keyless

List the resource in `resources` and in each service's `uses`. Those services
get variables naming it and connect with `DefaultAzureCredential` (the
service's own identity). **There are no passwords, keys, connection strings or
`DATABASE_URL`**: code that reads them must change to the forms below.

| Resource | Variables |
|---|---|
| `postgres` | `DB_HOST`, `DB_NAME`, `DB_USER`; password = an Entra token |
| `redis` | `REDIS_HOST`, `REDIS_PORT` (10000, TLS) |
| `cosmos` | `COSMOS_ENDPOINT`, `COSMOS_DATABASE` (NoSQL API, not MongoDB) |
| `storage` | `STORAGE_ACCOUNT`, `STORAGE_ENDPOINT` (the dfs endpoint), `STORAGE_FILESYSTEM` (the container, already created; Blob SDK: `https://<STORAGE_ACCOUNT>.blob.core.windows.net`) |
| `kusto` | `KUSTO_CLUSTER_URI`, `KUSTO_INGEST_URI`, `KUSTO_DATABASE` |

```python
# Postgres (psycopg 3); refresh the token before an hour on long-lived pools
from azure.identity import DefaultAzureCredential
cred = DefaultAzureCredential()
def connect():
    token = cred.get_token("https://ossrdbms-aad.database.windows.net/.default").token
    return psycopg.connect(host=os.environ["DB_HOST"], dbname=os.environ["DB_NAME"],
                           user=os.environ["DB_USER"], password=token, sslmode="require")
```

```js
// Postgres (pg)
import { DefaultAzureCredential } from "@azure/identity";
import pg from "pg";
const cred = new DefaultAzureCredential();
const pool = new pg.Pool({
  host: process.env.DB_HOST, database: process.env.DB_NAME, user: process.env.DB_USER, port: 5432, ssl: true,
  password: async () => (await cred.getToken("https://ossrdbms-aad.database.windows.net/.default")).token,
});
```

```python
# Redis (redis-py with redis-entraid)
from redis_entraid.cred_provider import create_from_default_azure_credential
r = redis.Redis(host=os.environ["REDIS_HOST"], port=int(os.environ["REDIS_PORT"]), ssl=True,
                credential_provider=create_from_default_azure_credential(("https://redis.azure.com/.default",)))
```

- The app owns its database's objects: it can create tables and migrate.
- Cosmos: the app reads and writes items but can't create containers; use one
  container or ask a platform admin.
- Locally, `DefaultAzureCredential` uses the developer's `az login` (they need
  data access), or run a local database instead.
- A database server in a container (`image: postgres`) loses data on restart
  and isn't backed up; use the managed resource.

```yaml
name: inventory
resources: [postgres, redis]
services:
  api:
    build: ./api
    port: 8000
    auth: token
    uses: [postgres, redis]
```

## Who can reach each service

| The service is | Use | Who gets in |
|---|---|---|
| a website or UI for people | `auth: login` | anyone in the organization who signs in |
| an API the project's own UI or services call | `auth: token` | only the callers the manifest names (`calls`, `accepts`) |
| a backend only this project's services call | `ingress: internal` (no `auth`) or `auth: token` | internal: any app on the platform; token: only its callers |

- **No anonymous public sites.** Every public service has a sign-in or token
  gate. When the request is "public, no sign-in", advise a `login` site: the
  audience is the organization, and everyone in it can open it after signing
  in. Say so plainly.
- **A few public paths** (a webhook receiver, a status page, `/openapi.json`)
  go in `auth_exclude`; each covers the path and everything under it. Those
  requests arrive with no identity: the code must not return private data
  there. `auth_exclude: ["/"]` is rejected.
- **"For my team"** means a `login` site, open to everyone in the
  organization who signs in. That is the default: don't add a list of
  allowed people unless the builder asks to keep others out (private data,
  editing that must be limited). A list is code the builder has to keep up,
  and it needs object IDs they rarely have at hand.
- **Restricting to some people** isn't a manifest setting: the code checks the
  caller (an allowed list of object IDs in `env`, or app roles; see
  reading-the-caller). Never ship an empty list that admits nobody: the first
  deploy would lock everyone out. Seed it with the IDs the builder gives, or
  let an unset list admit everyone who signs in and say so.

```yaml
name: team-tools
services:
  site:
    static: {source: ./site, build_command: "", output: .}
    auth: login
  hooks:
    build: ./hooks
    port: 8000
    auth: token
    auth_exclude: [/github-webhook]
```

## Dockerfiles that build here

1. `FROM` an image on `mcr.microsoft.com`: Azure Linux
   (`mcr.microsoft.com/azurelinux/base/python:3.12`,
   `mcr.microsoft.com/azurelinux/base/nodejs:24`) or the Docker Hub mirror
   (`mcr.microsoft.com/mirror/docker/library/node:20-bookworm-slim`, only some
   tags). Not `python:3.12` or `node:20` (Docker Hub).
2. No `# syntax=docker/dockerfile:1` line.
3. Install packages through the feed secrets, mounted only in the installing
   `RUN`: `pip_index_url` (pip) and `npmrc` (npm).
4. Nothing else from the internet: no `curl | sh`, no `apt-get`, no
   `git+https` dependencies, no corepack. OS packages: `tdnf install -y ...`.
5. The Azure Linux Python image runs `python3` (no `python`) and has no CA
   bundle: code that calls HTTPS with Python's own `urllib` needs
   `RUN tdnf install -y ca-certificates && tdnf clean all`.
6. Pin versions (a lockfile). The feed lags the public registries by about a
   week: a version published in the last days fails; re-lock older
   (`npm install --before <date>`, `uv lock --exclude-newer <date>`).

```dockerfile
# Python (pip)
FROM mcr.microsoft.com/azurelinux/base/python:3.12
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=secret,id=pip_index_url \
    pip install --no-cache-dir --index-url "$(cat /run/secrets/pip_index_url)" -r requirements.txt
COPY . .
ARG GIT_COMMIT=unknown
ENV GIT_COMMIT=${GIT_COMMIT}
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

```dockerfile
# Python (uv): export the lock, install from the feed with hashes
FROM mcr.microsoft.com/azurelinux/base/python:3.12
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY src ./src
RUN --mount=type=secret,id=pip_index_url \
    export PIP_INDEX_URL="$(cat /run/secrets/pip_index_url)" UV_INDEX_URL="$(cat /run/secrets/pip_index_url)" && \
    pip install --no-cache-dir uv && \
    uv export --frozen --no-dev --no-emit-project --format requirements-txt -o /tmp/requirements.txt && \
    uv pip install --system --no-cache --require-hashes -r /tmp/requirements.txt && \
    uv pip install --system --no-cache --no-deps .
EXPOSE 8080
CMD ["uvicorn", "mypkg.main:app", "--host", "0.0.0.0", "--port", "8080"]
```

```dockerfile
# Node (npm)
FROM mcr.microsoft.com/mirror/docker/library/node:20-bookworm-slim
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=secret,id=npmrc,target=/root/.npmrc npm ci
COPY . .
EXPOSE 3000
CMD ["node", "server.js"]
```

Don't use `uv sync` (it downloads from pypi.org or re-locks). Full recipes
(pnpm, native builds, Playwright): the build contract in the CLI's references.
