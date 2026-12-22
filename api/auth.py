import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from api.main import connect, now, _load_security_config, _audit, _client_ip, ROOT

router = APIRouter(prefix="/api/auth", tags=["Auth"])

SESSION_COOKIE = "proforge_session"
CSRF_COOKIE = "proforge_csrf"
SESSION_HOURS = int(os.environ.get("PROFORGE_SESSION_HOURS", "12"))
PBKDF_ITERATIONS = 200_000
LOGIN_WINDOW_SECONDS = 300
LOGIN_MAX_ATTEMPTS = 10
_login_failures = {}


def _pbkdf2_hash(password: str, salt: bytes | None = None) -> str:
    if salt is None:
        salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF_ITERATIONS)
    return "pbkdf2_sha256$%d$%s$%s" % (PBKDF_ITERATIONS, salt.hex(), dk.hex())


def _verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, iters_s, salt_hex, hash_hex = encoded.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iters = int(iters_s)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except Exception:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
    return hmac.compare_digest(dk, expected)


def _hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _clean_failures():
    cutoff = time.time() - LOGIN_WINDOW_SECONDS
    stale = [k for k, v in _login_failures.items() if v["reset"] < cutoff]
    for k in stale:
        _login_failures.pop(k, None)


def _record_failure(key: str):
    _clean_failures()
    item = _login_failures.get(key)
    now_ts = time.time()
    if not item or item["reset"] < now_ts - LOGIN_WINDOW_SECONDS:
        _login_failures[key] = {"count": 1, "reset": now_ts}
        return
    item["count"] += 1


def _clear_failures(key: str):
    _login_failures.pop(key, None)


def _check_bruteforce(key: str):
    _clean_failures()
    item = _login_failures.get(key)
    if not item:
        return
    if item["count"] >= LOGIN_MAX_ATTEMPTS and item["reset"] >= time.time() - LOGIN_WINDOW_SECONDS:
        raise HTTPException(429, "Too many login attempts. Try again later.")


def _auth_enabled() -> bool:
    return bool(_load_security_config().get("auth_enabled", False))


def _secure_cookie(request: Request) -> bool:
    if request.url.scheme == "https":
        return True
    xf = (request.headers.get("x-forwarded-proto") or "").lower()
    return xf == "https"


def _set_session_cookie(response: Response, request: Request, token: str, csrf_token: str):
    secure = _secure_cookie(request)
    max_age = SESSION_HOURS * 3600
    response.set_cookie(SESSION_COOKIE, token, max_age=max_age, httponly=True, samesite="lax", secure=secure, path="/")
    response.set_cookie(CSRF_COOKIE, csrf_token, max_age=max_age, httponly=False, samesite="lax", secure=secure, path="/")


def _clear_session_cookie(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def _get_session(token: str):
    if not token:
        return None
    token_hash = _hash_secret(token)
    with connect() as db:
        row = db.execute(
            """
            SELECT s.id as session_id, s.expires_at, s.csrf_token, u.id as user_id, u.username, u.role, u.is_active
            FROM sessions s JOIN users u ON u.id=s.user_id
            WHERE s.token_hash=? 
            """,
            (token_hash,),
        ).fetchone()
    if not row:
        return None
    session = dict(row)
    if not session.get("is_active"):
        return None
    try:
        exp = datetime.fromisoformat(session["expires_at"])
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
    except Exception:
        return None
    if exp <= datetime.now(timezone.utc):
        return None
    return session


def get_current_user(request: Request):
    token = request.cookies.get(SESSION_COOKIE, "")
    session = _get_session(token)
    if not session:
        return None
    return {
        "id": session["user_id"],
        "username": session["username"],
        "role": session["role"],
        "auth_type": "session",
        "csrf_token": session.get("csrf_token"),
    }


def require_csrf(request: Request, user: dict | None):
    if not user or user.get("auth_type") != "session":
        return
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    header = request.headers.get("x-csrf-token", "")
    cookie = request.cookies.get(CSRF_COOKIE, "")
    expected = user.get("csrf_token") or ""
    if not header or not cookie or not expected:
        raise HTTPException(403, "CSRF token required")
    if not (hmac.compare_digest(header, expected) and hmac.compare_digest(cookie, expected)):
        raise HTTPException(403, "Invalid CSRF token")


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


def _validate_username(username: str) -> str:
    username = username.strip()
    allowed = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-"
    if not username or any(c not in allowed for c in username):
        raise HTTPException(400, "Invalid username")
    return username


def _user_count():
    with connect() as db:
        row = db.execute("SELECT COUNT(*) as c FROM users").fetchone()
        return int(row["c"] if row else 0)


@router.get("/status")
def auth_status(request: Request):
    cfg = _load_security_config()
    user = get_current_user(request)
    with connect() as db:
        users = db.execute("SELECT COUNT(*) as c FROM users").fetchone()["c"]
        admins = db.execute("SELECT COUNT(*) as c FROM users WHERE role='admin'").fetchone()["c"]
    return {
        "auth_enabled": bool(cfg.get("auth_enabled", False)),
        "authenticated": bool(user),
        "user": {"id": user["id"], "username": user["username"], "role": user["role"]} if user else None,
        "bootstrap_required": users == 0,
        "has_admin": admins > 0,
        "session_cookie": SESSION_COOKIE,
    }


@router.post("/bootstrap", status_code=201)
def bootstrap_admin(data: RegisterRequest, request: Request, response: Response):
    username = _validate_username(data.username)
    if len(data.password) < 8:
        raise HTTPException(400, "Password too short")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT COUNT(*) as c FROM users").fetchone()
        count = int(row["c"] if row else 0)
        if count > 0:
            raise HTTPException(409, "Bootstrap already completed")
        admin_exists = db.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone()
        if admin_exists:
            raise HTTPException(409, "Bootstrap already completed")
        user_id = secrets.token_hex(16)
        pw_hash = _pbkdf2_hash(data.password)
        db.execute(
            "INSERT INTO users (id,username,password_hash,role,is_active,created_at) VALUES (?,?,?,?,1,?)",
            (user_id, username, pw_hash, "admin", now()),
        )
        # claim orphan projects for first admin
        db.execute("UPDATE projects SET owner_id=? WHERE owner_id IS NULL OR owner_id=''", (user_id,))
        token = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(24)
        expires = (datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)).isoformat()
        db.execute(
            "INSERT INTO sessions (id,user_id,token_hash,csrf_token,created_at,expires_at,ip,user_agent) VALUES (?,?,?,?,?,?,?,?)",
            (secrets.token_hex(16), user_id, _hash_secret(token), csrf, now(), expires, _client_ip(request), (request.headers.get("user-agent") or "")[:300]),
        )
    _set_session_cookie(response, request, token, csrf)
    _audit("auth.bootstrap_admin", {"username": username, "ip": _client_ip(request)})
    return {"ok": True, "user": {"id": user_id, "username": username, "role": "admin"}}


@router.post("/register", status_code=201)
def register(data: RegisterRequest, request: Request):
    cfg = _load_security_config()
    if not cfg.get("auth_enabled", False):
        # allow registration only for bootstrap path; otherwise keep closed
        if _user_count() == 0:
            raise HTTPException(400, "Use bootstrap endpoint for first admin")
        raise HTTPException(403, "Registration disabled while auth is disabled")
    # when auth enabled, only admin can create users unless no users (bootstrap handled)
    user = get_current_user(request)
    if _user_count() == 0:
        raise HTTPException(400, "Use bootstrap endpoint for first admin")
    if not user or user.get("role") != "admin":
        raise HTTPException(403, "Admin required")
    require_csrf(request, user)
    username = _validate_username(data.username)
    if len(data.password) < 8:
        raise HTTPException(400, "Password too short")
    with connect() as db:
        exists = db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone()
        if exists:
            raise HTTPException(409, "Username already exists")
        user_id = secrets.token_hex(16)
        db.execute(
            "INSERT INTO users (id,username,password_hash,role,is_active,created_at) VALUES (?,?,?,?,1,?)",
            (user_id, username, _pbkdf2_hash(data.password), "viewer", now()),
        )
    _audit("auth.register", {"username": username, "by": user.get("username")})
    return {"ok": True, "user": {"id": user_id, "username": username, "role": "viewer"}}


@router.post("/login")
def login(data: LoginRequest, request: Request, response: Response):
    username = _validate_username(data.username)
    ip = _client_ip(request)
    key = f"{ip}:{username.lower()}"
    _check_bruteforce(key)
    with connect() as db:
        row = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if not row or not row["is_active"] or not _verify_password(data.password, row["password_hash"]):
            _record_failure(key)
            _audit("auth.login_failed", {"username": username, "ip": ip})
            raise HTTPException(401, "Invalid credentials")
        user = dict(row)
        token = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(24)
        expires = (datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)).isoformat()
        db.execute(
            "INSERT INTO sessions (id,user_id,token_hash,csrf_token,created_at,expires_at,ip,user_agent) VALUES (?,?,?,?,?,?,?,?)",
            (secrets.token_hex(16), user["id"], _hash_secret(token), csrf, now(), expires, ip, (request.headers.get("user-agent") or "")[:300]),
        )
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (now(),))
    _clear_failures(key)
    _set_session_cookie(response, request, token, csrf)
    _audit("auth.login", {"username": username, "ip": ip})
    return {"ok": True, "user": {"id": user["id"], "username": user["username"], "role": user["role"]}, "csrf_token": csrf}


@router.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE, "")
    if token:
        with connect() as db:
            db.execute("DELETE FROM sessions WHERE token_hash=?", (_hash_secret(token),))
    _clear_session_cookie(response)
    return {"ok": True}


@router.get("/me")
def me(request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(401, "Not authenticated")
    return {"id": user["id"], "username": user["username"], "role": user["role"]}
