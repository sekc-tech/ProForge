import json
import sqlite3
import shutil
import uuid
import psutil

from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager, asynccontextmanager
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

ROOT = Path("/opt/proforge")
DB = ROOT / "database/proforge.db"

def now():
    return datetime.now(timezone.utc).isoformat()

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
    with connect() as db:
        db.execute("PRAGMA journal_mode=WAL")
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

@asynccontextmanager
async def lifespan(app):
    initialize()
    yield

app = FastAPI(
    title="ProForge AI Game Studio",
    version="0.5.2",
    lifespan=lifespan
)

class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=5000)
    engine: str = "babylon"

@app.get("/api/health")
def health():
    with connect() as db:
        db.execute("SELECT 1")
    return {
        "status": "online",
        "version": "0.5.2",
        "database": "connected"
    }

@app.get("/api/system")
def system():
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

@app.get("/api/plugins")
def plugins():
    path = ROOT / "config/plugins.json"
    if not path.exists():
        raise HTTPException(503, "Plugin registry missing")
    return json.loads(path.read_text())

@app.get("/api/projects")
def projects():
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM projects ORDER BY created_at DESC"
        ).fetchall()
    return [dict(row) for row in rows]

@app.post("/api/projects", status_code=201)
def create_project(data: ProjectCreate):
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
def jobs():
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT 100"
        ).fetchall()
    return [dict(row) for row in rows]

@app.get("/api/dashboard")
def dashboard():
    with connect() as db:
        project_count = db.execute(
            "SELECT COUNT(*) FROM projects"
        ).fetchone()[0]

        job_counts = db.execute("""
            SELECT status, COUNT(*) AS total
            FROM jobs GROUP BY status
        """).fetchall()

    registry = plugins()

    return {
        "system": system(),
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
def engine_status():
    registry = plugins()

    return {
        "engine": "ProForge Integration Engine",
        "version": "0.5.2",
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
