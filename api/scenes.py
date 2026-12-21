import json
import os
import tempfile
from uuid import UUID
from pathlib import Path

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field, ConfigDict

router = APIRouter(prefix="/api", tags=["Scene Editor"])

ROOT = Path(os.environ.get("PROFORGE_ROOT", "/opt/proforge")) / "storage/scenes"


def _perm(name: str):
    from api.main import require_permission
    return Depends(require_permission(name))

class SceneData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scene: dict = Field(default_factory=dict)

def scene_path(project_id):
    from api.main import connect

    try:
        project_id = str(UUID(project_id))
    except ValueError:
        raise HTTPException(400, "Invalid project ID")

    with connect() as db:
        project = db.execute(
            "SELECT id FROM projects WHERE id=?",
            (project_id,)
        ).fetchone()

    if not project:
        raise HTTPException(404, "Project not found")

    return ROOT / (project_id + ".json")

@router.get("/projects/{project_id}/scene")
def load_scene(project_id: str, _: dict = _perm('scenes:read')):
    path = scene_path(project_id)

    if not path.exists():
        return {"exists": False, "scene": None}

    return {
        "exists": True,
        "scene": json.loads(path.read_text())
    }

@router.post("/projects/{project_id}/scene")
def save_scene(project_id: str, data: SceneData, _: dict = _perm('scenes:write')):
    ROOT.mkdir(parents=True, exist_ok=True)
    path = scene_path(project_id)

    try:
        encoded = json.dumps(
            data.scene,
            ensure_ascii=False,
            allow_nan=False
        ).encode("utf-8")
    except ValueError:
        raise HTTPException(400, "Invalid scene values")

    if len(encoded) > 5 * 1024 * 1024:
        raise HTTPException(413, "Scene exceeds 5 MB")

    temporary = None

    try:
        with tempfile.NamedTemporaryFile(
            dir=ROOT,
            delete=False
        ) as file:
            temporary = Path(file.name)
            file.write(encoded)
            file.flush()
            os.fsync(file.fileno())

        os.replace(temporary, path)

    finally:
        if temporary and temporary.exists():
            temporary.unlink()

    return {
        "saved": True,
        "size_bytes": len(encoded)
    }
