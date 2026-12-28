"""Resolve HTTP API and same-origin production web distribution."""

import hashlib
import hmac
import json
import os
import secrets
import psycopg
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import connectors, fixes, intelligence, rag, reports
from .rag.index import candidates, index_document
from .db import Database, SCHEMA_VERSION, new_id, now
from .schemas import (
    Attempt, IncidentEvent, Feedback, IntakeTicket, Invitation, Login, NewDocument, NewNote, NewTicket, Register,
    PublishFix, Rules, Search, Severity, Status, UpdateTicket, WorkspaceUpdate,
)
from .seed import seed_demo

COOKIE = "resolve_session"
SESSION_TTL = 12 * 60 * 60
DEMO_TTL = 4 * 60 * 60
MAX_BODY = 1024 * 1024
PASSWORD_ITERATIONS = 600_000
MAX_DOCS = 250
MAX_TICKETS = 1000
MAX_NOTES = 100
ADMIN = {"owner", "admin"}
WRITE = {"owner", "admin", "agent"}
MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
LOOPBACK = {"localhost", "127.0.0.1", "::1"}
DASHBOARD_STATUSES = ("open", "in_progress", "resolved", "closed")
DUMMY_HASH = "pbkdf2_sha256:600000:" + "0" * 32 + ":" + "0" * 64


def _origin(value: str) -> str | None:
    try:
        url = urlsplit(value)
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username
                or url.password or url.path not in {"", "/"} or url.query or url.fragment):
            return None
        host = "[" + url.hostname + "]" if ":" in url.hostname else url.hostname
        port = url.port
        suffix = "" if port is None or (url.scheme, port) in {("https", 443), ("http", 80)} else ":" + str(port)
        return f"{url.scheme}://{host}{suffix}"
    except ValueError:
        return None


class ApiPolicy:
    """Restrict mutating origins and request size even for chunked uploads."""

    def __init__(self, app, *, allowed_origins: set[str], production: bool):
        self.app = app
        self.allowed_origins = allowed_origins
        self.production = production

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        api = scope["path"] == "/api" or scope["path"].startswith("/api/")

        async def secured(message):
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                headers.extend([
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"same-origin"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                ])
                if api:
                    headers.append((b"cache-control", b"no-store"))
                if not api and self.production:
                    headers.append((
                        b"content-security-policy",
                        b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                        b"img-src 'self' data:; font-src 'self'; connect-src 'self'; "
                        b"object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
                    ))
            await send(message)

        async def reject(status: int, detail: str):
            await JSONResponse({"detail": detail}, status)(scope, receive, secured)

        if api and scope["method"] in MUTATING:
            headers = dict(scope["headers"])
            origin = headers.get(b"origin")
            if headers.get(b"sec-fetch-site") == b"cross-site":
                return await reject(403, "Cross-origin requests are not accepted.")
            if origin is not None:
                candidate = _origin(origin.decode("latin1"))
                dynamic_origin = None
                if not self.production:
                    host = headers.get(b"host", b"").decode("latin1")
                    dynamic = _origin(f'{scope["scheme"]}://{host}')
                    if dynamic and urlsplit(dynamic).hostname in LOOPBACK:
                        dynamic_origin = dynamic
                if candidate is None or (candidate not in self.allowed_origins and candidate != dynamic_origin):
                    return await reject(403, "Cross-origin requests are not accepted.")
            declared = headers.get(b"content-length")
            if declared:
                try:
                    if int(declared) > MAX_BODY:
                        return await reject(413, "Request exceeds 1 MB.")
                except ValueError:
                    return await reject(400, "Invalid Content-Length.")
            pieces = bytearray()
            while True:
                event = await receive()
                if event["type"] == "http.disconnect":
                    return
                pieces.extend(event.get("body", b""))
                if len(pieces) > MAX_BODY:
                    return await reject(413, "Request exceeds 1 MB.")
                if not event.get("more_body"):
                    break
            if pieces and scope["method"] in {"POST", "PUT", "PATCH"}:
                content_type = headers.get(b"content-type", b"").lower().split(b";", 1)[0].strip()
                if content_type != b"application/json":
                    return await reject(415, "Send the request as application/json.")
            original_receive = receive
            first = True

            async def receive_buffered():
                nonlocal first
                if first:
                    first = False
                    return {"type": "http.request", "body": bytes(pieces), "more_body": False}
                return await original_receive()

            return await self.app(scope, receive_buffered, secured)
        return await self.app(scope, receive, secured)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PASSWORD_ITERATIONS)
    return f"pbkdf2_sha256:{PASSWORD_ITERATIONS}:{salt.hex()}:{digest.hex()}"


def _verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt, expected = encoded.split(":")
        if algorithm != "pbkdf2_sha256" or int(iterations) != PASSWORD_ITERATIONS:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(actual, bytes.fromhex(expected))
    except ValueError:
        return False


def _to_user(row) -> dict:
    user = dict(row)
    return {key: user[key] for key in ("id", "name", "email", "role", "organization_id", "organization")} | {
        "is_demo": bool(user["is_demo"]),
    }


USER_QUERY = """SELECT u.*,o.name AS organization,o.is_demo
                FROM users u JOIN organizations o ON u.organization_id=o.id"""


def _issue_session(conn, response: Response, user: dict, *, secure: bool) -> None:
    token = secrets.token_urlsafe(32)
    ttl = DEMO_TTL if user["is_demo"] else SESSION_TTL
    timestamp = int(time.time())
    conn.execute("DELETE FROM sessions WHERE expires_at <= %s", (timestamp,))
    conn.execute(
        "INSERT INTO sessions (token_hash,user_id,expires_at) VALUES(%s,%s,%s)",
        (_token_hash(token), user["id"], timestamp + ttl),
    )
    response.set_cookie(COOKIE, token, max_age=ttl, httponly=True, secure=secure, samesite="lax", path="/")


def _audit(conn, user, action, entity_type, entity_id, detail="") -> None:
    conn.execute(
        """INSERT INTO audit_events (id,organization_id,actor_user_id,action,entity_type,entity_id,detail,created_at)
           VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
        (new_id(), user["organization_id"], user["id"], action, entity_type, entity_id, detail, now()),
    )


def _ticket_row(conn, org_id, ticket_id):
    row = conn.execute("SELECT * FROM tickets WHERE id=%s AND organization_id=%s", (ticket_id, org_id)).fetchone()
    if row is None:
        raise HTTPException(404, "Ticket not found.")
    return row


def _ticket_data(row, notes=(), feedback=None) -> dict:
    data = dict(row)
    data.pop("organization_id", None)
    data["diagnosis"] = json.loads(data["diagnosis"]) if data["diagnosis"] else None
    data["notes"] = [dict(note) for note in notes]
    data["feedback"] = dict(feedback) if feedback else None
    return data


def _ticket_detail(conn, user, ticket_id):
    ticket = _ticket_row(conn, user["organization_id"], ticket_id)
    notes = conn.execute(
        """SELECT n.id,n.text,u.name AS author,n.created_at FROM notes n
           JOIN users u ON n.author_user_id=u.id
           WHERE n.ticket_id=%s ORDER BY n.created_at,n.id""",
        (ticket_id,),
    ).fetchall()
    feedback = conn.execute(
        "SELECT rating,comment,created_at FROM feedback WHERE ticket_id=%s AND user_id=%s",
        (ticket_id, user["id"]),
    ).fetchone()
    published = conn.execute(
        "SELECT document_id FROM verified_fixes WHERE ticket_id=%s", (ticket_id,),
    ).fetchone()
    return _ticket_data(ticket, notes, feedback) | {"fix_id": published["document_id"] if published else None}


def _doc_data(row):
    result = dict(row)
    result.pop("organization_id", None)
    return result


def _knowledge_revision(conn, org):
    return tuple((row["id"], row["updated_at"]) for row in conn.execute(
        "SELECT id,updated_at FROM documents WHERE organization_id=%s ORDER BY id", (org,)
    ))


def _safe_diagnosis(result: dict, documents: list[dict]) -> dict:
    """Revalidate citations and sanitize the entire rendered result, never fall back to raw logs."""
    by_id = {str(d["id"]): d for d in documents}
    if not isinstance(result, dict):
        result = {}
    sanitize = rag.sanitize_evidence
    citations = []
    cited_bodies = []
    candidates = result.get("citations")
    for entry in (candidates[:8] if isinstance(candidates, list) else []):
        if not isinstance(entry, dict):
            continue
        doc = by_id.get(str(entry.get("id", "")))
        if doc is None:
            continue
        clean_excerpt = sanitize(str(entry.get("excerpt") or "")[:1600])
        normalized_content = " ".join(sanitize(doc["content"]).split())
        lines = [" ".join(line.split()) for line in clean_excerpt.splitlines() if line.strip()]
        # Excerpts are several grounded lines, not necessarily adjacent in the source.
        if not lines or not all(line in normalized_content for line in lines):
            continue
        cited_bodies.append(normalized_content)
        citations.append({
            "id": doc["id"], "title": sanitize(doc["title"])[:250] or "Workspace source",
            "source": sanitize(doc["source"])[:500],
            "excerpt": clean_excerpt, "score": _number(entry.get("score")),
        })
    abstained = bool(result.get("abstained", True)) or not citations
    no_evidence = "There is not enough matching workspace evidence to suggest a fix. Add a relevant runbook or confirmed incident and try again."
    steps = []
    proposed_steps = result.get("steps")
    if not abstained and isinstance(proposed_steps, list):
        for item in proposed_steps[:8]:
            if isinstance(item, str):
                step = " ".join(sanitize(item[:500]).split())
                if step and any(step in body for body in cited_bodies):
                    steps.append(step)
    safe_answer = sanitize(str(result.get("answer") or "")[:4000]) if citations else ""
    output = {
        "answer": safe_answer or no_evidence,
        "confidence": _number(result.get("confidence")) if citations else 0.0,
        "abstained": abstained,
        "citations": citations,
        "steps": steps,
        "mode": sanitize(str(result.get("mode") or "local"))[:100] or "local",
    }
    for key in ("cause", "verification", "reason"):
        if isinstance(result.get(key), str) and (citations or key == "reason"):
            output[key] = sanitize(result[key][:1000])
    return output

def _number(value) -> float:
    try:
        value = float(value)
        return round(min(1.0, max(0.0, value)), 4) if value == value else 0.0
    except (ValueError, TypeError, OverflowError):
        return 0.0


def _clear_stale_diagnoses(conn, org: str) -> None:
    # Removing or replacing source evidence makes old generated text unverifiable.
    conn.execute("UPDATE tickets SET diagnosis=NULL WHERE organization_id=%s AND diagnosis IS NOT NULL", (org,))


def _limit(db: Database, bucket: str, subject: str, max_attempts: int, seconds: int) -> None:
    timestamp = int(time.time())
    key = bucket + ":" + _token_hash(subject)
    with db.connect(write=True) as conn:
        conn.execute("DELETE FROM auth_limits WHERE window_end <= %s", (timestamp,))
        row = conn.execute("SELECT attempts,window_end FROM auth_limits WHERE key=%s", (key,)).fetchone()
        if row is not None and row["attempts"] >= max_attempts:
            raise HTTPException(429, "Too many requests. Try again later.", headers={
                "Retry-After": str(row["window_end"] - timestamp),
            })
        conn.execute(
            """INSERT INTO auth_limits (key,attempts,window_end) VALUES(%s,1,%s)
               ON CONFLICT(key) DO UPDATE SET attempts=auth_limits.attempts+1""",
            (key, timestamp + seconds),
        )


def _client(request: Request) -> str:
    # Uvicorn may set this from forwarded headers only for trusted proxy peers.
    return request.client.host if request.client else "unknown"


def create_app(
    database_url: str | None = None,
    *,
    demo_enabled: bool | None = None,
    secure_cookies: bool | None = None,
    allowed_origins: list[str] | set[str] | None = None,
) -> FastAPI:
    production = os.getenv("RESOLVE_ENV", "").casefold() == "production"
    public_origin = os.getenv("RESOLVE_PUBLIC_ORIGIN", "")
    normalized_origin = _origin(public_origin) if public_origin else None
    if public_origin and normalized_origin is None:
        raise RuntimeError("RESOLVE_PUBLIC_ORIGIN must be a URL origin with no path.")
    if production and not normalized_origin:
        raise RuntimeError("Set RESOLVE_PUBLIC_ORIGIN to the HTTPS origin before starting in production.")
    if production and normalized_origin:
        parsed = urlsplit(normalized_origin)
        if parsed.scheme != "https" and parsed.hostname not in LOOPBACK:
            raise RuntimeError("RESOLVE_PUBLIC_ORIGIN must use HTTPS in production outside loopback.")
    origins = {_origin(value) for value in (allowed_origins or ())}
    if None in origins:
        raise RuntimeError("Allowed origins must be valid URL origins.")
    origins.discard(None)
    if normalized_origin:
        origins.add(normalized_origin)
    if not production:
        origins.update({"http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8000", "http://127.0.0.1:8000"})
    if demo_enabled is None:
        explicit_demo = os.getenv("RESOLVE_DEMO")
        demo_enabled = (explicit_demo == "1") if explicit_demo is not None else not production
    if secure_cookies is None:
        secure_cookies = production
    if production and not secure_cookies:
        raise RuntimeError("Production sessions require Secure cookies.")
    public_signup = os.getenv("RESOLVE_SIGNUP", "0" if production else "1") == "1"
    db = Database(database_url)

    @asynccontextmanager
    async def lifespan(app):
        db.initialize()
        yield

    app = FastAPI(
        title="Resolve API",
        version="1.0.0",
        docs_url=None if production else "/api/docs",
        redoc_url=None,
        openapi_url=None if production else "/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.db = db
    app.add_middleware(ApiPolicy, allowed_origins=origins, production=production)
    api = APIRouter(prefix="/api")

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError):
        # Do not echo an invalid password, log, note or document in an error response.
        public = [{key: err[key] for key in ("loc", "msg", "type")} for err in error.errors()]
        return JSONResponse({"detail": public}, status_code=422)

    def current_user(request: Request) -> dict:
        token = request.cookies.get(COOKIE, "")
        if not (32 <= len(token) <= 128):
            raise HTTPException(401, "Sign in to continue.")
        with db.connect() as conn:
            row = conn.execute(
                USER_QUERY + " JOIN sessions s ON s.user_id=u.id WHERE s.token_hash=%s AND s.expires_at>%s",
                (_token_hash(token), int(time.time())),
            ).fetchone()
        if row is None or (row["is_demo"] and not demo_enabled):
            raise HTTPException(401, "Sign in to continue.")
        return _to_user(row)

    def writer(request: Request):
        user = current_user(request)
        if user["role"] not in WRITE:
            raise HTTPException(403, "This role has read-only access.")
        return user

    def admin(request: Request):
        user = current_user(request)
        if user["role"] not in ADMIN:
            raise HTTPException(403, "Workspace administration is restricted.")
        return user

    Reader = Annotated[dict, Depends(current_user)]
    Writer = Annotated[dict, Depends(writer)]
    Admin = Annotated[dict, Depends(admin)]

    @api.get("/health")
    def health():
        return {"status": "ok"}

    @api.get("/ready")
    def ready():
        try:
            with db.connect() as conn:
                version = conn.execute("SELECT version FROM resolve_schema WHERE id=1").fetchone()["version"]
                if version != SCHEMA_VERSION:
                    return JSONResponse({"status": "not_ready"}, status_code=503)
                conn.execute("SELECT id FROM organizations LIMIT 1").fetchone()
        except psycopg.Error:
            return JSONResponse({"status": "not_ready"}, status_code=503)
        return {"status": "ready"}

    @api.get("/config")
    def config():
        return {"demo_enabled": demo_enabled, "signup_enabled": public_signup}

    @api.post("/auth/register", status_code=201)
    def register(payload: Register, request: Request, response: Response):
        if not payload.invite_token and not public_signup:
            raise HTTPException(403, "A workspace invitation is required.")
        if not payload.invite_token and not payload.organization:
            raise HTTPException(422, "Enter a workspace name.")
        _limit(db, "register-ip", _client(request), 12, 15 * 60)
        # Password work outside the database's single-writer region.
        hashed = _password_hash(payload.password)
        timestamp, user_id = now(), new_id()
        try:
            with db.connect(write=True) as conn:
                org_id, role = new_id(), "owner"
                if payload.invite_token:
                    link = _token_hash(payload.invite_token)
                    invitation = conn.execute(
                        "SELECT * FROM invitations WHERE token_hash=%s AND email=%s AND expires_at>%s",
                        (link, payload.email, int(time.time())),
                    ).fetchone()
                    if invitation is None:
                        raise HTTPException(400, "This invitation is invalid, expired or for another email.")
                    org_id, role = invitation["organization_id"], invitation["role"]
                    conn.execute("DELETE FROM invitations WHERE token_hash=%s", (link,))
                else:
                    conn.execute(
                        "INSERT INTO organizations(id,name,is_demo,created_at) VALUES(%s,%s,0,%s)",
                        (org_id, payload.organization, timestamp),
                    )
                conn.execute(
                    """INSERT INTO users(id,organization_id,name,email,password_hash,role,created_at)
                       VALUES(%s,%s,%s,%s,%s,%s,%s)""",
                    (user_id, org_id, payload.name, payload.email, hashed, role, timestamp),
                )
                user = _to_user(conn.execute(USER_QUERY + " WHERE u.id=%s", (user_id,)).fetchone())
                _issue_session(conn, response, user, secure=secure_cookies)
                _audit(conn, user, "workspace.joined" if payload.invite_token else "workspace.created", "workspace", org_id)
        except psycopg.IntegrityError as error:
            if "users.email" not in str(error):
                raise
            raise HTTPException(409, "An account already exists for that email.") from None
        return user

    @api.post("/auth/login")
    def login(payload: Login, request: Request, response: Response):
        _limit(db, "login-ip", _client(request), 40, 15 * 60)
        _limit(db, "login-email", payload.email, 12, 15 * 60)
        with db.connect() as conn:
            row = conn.execute(USER_QUERY + " WHERE u.email=%s", (payload.email,)).fetchone()
        digest = row["password_hash"] if row is not None and row["password_hash"] else DUMMY_HASH
        valid = _verify_password(payload.password, digest)
        if not valid or row is None or row["is_demo"]:
            raise HTTPException(401, "Email or password is incorrect.")
        user = _to_user(row)
        with db.connect(write=True) as conn:
            conn.execute("DELETE FROM auth_limits WHERE key=%s", ("login-email:" + _token_hash(payload.email),))
            _issue_session(conn, response, user, secure=secure_cookies)
        return user

    @api.post("/auth/demo", status_code=201)
    def demo(request: Request, response: Response):
        if not demo_enabled:
            raise HTTPException(404, "Demo access is disabled.")
        _limit(db, "demo-ip", _client(request), 20, 15 * 60)
        org_id, user_id, timestamp = new_id(), new_id(), now()
        email = "demo+" + user_id[:16] + "@resolve.example"
        with db.connect(write=True) as conn:
            # Demo sessions are disposable. Reclaim expired workspaces without touching real ones.
            older = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="microseconds")
            conn.execute("DELETE FROM organizations WHERE is_demo=1 AND created_at<%s", (older,))
            conn.execute("INSERT INTO organizations VALUES(%s,%s,1,%s)", (org_id, "Northstar Operations", timestamp))
            conn.execute(
                """INSERT INTO users(id,organization_id,name,email,password_hash,role,created_at)
                   VALUES(%s,%s,%s,%s,NULL,'owner',%s)""",
                (user_id, org_id, "Demo Analyst", email, timestamp),
            )
            seed_demo(conn, org_id, user_id)
            user = _to_user(conn.execute(USER_QUERY + " WHERE u.id=%s", (user_id,)).fetchone())
            _issue_session(conn, response, user, secure=secure_cookies)
        return user

    @api.post("/auth/logout", status_code=204)
    def logout(request: Request, response: Response):
        token = request.cookies.get(COOKIE, "")
        if 32 <= len(token) <= 128:
            with db.connect(write=True) as conn:
                conn.execute("DELETE FROM sessions WHERE token_hash=%s", (_token_hash(token),))
        response.delete_cookie(COOKIE, path="/", secure=secure_cookies, httponly=True, samesite="lax")
        return None

    @api.get("/auth/me")
    def me(user: Reader):
        return user

    @api.get("/workspace/members")
    def members(user: Admin):
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT id,name,email,role,created_at FROM users WHERE organization_id=%s ORDER BY created_at",
                (user["organization_id"],),
            ).fetchall()
        return [dict(row) for row in rows]

    @api.patch("/workspace")
    def rename_workspace(payload: WorkspaceUpdate, user: Admin):
        org = user["organization_id"]
        with db.connect(write=True) as conn:
            conn.execute("UPDATE organizations SET name=%s WHERE id=%s", (payload.name, org))
            _audit(conn, user, "workspace.renamed", "workspace", org)
        return user | {"organization": payload.name}

    @api.post("/workspace/invitations", status_code=201)
    def invite(payload: Invitation, user: Admin, request: Request):
        if user["is_demo"]:
            raise HTTPException(403, "Invitations are unavailable in disposable demos.")
        if payload.role == "admin" and user["role"] != "owner":
            raise HTTPException(403, "Only an owner may invite administrators.")
        _limit(db, "invite-user", user["id"], 20, 60 * 60)
        token = secrets.token_urlsafe(32)
        org, timestamp = user["organization_id"], int(time.time())
        invitation_id = _token_hash(token)
        with db.connect(write=True) as conn:
            conn.execute(
                "DELETE FROM invitations WHERE expires_at<=%s OR (organization_id=%s AND email=%s)",
                (timestamp, org, payload.email),
            )
            conn.execute(
                """INSERT INTO invitations(token_hash,organization_id,email,role,expires_at,created_at)
                   VALUES(%s,%s,%s,%s,%s,%s)""",
                (invitation_id, org, payload.email, payload.role, timestamp + 86400, now()),
            )
            _audit(conn, user, "member.invited", "workspace", org, f"Role: {payload.role}")
        base = normalized_origin or str(request.base_url).rstrip("/")
        return {
            "invite_token": token, "invite_url": f"{base}/#invite={token}",
            "email": payload.email, "role": payload.role, "expires_in": 86400,
        }

    def _intake_owner(user: dict) -> str:
        if user["role"] != "owner" or user["is_demo"]:
            raise HTTPException(403, "Only owners of non-demo workspaces can manage intake credentials.")
        return user["organization_id"]

    def _intake_info(row, base_url: str) -> dict:
        return {
            "enabled": row is not None,
            "created_at": row["created_at"] if row else None,
            "last_used_at": row["last_used_at"] if row else None,
            "url": base_url + "/api/intake/tickets",
        }

    @api.get("/workspace/intake")
    def get_intake(user: Admin, request: Request):
        org = _intake_owner(user)
        with db.connect() as conn:
            row = conn.execute("SELECT created_at,last_used_at FROM intake_tokens WHERE organization_id=%s", (org,)).fetchone()
        return _intake_info(row, normalized_origin or str(request.base_url).rstrip("/"))

    @api.post("/workspace/intake", status_code=201)
    def rotate_intake(user: Admin, request: Request):
        org = _intake_owner(user)
        _limit(db, "intake-rotation", org, 10, 60 * 60)
        token, timestamp = "rslv_" + secrets.token_urlsafe(32), now()
        with db.connect(write=True) as conn:
            conn.execute(
                """INSERT INTO intake_tokens(organization_id,token_hash,created_by,created_at,last_used_at)
                   VALUES(%s,%s,%s,%s,NULL)
                   ON CONFLICT(organization_id) DO UPDATE SET token_hash=excluded.token_hash,
                   created_by=excluded.created_by,created_at=excluded.created_at,last_used_at=NULL""",
                (org, _token_hash(token), user["id"], timestamp),
            )
            _audit(conn, user, "intake.rotated", "workspace", org)
        return _intake_info(
            {"created_at": timestamp, "last_used_at": None}, normalized_origin or str(request.base_url).rstrip("/"),
        ) | {"token": token}

    @api.delete("/workspace/intake", status_code=204)
    def revoke_intake(user: Admin):
        org = _intake_owner(user)
        with db.connect(write=True) as conn:
            changed = conn.execute("DELETE FROM intake_tokens WHERE organization_id=%s", (org,)).rowcount
            if changed:
                _audit(conn, user, "intake.revoked", "workspace", org)
        return None

    def ingest(conn, payload, integration):
        org, timestamp = integration["organization_id"], now()
        if payload.external_id:
            replay = conn.execute(
                "SELECT ticket_id FROM intake_events WHERE organization_id=%s AND external_id=%s",
                (org, payload.external_id),
            ).fetchone()
            if replay is not None:
                return {"id": replay["ticket_id"], "duplicate": True}
        if conn.execute("SELECT count(*) FROM tickets WHERE organization_id=%s", (org,)).fetchone()["count"] >= MAX_TICKETS:
            raise HTTPException(409, "This workspace has reached its 1000-ticket limit.")
        ticket_id = new_id()
        conn.execute(
            """INSERT INTO tickets (id,organization_id,title,description,severity,status,assignee,created_at,updated_at)
               VALUES(%s,%s,%s,%s,%s,'open',NULL,%s,%s)""",
            (ticket_id, org, payload.title, payload.description, payload.severity, timestamp, timestamp),
        )
        if payload.external_id:
            conn.execute(
                "INSERT INTO intake_events(organization_id,external_id,source,ticket_id) VALUES(%s,%s,%s,%s)",
                (org, payload.external_id, payload.source, ticket_id),
            )
        _audit(conn, integration, "ticket.intake_received", "ticket", ticket_id, payload.source)
        if reports.route(conn, org, ticket_id, payload.title, payload.description):
            _audit(conn, integration, "ticket.rule_applied", "ticket", ticket_id, "Automatic routing")
        return {"id": ticket_id, "duplicate": False}

    def authenticated_intake(request, payloads):
        header = request.headers.get("authorization", "")
        scheme, separator, token = header.partition(" ")
        invalid = HTTPException(401, "A valid workspace intake token is required.", headers={"WWW-Authenticate": "Bearer"})
        if not separator or scheme.casefold() != "bearer" or not token.startswith("rslv_") or len(token) != 48:
            raise invalid
        _limit(db, "intake-ip", _client(request), 120, 60)
        digest = _token_hash(token)
        with db.connect() as conn:
            grant = conn.execute(
                "SELECT organization_id FROM intake_tokens WHERE token_hash=%s", (digest,),
            ).fetchone()
        if grant is None:
            raise invalid
        org = grant["organization_id"]
        _limit(db, "intake-org", org, 90, 60)
        timestamp = now()
        with db.connect(write=True) as conn:
            current = conn.execute(
                "SELECT created_by FROM intake_tokens WHERE organization_id=%s AND token_hash=%s", (org, digest),
            ).fetchone()
            if current is None:
                raise invalid
            integration = {"organization_id": org, "id": current["created_by"]}
            conn.execute("UPDATE intake_tokens SET last_used_at=%s WHERE organization_id=%s", (timestamp, org))
            return [ingest(conn, item, integration) for item in payloads]

    @api.post("/intake/tickets", status_code=201)
    def receive_ticket(payload: IntakeTicket, request: Request, response: Response):
        result = authenticated_intake(request, [payload])[0]
        if result["duplicate"]:
            response.status_code = 200
        return result

    def normalize(provider, data):
        try:
            return connectors.convert(provider, data)
        except (KeyError, TypeError, ValueError, AttributeError, IndexError, RecursionError):
            raise HTTPException(422, "Unsupported payload. Check the provider, required fields and size.") from None

    @api.post("/intake/alerts/{provider}")
    def alert_intake(provider: str, payload: dict, request: Request):
        if provider not in ("grafana", "prometheus"):
            raise HTTPException(404, "Unsupported alert provider.")
        return authenticated_intake(request, normalize(provider, payload))

    @api.post("/imports/{provider}")
    def import_source(provider: str, payload: dict, user: Admin, preview: bool = True):
        items = normalize(provider, payload)
        if preview:
            return [item.model_dump() for item in items]
        org = user["organization_id"]
        results = []
        with db.connect(write=True) as conn:
            for item in items:
                if isinstance(item, IntakeTicket):
                    results.append(ingest(conn, item, user) | {"kind": "ticket"})
                    continue
                existing = conn.execute(
                    "SELECT id FROM documents WHERE organization_id=%s AND source=%s", (org, item.source),
                ).fetchone()
                if existing:
                    results.append({"kind": "source", "id": existing["id"], "duplicate": True})
                    continue
                results.append({"kind": "source", "id": insert_document(conn, item, user)["id"], "duplicate": False})
        return results

    @api.get("/tickets")
    def list_tickets(
        user: Reader,
        status: Status | None = None,
        severity: Severity | None = None,
        q: Annotated[str | None, Query(max_length=160)] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 100,
        offset: Annotated[int, Query(ge=0, le=1000)] = 0,
    ):
        conditions = ["organization_id=%s"]
        values = [user["organization_id"]]
        if status:
            conditions.append("status=%s")
            values.append(status)
        if severity:
            conditions.append("severity=%s")
            values.append(severity)
        if q and q.strip():
            conditions.append("(strpos(lower(title),lower(%s))>0 OR strpos(lower(description),lower(%s))>0)")
            values.extend([q.strip(), q.strip()])
        with db.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM tickets WHERE {' AND '.join(conditions)} ORDER BY updated_at DESC,id LIMIT %s OFFSET %s",
                (*values, limit, offset),
            ).fetchall()
        return [_ticket_data(row) for row in rows]

    @api.post("/tickets", status_code=201)
    def create_ticket(payload: NewTicket, user: Writer):
        ticket_id, timestamp, org = new_id(), now(), user["organization_id"]
        with db.connect(write=True) as conn:
            if conn.execute("SELECT count(*) FROM tickets WHERE organization_id=%s", (org,)).fetchone()["count"] >= MAX_TICKETS:
                raise HTTPException(409, "This workspace has reached its 1000-ticket limit.")
            conn.execute(
                """INSERT INTO tickets (id,organization_id,title,description,severity,status,assignee,created_at,updated_at)
                   VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (ticket_id, org, payload.title, payload.description, payload.severity, payload.status,
                 payload.assignee, timestamp, timestamp),
            )
            _audit(conn, user, "ticket.created", "ticket", ticket_id, payload.title)
            if reports.route(conn, org, ticket_id, payload.title, payload.description):
                _audit(conn, user, "ticket.rule_applied", "ticket", ticket_id, "Automatic routing")
            return _ticket_detail(conn, user, ticket_id)

    @api.get("/tickets/{ticket_id}")
    def get_ticket(ticket_id: str, user: Reader):
        with db.connect() as conn:
            return _ticket_detail(conn, user, ticket_id)

    @api.patch("/tickets/{ticket_id}")
    def update_ticket(ticket_id: str, payload: UpdateTicket, user: Writer):
        changes = payload.model_dump(exclude_unset=True)
        if any(v is None for key, v in changes.items() if key != "assignee"):
            raise HTTPException(422, "Only the assignee can be cleared.")
        org = user["organization_id"]
        with db.connect(write=True) as conn:
            old = _ticket_row(conn, org, ticket_id)
            changes = {key: value for key, value in changes.items() if value != old[key]}
            if changes:
                changed_fields = list(changes)
                if {"title", "description"} & changes.keys():
                    changes["diagnosis"] = None
                changes["updated_at"] = now()
                if "status" in changes:
                    changes["resolved_at"] = (old["resolved_at"] or changes["updated_at"]) if changes["status"] in ("closed", "resolved") else None
                updates = ",".join(f"{key}=%s" for key in changes)
                conn.execute(
                    f"UPDATE tickets SET {updates} WHERE id=%s AND organization_id=%s",
                    (*changes.values(), ticket_id, org),
                )
                if "status" in changed_fields:
                    _audit(conn, user, "ticket.status_changed", "ticket", ticket_id, f'{old["status"]} â†’ {changes["status"]}')
                if set(changed_fields) - {"status"}:
                    _audit(conn, user, "ticket.updated", "ticket", ticket_id, "Updated " + ", ".join(changed_fields))
            return _ticket_detail(conn, user, ticket_id)

    @api.get("/tickets/{ticket_id}/events")
    def events(ticket_id: str, user: Reader):
        org = user["organization_id"]
        with db.connect() as conn:
            _ticket_row(conn, org, ticket_id)
            return _read_audit(conn, org, 100, 0, ticket_id)

    @api.post("/tickets/{ticket_id}/notes", status_code=201)
    def add_note(ticket_id: str, payload: NewNote, user: Writer):
        org = user["organization_id"]
        with db.connect(write=True) as conn:
            ticket = _ticket_row(conn, org, ticket_id)
            if conn.execute("SELECT count(*) FROM notes WHERE ticket_id=%s", (ticket_id,)).fetchone()["count"] >= MAX_NOTES:
                raise HTTPException(409, "This ticket has reached its 100-note limit.")
            note_id, timestamp = new_id(), now()
            conn.execute(
                "INSERT INTO notes(id,ticket_id,author_user_id,text,created_at) VALUES(%s,%s,%s,%s,%s)",
                (note_id, ticket_id, user["id"], payload.text, timestamp),
            )
            # Notes can supply new evidence, but do not silently erase the preceding investigation.
            prior = json.loads(ticket["diagnosis"]) if ticket["diagnosis"] else None
            stale = json.dumps(prior | {"stale": True}, ensure_ascii=False) if prior else None
            conn.execute(
                "UPDATE tickets SET updated_at=%s,diagnosis=%s WHERE id=%s AND organization_id=%s",
                (timestamp, stale, ticket_id, org),
            )
            _audit(conn, user, "ticket.note_added", "ticket", ticket_id)
        return {"id": note_id, "text": payload.text, "author": user["name"], "created_at": timestamp}

    @api.post("/tickets/{ticket_id}/fix", status_code=201)
    def publish_fix(ticket_id: str, payload: PublishFix, user: Writer):
        with db.connect(write=True) as conn:
            ticket = _ticket_row(conn, user["organization_id"], ticket_id)
            doc_id = fixes.publish(conn, user, ticket, payload, MAX_DOCS)
            if ticket["status"] in ("open", "in_progress"):
                _audit(conn, user, "ticket.status_changed", "ticket", ticket_id, "Resolved with a verified fix")
            _audit(conn, user, "ticket.fix_published", "ticket", ticket_id, payload.title)
            _audit(conn, user, "document.created", "document", doc_id, payload.title)
            return _ticket_detail(conn, user, ticket_id)

    @api.post("/tickets/{ticket_id}/analyze")
    def analyze(ticket_id: str, user: Writer):
        org = user["organization_id"]
        _limit(db, "analyze-user", user["id"], 45, 60)
        with db.connect() as conn:
            ticket = _ticket_detail(conn, user, ticket_id)
            recent_notes = "\n".join(n["text"][:1000] for n in ticket["notes"][-4:])
            query = f'{ticket["title"]}\n{ticket["description"]}\n{recent_notes}'[:12000]
            documents = candidates(conn, org, query, ticket_id)
            revision = _knowledge_revision(conn, org)
        result = _safe_diagnosis(rag.retrieve_and_answer(query, documents), documents)
        with db.connect(write=True) as conn:
            latest = _ticket_row(conn, org, ticket_id)
            if latest["updated_at"] != ticket["updated_at"] or _knowledge_revision(conn, org) != revision:
                raise HTTPException(409, "The incident or evidence changed. Run the investigation again.")
            conn.execute(
                "UPDATE tickets SET diagnosis=%s,updated_at=%s WHERE id=%s AND organization_id=%s",
                (json.dumps(result, ensure_ascii=False, allow_nan=False), now(), ticket_id, org),
            )
            fixes.record_citations(conn, org, ticket_id, result)
            _audit(
                conn, user, "ticket.analyzed", "ticket", ticket_id,
                "Insufficient evidence" if result["abstained"] else "Evidence-backed diagnosis",
            )
        return result

    @api.get("/tickets/{ticket_id}/history")
    def ticket_history(ticket_id: str, user: Reader):
        with db.connect() as conn:
            return intelligence.history(conn, _ticket_row(conn, user["organization_id"], ticket_id))

    @api.post("/tickets/{ticket_id}/timeline", status_code=201)
    def add_event(ticket_id: str, payload: IncidentEvent, user: Writer):
        with db.connect(write=True) as conn:
            _ticket_row(conn, user["organization_id"], ticket_id)
            if payload.occurred_at > datetime.now(timezone.utc) + timedelta(minutes=1):
                raise HTTPException(422, "Record an event that already happened.")
            conn.execute(
                """INSERT INTO incident_events(id,ticket_id,category,detail,occurred_at,actor)
                   VALUES(%s,%s,%s,%s,%s,%s)""",
                (new_id(), ticket_id, payload.category, payload.detail,
                 payload.occurred_at.astimezone(timezone.utc).isoformat(timespec="microseconds"), user["name"]),
            )
            _audit(conn, user, "timeline.recorded", "timeline", ticket_id, payload.category)
        return {"saved": True}

    @api.post("/tickets/{ticket_id}/attempt")
    def record_attempt(ticket_id: str, payload: Attempt, user: Writer):
        with db.connect(write=True) as conn:
            row = _ticket_row(conn, user["organization_id"], ticket_id)
            result = json.loads(row["diagnosis"] or "{}")
            if (result.get("abstained", True) or result.get("stale") or not result.get("steps")
                    or result["citations"][0]["id"] != payload.document_id):
                raise HTTPException(409, "Run an investigation and select the current recommended source.")
            conn.execute(
                """INSERT INTO attempts(ticket_id,document_id,worked,minutes,first_contact,environment,recorded_at)
                   VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(ticket_id,document_id) DO UPDATE SET
                   worked=excluded.worked, minutes=excluded.minutes, first_contact=excluded.first_contact,
                   environment=excluded.environment,recorded_at=excluded.recorded_at""",
                (ticket_id, payload.document_id, payload.worked, payload.minutes,
                 payload.worked and payload.first_contact, payload.environment, now()),
            )
            _audit(conn, user, "ticket.outcome_recorded", "ticket", ticket_id,
                   ("Worked" if payload.worked else "Failed") + f" in {payload.minutes} min")
        return {"saved": True}

    @api.post("/tickets/{ticket_id}/feedback")
    def add_feedback(ticket_id: str, payload: Feedback, user: Writer):
        org = user["organization_id"]
        timestamp = now()
        with db.connect(write=True) as conn:
            row = _ticket_row(conn, org, ticket_id)
            if not row["diagnosis"]:
                raise HTTPException(409, "Run an investigation before rating its result.")
            conn.execute(
                """INSERT INTO feedback(id,ticket_id,user_id,rating,comment,created_at) VALUES(%s,%s,%s,%s,%s,%s)
                   ON CONFLICT(ticket_id,user_id) DO UPDATE SET rating=excluded.rating,
                       comment=excluded.comment,created_at=excluded.created_at""",
                (new_id(), ticket_id, user["id"], payload.rating, payload.comment, timestamp),
            )
            _audit(conn, user, "ticket.feedback_recorded", "ticket", ticket_id, payload.rating)
        return {"rating": payload.rating, "comment": payload.comment, "created_at": timestamp}

    @api.get("/documents")
    def list_documents(
        user: Reader,
        kind: str | None = None,
        q: Annotated[str | None, Query(max_length=160)] = None,
        summary: bool = False,
    ):
        # The list UI requests metadata only, then fetches a single authorized document on demand.
        projection = "id,title,source,kind,created_at,updated_at" if summary else "*"
        filters = ["organization_id=%s"]
        args = [user["organization_id"]]
        if kind:
            filters.append("kind=%s")
            args.append(kind)
        if q and q.strip():
            filters.append("(strpos(lower(title),lower(%s))>0 OR strpos(lower(source),lower(%s))>0)")
            args.extend([q.strip(), q.strip()])
        with db.connect() as conn:
            rows = conn.execute(
                f"SELECT {projection} FROM documents WHERE {' AND '.join(filters)} ORDER BY created_at DESC,id",
                args,
            ).fetchall()
            return [_doc_data(row) for row in rows]

    @api.post("/documents", status_code=201)
    def create_document(payload: NewDocument, user: Writer):
        with db.connect(write=True) as conn:
            return insert_document(conn, payload, user)

    def insert_document(conn, payload, user):
        doc_id, org, timestamp = new_id(), user["organization_id"], now()
        if conn.execute("SELECT count(*) FROM documents WHERE organization_id=%s", (org,)).fetchone()["count"] >= MAX_DOCS:
            raise HTTPException(409, "This workspace has reached its 250-document limit.")
        conn.execute(
            """INSERT INTO documents(id,organization_id,title,content,source,kind,created_at,updated_at)
               VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
            (doc_id, org, payload.title, payload.content, payload.source, payload.kind, timestamp, timestamp),
        )
        index_document(conn, doc_id, payload.title, payload.content)
        _audit(conn, user, "document.created", "document", doc_id, payload.title)
        return _doc_data(conn.execute("SELECT * FROM documents WHERE id=%s AND organization_id=%s", (doc_id, org)).fetchone())

    @api.get("/documents/{doc_id}")
    def get_document(doc_id: str, user: Reader):
        with db.connect() as conn:
            row = conn.execute(
                """SELECT d.*,v.ticket_id AS origin_ticket,u.name AS verified_by
                   FROM documents d LEFT JOIN verified_fixes v ON v.document_id=d.id
                   LEFT JOIN users u ON u.id=v.published_by WHERE d.id=%s AND d.organization_id=%s""",
                (doc_id, user["organization_id"]),
            ).fetchone()
        if row is None:
            raise HTTPException(404, "Document not found.")
        return _doc_data(row)

    @api.put("/documents/{doc_id}")
    def replace_document(doc_id: str, payload: NewDocument, user: Writer):
        org = user["organization_id"]
        with db.connect(write=True) as conn:
            if conn.execute(
                """SELECT 1 FROM verified_fixes v JOIN documents d ON d.id=v.document_id
                   WHERE d.organization_id=%s AND d.id=%s""", (org, doc_id),
            ).fetchone():
                raise HTTPException(409, "Delete the published fix and verify a replacement on its original ticket.")
            changed = conn.execute(
                """UPDATE documents SET title=%s,content=%s,source=%s,kind=%s,updated_at=%s
                   WHERE id=%s AND organization_id=%s""",
                (payload.title, payload.content, payload.source, payload.kind, now(), doc_id, org),
            ).rowcount
            if not changed:
                raise HTTPException(404, "Document not found.")
            conn.execute("DELETE FROM attempts WHERE document_id=%s", (doc_id,))
            index_document(conn, doc_id, payload.title, payload.content)
            _clear_stale_diagnoses(conn, org)
            _audit(conn, user, "document.updated", "document", doc_id)
            return _doc_data(conn.execute("SELECT * FROM documents WHERE id=%s AND organization_id=%s", (doc_id, org)).fetchone())

    @api.delete("/documents/{doc_id}", status_code=204)
    def delete_document(doc_id: str, user: Writer):
        org = user["organization_id"]
        with db.connect(write=True) as conn:
            changed = conn.execute("DELETE FROM documents WHERE id=%s AND organization_id=%s", (doc_id, org)).rowcount
            if not changed:
                raise HTTPException(404, "Document not found.")
            _clear_stale_diagnoses(conn, org)
            _audit(conn, user, "document.deleted", "document", doc_id)
        return None

    @api.post("/search")
    def search(payload: Search, user: Reader):
        org = user["organization_id"]
        _limit(db, "search-user", user["id"], 90, 60)
        with db.connect() as conn:
            documents = candidates(conn, org, payload.query)
        return _safe_diagnosis(rag.retrieve_and_answer(payload.query, documents), documents)

    def _read_audit(conn, org, limit, offset, ticket_id=None):
        sql = """SELECT a.id,u.name AS actor,a.action,a.entity_type,a.entity_id,a.detail,a.created_at
                 FROM audit_events a JOIN users u ON a.actor_user_id=u.id WHERE a.organization_id=%s"""
        values = [org]
        if ticket_id is not None:
            sql += " AND a.entity_type='ticket' AND a.entity_id=%s"
            values.append(ticket_id)
        return [dict(row) for row in conn.execute(
            sql + " ORDER BY a.created_at DESC,a.id LIMIT %s OFFSET %s", (*values, limit, offset),
        )]

    @api.get("/audit")
    def audit(
        user: Reader,
        limit: Annotated[int, Query(ge=1, le=200)] = 100,
        offset: Annotated[int, Query(ge=0)] = 0,
    ):
        with db.connect() as conn:
            return _read_audit(conn, user["organization_id"], limit, offset)

    @api.get("/notifications")
    def notifications(user: Reader):
        with db.connect() as conn:
            return reports.alerts(conn, user["organization_id"])

    @api.get("/intelligence")
    def intelligence_report(user: Reader):
        with db.connect() as conn:
            return reports.report(conn, user["organization_id"])

    @api.put("/workspace/rules")
    def save_rules(payload: Rules, user: Admin):
        org = user["organization_id"]
        if any(a == b for a, b in payload.dependencies):
            raise HTTPException(422, "A service cannot depend on itself.")
        if any(not (r.assign_to or r.escalate or r.notify) for r in payload.workflows):
            raise HTTPException(422, "Choose at least one action per rule.")
        if bool(payload.match) != bool(payload.assign_to or payload.escalate):
            raise HTTPException(422, "Provide both a match phrase and an action, or clear both to disable routing.")
        with db.connect(write=True) as conn:
            conn.execute(
                """INSERT INTO workspace_rules VALUES (%s,%s::jsonb)
                   ON CONFLICT(organization_id) DO UPDATE SET settings=excluded.settings""",
                (org, payload.model_dump_json()),
            )
            _audit(conn, user, "workspace.rules_changed", "workspace", org)
        return payload

    @api.get("/dashboard")
    def dashboard(user: Reader):
        org = user["organization_id"]
        with db.connect() as conn:
            status_counts = {row["status"]: row["count"] for row in conn.execute(
                "SELECT status,count(*) FROM tickets WHERE organization_id=%s GROUP BY status", (org,),
            )}
            severity_counts = {row["severity"]: row["count"] for row in conn.execute(
                "SELECT severity,count(*) FROM tickets WHERE organization_id=%s GROUP BY severity", (org,),
            )}
            documents = conn.execute("SELECT count(*) FROM documents WHERE organization_id=%s", (org,)).fetchone()["count"]
            analyzed = conn.execute(
                "SELECT count(*) FROM tickets WHERE organization_id=%s AND diagnosis IS NOT NULL", (org,),
            ).fetchone()["count"]
            knowledge = fixes.summary(conn, org)
            current_time = datetime.now(timezone.utc)
            recent_window = (current_time - timedelta(days=35)).isoformat(timespec="microseconds")
            window = conn.execute(
                """SELECT id,title,description,status,created_at FROM tickets
                   WHERE organization_id=%s AND created_at >= %s""", (org, recent_window),
            ).fetchall()
            surges = [g["key"] for g in intelligence.recurrence(window, current_time) if g["surge"]]
            next_ticket = conn.execute(
                """SELECT id, title, severity, status, assignee FROM tickets
                   WHERE organization_id=%s AND status IN ('open', 'in_progress')
                   ORDER BY CASE severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1
                            WHEN 'medium' THEN 2 ELSE 3 END, created_at, id LIMIT 1""",
                (org,),
            ).fetchone()
            recent = conn.execute(
                "SELECT * FROM tickets WHERE organization_id=%s ORDER BY updated_at DESC,id LIMIT 8", (org,),
            ).fetchall()
            ratings = {row["rating"]: row["count"] for row in conn.execute(
                """SELECT f.rating,count(*) FROM feedback f JOIN tickets t ON f.ticket_id=t.id
                   WHERE t.organization_id=%s GROUP BY f.rating""", (org,),
            )}
        return {
            "total": sum(status_counts.values()),
            **{status: status_counts.get(status, 0) for status in DASHBOARD_STATUSES},
            "documents": documents, "analyzed": analyzed,
            "by_severity": {level: severity_counts.get(level, 0) for level in ("low", "medium", "high", "critical")},
            "next_ticket": next_ticket, "fixes": knowledge, "surges": surges,
            "recent_tickets": [_ticket_data(row) for row in recent],
            "feedback": {rating: ratings.get(rating, 0) for rating in ("helpful", "not_helpful")},
        }

    app.include_router(api)

    @app.api_route("/api/{unmatched:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def missing_api(unmatched: str):
        raise HTTPException(404, "API route not found.")

    static_dir = Path(os.getenv(
        "RESOLVE_STATIC_DIR", str(Path(__file__).resolve().parents[1] / "frontend" / "dist"),
    )).expanduser().resolve()
    if (static_dir / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")

    @app.get("/{asset:path}", include_in_schema=False)
    def web(asset: str):
        if (static_dir / "index.html").is_file():
            candidate = (static_dir / asset).resolve()
            if candidate.is_relative_to(static_dir) and candidate.is_file():
                return FileResponse(candidate, headers={"Cache-Control": "no-cache"})
            if not Path(asset).suffix:
                return FileResponse(static_dir / "index.html", headers={"Cache-Control": "no-cache"})
            raise HTTPException(404, "Not found.")
        if not asset:
            return PlainTextResponse("Resolve API is running. Open the frontend dev server or build frontend/dist.")
        raise HTTPException(404, "Not found.")

    return app


app = create_app()
