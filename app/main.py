"""Team sign-in sheet: people sign in through the platform, and each sign-in is
recorded in Postgres with an optional note."""

import base64
import html
import json
import os
import threading

import psycopg
from azure.identity import DefaultAzureCredential
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

app = FastAPI()

_credential = None
_schema_ready = False
_schema_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS signins (
    id          BIGSERIAL PRIMARY KEY,
    user_oid    TEXT NOT NULL,
    user_name   TEXT NOT NULL,
    note        TEXT NOT NULL DEFAULT '',
    signed_in_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS signins_signed_in_at ON signins (signed_in_at DESC);
"""


def connect() -> psycopg.Connection:
    """Open a connection with a fresh Entra token (keyless; no password)."""
    global _credential
    if _credential is None:
        _credential = DefaultAzureCredential()
    token = _credential.get_token("https://ossrdbms-aad.database.windows.net/.default").token
    return psycopg.connect(
        host=os.environ["DB_HOST"],
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=token,
        sslmode="require",
        connect_timeout=10,
    )


def db() -> psycopg.Connection:
    """Connect and make sure the schema exists (created lazily, retried per request)."""
    global _schema_ready
    conn = connect()
    if not _schema_ready:
        with _schema_lock:
            if not _schema_ready:
                with conn.cursor() as cur:
                    cur.execute(SCHEMA)
                conn.commit()
                _schema_ready = True
    return conn


def caller(request: Request) -> dict:
    """Who is calling, from the headers the platform's sign-in adds."""
    raw = request.headers.get("X-MS-CLIENT-PRINCIPAL")
    claims = {}
    if raw:
        try:
            principal = json.loads(base64.b64decode(raw))
            claims = {c.get("typ"): c.get("val") for c in principal.get("claims", [])}
        except ValueError:
            claims = {}
    oid = (
        request.headers.get("X-MS-CLIENT-PRINCIPAL-ID")
        or claims.get("http://schemas.microsoft.com/identity/claims/objectidentifier")
        or claims.get("oid")
        or ""
    )
    name = claims.get("name") or request.headers.get("X-MS-CLIENT-PRINCIPAL-NAME") or ""
    return {"oid": oid, "name": name}


@app.get("/health")
def health():
    return {"status": "ok", "commit": os.environ.get("GIT_COMMIT", "unknown")}


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Team sign-in</title>
<style>
 body {{ font-family: system-ui, sans-serif; max-width: 44rem; margin: 2rem auto; padding: 0 1rem; color: #222; }}
 h1 {{ margin-bottom: .25rem; }}
 .who {{ color: #555; margin-top: 0; }}
 form {{ display: flex; gap: .5rem; margin: 1.5rem 0; }}
 input[type=text] {{ flex: 1; padding: .5rem; font-size: 1rem; }}
 button {{ padding: .5rem 1.25rem; font-size: 1rem; cursor: pointer; }}
 table {{ width: 100%; border-collapse: collapse; }}
 th, td {{ text-align: left; padding: .4rem .5rem; border-bottom: 1px solid #ddd; }}
 .err {{ background: #fee; border: 1px solid #f99; padding: .75rem; }}
 .ok {{ background: #efe; border: 1px solid #9c9; padding: .75rem; }}
</style></head><body>
<h1>Team sign-in</h1>
<p class="who">Signed in as <strong>{name}</strong></p>
{banner}
<form method="post" action="/signin">
  <input type="text" name="note" maxlength="200" placeholder="Note (optional): working from, status, ...">
  <button type="submit">Sign in</button>
</form>
<h2>Recent sign-ins</h2>
{table}
</body></html>"""


@app.get("/", response_class=HTMLResponse)
def index(request: Request, done: int = 0):
    who = caller(request)
    banner = '<p class="ok">You are signed in for today. Thanks!</p>' if done else ""
    try:
        with db() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT user_name, note, signed_in_at FROM signins "
                "ORDER BY signed_in_at DESC LIMIT 50"
            )
            rows = cur.fetchall()
        if rows:
            body = "".join(
                f"<tr><td>{html.escape(n)}</td><td>{html.escape(note)}</td>"
                f"<td>{t.strftime('%Y-%m-%d %H:%M UTC')}</td></tr>"
                for n, note, t in rows
            )
            table = f"<table><tr><th>Who</th><th>Note</th><th>When</th></tr>{body}</table>"
        else:
            table = "<p>No sign-ins yet. Be the first!</p>"
    except Exception as exc:  # database not ready yet, or not configured locally
        print(f"database error: {exc!r}", flush=True)
        table = '<p class="err">The database is not reachable right now. Try again in a minute.</p>'
    return PAGE.format(name=html.escape(who["name"] or "unknown user"), banner=banner, table=table)


@app.post("/signin")
def signin(request: Request, note: str = Form("")):
    who = caller(request)
    if not who["oid"]:
        return HTMLResponse("Not signed in.", status_code=401)
    with db() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO signins (user_oid, user_name, note) VALUES (%s, %s, %s)",
            (who["oid"], who["name"] or who["oid"], note.strip()[:200]),
        )
    return RedirectResponse("/?done=1", status_code=303)
