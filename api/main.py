import json
import sqlite3
import shutil
import uuid
import os
import time
import hmac
import hashlib
import secrets
from collections import defaultdict, deque

import psutil

from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager, asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

ROOT = Path(os.environ.get("PROFORGE_ROOT", "/opt/proforge"))
DB = Path(os.environ.get("PROFORGE_DB", str(ROOT / "database/proforge.db")))
SECURITY_CONFIG = ROOT / "config/security.json"
APP_VERSION = "0.6.0"

def now():
    return datetime.now(timezone.utc).isoformat()

def _audit(event: str, detail: dict | None = None):
    try:
        log_dir = ROOT / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        entry = {"ts": now(), "event": event, "detail": detail or {}}
        with (log_dir / "security-audit.log").open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass

@contextmanager
def connect():
    db = sqlite3.connect(DB, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def initialize():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=5000")
        db.execute("PRAGMA synchronous=NORMAL")
        db.executescript("""
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            engine TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            started_at TEXT,
            finished_at TEXT,
            result TEXT,
            FOREIGN KEY(project_id) REFERENCES projects(id)
        );

        CREATE INDEX IF NOT EXISTS jobs_status_idx
        ON jobs(status, created_at);
        """)

def _load_security_config():
    default = {
        "auth_enabled": False,
        "rate_limit_enabled": True,
        "rate_limit_window_seconds": 60,
        "rate_limit_max_requests": 300,
        "trust_proxy_headers": False,
        "roles": {
            "admin": ["*"],
            "editor": ["projects:read","projects:write","scenes:read","scenes:write","assets:read","assets:write","jobs:read","jobs:write","system:read","plugins:read"],
            "viewer": ["projects:read","scenes:read","assets:read","jobs:read","system:read","plugins:read"]
        },
        "tokens": []
    }
    if not SECURITY_CONFIG.exists():
        return default
    try:
        data = json.loads(SECURITY_CONFIG.read_text())
        if not isinstance(data, dict):
            return default
        merged = default.copy()
        merged.update({k:v for k,v in data.items() if k in default})
        if not isinstance(merged.get("roles"), dict):
            merged["roles"] = default["roles"]
        if not isinstance(merged.get("tokens"), list):
            merged["tokens"] = []
        return merged
    except Exception:
        return default

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def _security_tokens():
    cfg = _load_security_config()
    tokens = []
    for item in cfg.get("tokens", []):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "token"))
        role = str(item.get("role", "viewer"))
        token_hash = item.get("token_hash")
        plain = item.get("token")
        if not token_hash and isinstance(plain, str) and plain:
            token_hash = _hash_token(plain)
        if isinstance(token_hash, str) and token_hash:
            tokens.append({"name": name, "role": role, "token_hash": token_hash})
    return cfg, tokens

def _client_ip(request: Request) -> str:
    cfg = _load_security_config()
    if cfg.get("trust_proxy_headers"):
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd:
            return fwd.split(",")[0].strip()[:100] or "unknown"
    client = request.client.host if request.client else "unknown"
    return (client or "unknown")[:100]

def ensure_security_config():
    SECURITY_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    if SECURITY_CONFIG.exists():
        return
    default = _load_security_config()
    # write without tokens/secrets; auth disabled by default for local compatibility
    SECURITY_CONFIG.write_text(json.dumps(default, indent=2, ensure_ascii=False) + "\n")

_RATE_BUCKETS = defaultdict(deque)

def _rate_limit_check(request: Request):
    cfg = _load_security_config()
    if not cfg.get("rate_limit_enabled", True):
        return
    try:
        window = max(1, int(cfg.get("rate_limit_window_seconds", 60)))
        limit = max(10, int(cfg.get("rate_limit_max_requests", 300)))
    except Exception:
        window, limit = 60, 300
    now_ts = time.time()
    key = _client_ip(request)
    bucket = _RATE_BUCKETS[key]
    cutoff = now_ts - window
    while bucket and bucket[0] < cutoff:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(429, "Rate limit exceeded")
    bucket.append(now_ts)
    if len(_RATE_BUCKETS) > 5000:
        # prune stale buckets opportunistically
        stale = [k for k, v in _RATE_BUCKETS.items() if not v or v[-1] < cutoff]
        for k in stale[:1000]:
            _RATE_BUCKETS.pop(k, None)

def _extract_token(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    x = request.headers.get("x-proforge-token", "").strip()
    if x:
        return x
    return ""

def _has_permission(role: str, permission: str, roles_cfg: dict) -> bool:
    allowed = roles_cfg.get(role, [])
    if not isinstance(allowed, list):
        return False
    if "*" in allowed or permission in allowed:
        return True
    # allow write to satisfy read? no. allow resource:* not used.
    resource = permission.split(":",1)[0]
    return f"{resource}:*" in allowed

def require_permission(permission: str):
    def dependency(request: Request):
        _rate_limit_check(request)
        cfg, tokens = _security_tokens()
        if not cfg.get("auth_enabled", False):
            return {"name": "anonymous", "role": "admin", "auth_enabled": False}
        provided = _extract_token(request)
        if not provided:
            raise HTTPException(401, "Authentication required")
        provided_hash = _hash_token(provided)
        matched = None
        for item in tokens:
            if hmac.compare_digest(item["token_hash"], provided_hash):
                matched = item
                break
        if not matched:
            raise HTTPException(401, "Invalid token")
        if not _has_permission(matched["role"], permission, cfg.get("roles", {})):
            raise HTTPException(403, "Forbidden")
        return {"name": matched["name"], "role": matched["role"], "auth_enabled": True}
    return dependency

@asynccontextmanager
async def lifespan(app):
    initialize()
    ensure_security_config()
    yield

app = FastAPI(
    title="ProForge AI Game Studio",
    version=APP_VERSION,
    lifespan=lifespan
)

@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    # global rate limit for all requests (including static) when enabled
    try:
        _rate_limit_check(request)
    except HTTPException as e:
        return JSONResponse({"detail": e.detail}, status_code=e.status_code)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    return response

class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=5000)
    engine: str = "babylon"

@app.get("/api/health")
def health(_: dict = Depends(require_permission("system:read"))):
    with connect() as db:
        db.execute("SELECT 1")
    return {
        "status": "online",
        "version": APP_VERSION,
        "database": "connected"
    }

def _system_snapshot():
    ram = psutil.virtual_memory()
    disk = shutil.disk_usage(ROOT)
    return {
        "cpu_cores": psutil.cpu_count(),
        "cpu_percent": psutil.cpu_percent(interval=0.2),
        "ram_total_mb": round(ram.total / 1024**2),
        "ram_available_mb": round(ram.available / 1024**2),
        "ram_percent": ram.percent,
        "disk_free_gb": round(disk.free / 1024**3, 2),
        "disk_total_gb": round(disk.total / 1024**3, 2),
        "swap_percent": psutil.swap_memory().percent
    }

@app.get("/api/system")
def system(_: dict = Depends(require_permission("system:read"))):
    return _system_snapshot()

def _load_plugins_registry():
    path = ROOT / "config/plugins.json"
    if not path.exists():
        raise HTTPException(503, "Plugin registry missing")
    return json.loads(path.read_text())

@app.get("/api/plugins")
def plugins(_: dict = Depends(require_permission("plugins:read"))):
    return _load_plugins_registry()


@app.get("/api/security/status")
def security_status(_: dict = Depends(require_permission("system:read"))):
    cfg = _load_security_config()
    tokens = cfg.get("tokens", [])
    return {
        "auth_enabled": bool(cfg.get("auth_enabled", False)),
        "rate_limit_enabled": bool(cfg.get("rate_limit_enabled", True)),
        "rate_limit_window_seconds": int(cfg.get("rate_limit_window_seconds", 60)),
        "rate_limit_max_requests": int(cfg.get("rate_limit_max_requests", 300)),
        "configured_tokens": len(tokens) if isinstance(tokens, list) else 0,
        "roles": sorted(list((cfg.get("roles") or {}).keys())),
    }

@app.get("/api/projects")
def projects(_: dict = Depends(require_permission("projects:read"))):
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM projects ORDER BY created_at DESC"
        ).fetchall()
    return [dict(row) for row in rows]

@app.post("/api/projects", status_code=201)
def create_project(data: ProjectCreate, _: dict = Depends(require_permission("projects:write"))):
    if data.engine not in {"babylon", "three", "unreal"}:
        raise HTTPException(400, "Unsupported engine")

    project = {
        "id": str(uuid.uuid4()),
        "name": data.name.strip(),
        "description": data.description,
        "engine": data.engine,
        "created_at": now()
    }

    if not project["name"]:
        raise HTTPException(400, "Empty project name")

    with connect() as db:
        db.execute("""
            INSERT INTO projects
            (id,name,description,engine,created_at)
            VALUES (:id,:name,:description,:engine,:created_at)
        """, project)

    return project

@app.get("/api/jobs")
def jobs(_: dict = Depends(require_permission("jobs:read"))):
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT 100"
        ).fetchall()
    return [dict(row) for row in rows]

@app.get("/api/dashboard")
def dashboard(_: dict = Depends(require_permission("system:read"))):
    with connect() as db:
        project_count = db.execute(
            "SELECT COUNT(*) FROM projects"
        ).fetchone()[0]

        job_counts = db.execute("""
            SELECT status, COUNT(*) AS total
            FROM jobs GROUP BY status
        """).fetchall()

    registry = _load_plugins_registry()

    return {
        "system": _system_snapshot(),
        "projects": project_count,
        "plugins_total": registry["total_plugins"],
        "plugins_downloaded": registry["downloaded_plugins"],
        "jobs": {
            row["status"]: row["total"]
            for row in job_counts
        }
    }

from api.job_queue import router as job_router
app.include_router(job_router)


@app.get("/api/engine/status")
def engine_status(_: dict = Depends(require_permission("plugins:read"))):
    registry = _load_plugins_registry()

    return {
        "engine": "ProForge Integration Engine",
        "version": APP_VERSION,
        "total_plugins": registry["total_plugins"],
        "downloaded": registry["downloaded_plugins"],
        "installed": registry.get("installed_plugins", 0),
        "verified": registry.get("verified_plugins", 0),
        "plugins": [
            {
                "name": p["name"],
                "status": p["status"],
                "version": p.get("runtime_version"),
                "verified": p["runtime_verified"]
            }
            for p in registry["plugins"]
        ]
    }


from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

app.mount(
    "/studio-assets",
    StaticFiles(directory="/opt/proforge/frontend"),
    name="studio-assets"
)

@app.get("/", include_in_schema=False)
def studio_home():
    return FileResponse("/opt/proforge/frontend/index.html")



from api.scenes import router as scenes_router
app.include_router(scenes_router)

@app.get("/editor", include_in_schema=False)
def editor_home():
    return FileResponse(
        "/opt/proforge/frontend/editor/index.html"
    )


from api.assets import router as assets_router
app.include_router(assets_router)

@app.get("/assets", include_in_schema=False)
def assets_home():
    return FileResponse(
        "/opt/proforge/frontend/assets/index.html"
    )
