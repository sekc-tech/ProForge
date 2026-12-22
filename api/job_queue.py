import uuid
import json

from typing import Literal
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel

router = APIRouter(prefix="/api", tags=["Job Engine"])

def _perm(name: str):
    from api.main import require_permission
    return Depends(require_permission(name))

class JobCreate(BaseModel):
    project_id: str
    kind: Literal["system_check", "render_test"]

@router.post("/jobs", status_code=201)
def create_job(data: JobCreate, user: dict = _perm('jobs:write')):
    from api.main import connect, now, _get_project_or_404

    job_id = str(uuid.uuid4())

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")

        _get_project_or_404(db, data.project_id, user, write=False)

        pending = db.execute("""
            SELECT COUNT(*) FROM jobs
            WHERE status IN ('queued','running')
        """).fetchone()[0]

        if pending >= 50:
            raise HTTPException(429, "Job queue is full")

        db.execute("""
            INSERT INTO jobs
            (id, project_id, kind, status, created_at)
            VALUES (?, ?, ?, 'queued', ?)
        """, (job_id, data.project_id, data.kind, now()))

    return {
        "id": job_id,
        "kind": data.kind,
        "status": "queued"
    }

@router.get("/jobs/{job_id}")
def get_job(job_id: str, user: dict = _perm('jobs:read')):
    from api.main import connect, _get_project_or_404

    with connect() as db:
        row = db.execute(
            "SELECT * FROM jobs WHERE id=?",
            (job_id,)
        ).fetchone()

    if not row:
        raise HTTPException(404, "Job not found")

    result = dict(row)
    _get_project_or_404(db, result["project_id"], user, write=False)

    if result.get("result"):
        try:
            result["result"] = json.loads(result["result"])
        except ValueError:
            pass

    return result

@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, user: dict = _perm('jobs:write')):
    from api.main import connect, now, _get_project_or_404

    with connect() as db:
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Job not found")
        _get_project_or_404(db, row["project_id"], user, write=False)
        cursor = db.execute("""
            UPDATE jobs
            SET status='cancelled', finished_at=?
            WHERE id=? AND status='queued'
        """, (now(), job_id))

        if cursor.rowcount != 1:
            raise HTTPException(
                409, "Only queued jobs can be cancelled"
            )

    return {"id": job_id, "status": "cancelled"}

@router.post("/jobs/{job_id}/retry", status_code=201)
def retry_job(job_id: str, user: dict = _perm('jobs:write')):
    from api.main import connect, _get_project_or_404

    with connect() as db:
        row = db.execute(
            "SELECT * FROM jobs WHERE id=?",
            (job_id,)
        ).fetchone()

    if not row:
        raise HTTPException(404, "Job not found")

    _get_project_or_404(db, row["project_id"], user, write=False)

    if row["status"] not in {"failed", "cancelled"}:
        raise HTTPException(409, "Job cannot be retried")

    return create_job(JobCreate(
        project_id=row["project_id"],
        kind=row["kind"]
    ), user)
