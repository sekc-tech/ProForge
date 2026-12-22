import json
import os
import struct
import uuid
import hashlib
import shutil
from pathlib import Path
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, Depends
from fastapi.responses import FileResponse

from api.scenes import scene_path

router = APIRouter(prefix="/api", tags=["Asset Studio"])

ROOT = Path(os.environ.get("PROFORGE_ROOT", "/opt/proforge")) / "storage/assets"


def _perm(name: str):
    from api.main import require_permission
    return Depends(require_permission(name))

MAX_SIZE = 30 * 1024 * 1024
MAX_ASSETS = 100

def project_folder(project_id, user=None, write=False):
    path = scene_path(project_id, user=user, write=write)
    folder = ROOT / path.stem
    folder.mkdir(parents=True, exist_ok=True)
    return folder

def inspect_glb(data):
    if len(data) < 20:
        raise HTTPException(400, "Invalid GLB")

    magic, version, length = struct.unpack_from("<4sII", data)

    if magic != b"glTF" or version != 2 or length != len(data):
        raise HTTPException(400, "Invalid GLB header")

    chunk_length, chunk_type = struct.unpack_from("<II", data, 12)

    if chunk_type != 0x4E4F534A:
        raise HTTPException(400, "Missing JSON chunk")

    if chunk_length > 4 * 1024 * 1024:
        raise HTTPException(413, "GLB metadata too large")

    if 20 + chunk_length > len(data):
        raise HTTPException(400, "Invalid GLB chunk length")

    try:
        doc = json.loads(data[20:20 + chunk_length])

        if not isinstance(doc, dict):
            raise ValueError()

        accessors = doc.get("accessors", [])
        meshes = doc.get("meshes", [])

        if len(meshes) > 2000 or len(accessors) > 20000:
            raise HTTPException(413, "Model complexity limit")

        for item in doc.get("buffers", []) + doc.get("images", []):
            if item.get("uri"):
                raise HTTPException(
                    400, "External or embedded URI not supported"
                )

        vertices = 0
        triangles = 0

        for mesh in meshes:
            for primitive in mesh.get("primitives", []):
                position = primitive.get("attributes", {}).get("POSITION")

                if position is not None:
                    count = accessors[position]["count"]

                    if not isinstance(count, int) or count < 0:
                        raise ValueError()

                    vertices += count

                    if primitive.get("mode", 4) == 4:
                        indices = primitive.get("indices")
                        triangles += (
                            accessors[indices]["count"] // 3
                            if indices is not None else count // 3
                        )

        if vertices > 2_000_000:
            raise HTTPException(413, "Vertex limit exceeded")

        return {
            "meshes": len(meshes),
            "vertices": vertices,
            "triangles": triangles,
            "materials": len(doc.get("materials", [])),
            "textures": len(doc.get("textures", [])),
            "animations": len(doc.get("animations", []))
        }

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Invalid GLB metadata")

@router.get("/projects/{project_id}/assets")
def list_assets(project_id: str, user: dict = _perm('assets:read')):
    folder = project_folder(project_id, user=user, write=False)

    return [
        json.loads(path.read_text())
        for path in sorted(folder.glob("*.json"))
    ]

@router.post("/projects/{project_id}/assets", status_code=201)
async def upload_asset(
    project_id: str,
    request: Request,
    name: str = "model.glb",
    user: dict = _perm('assets:write')
):
    folder = project_folder(project_id, user=user, write=True)

    if len(list(folder.glob("*.json"))) >= MAX_ASSETS:
        raise HTTPException(409, "Project asset limit reached")

    if shutil.disk_usage(ROOT).free < 8 * 1024**3 + MAX_SIZE:
        raise HTTPException(507, "Disk protection active")

    name = Path(name).name.replace("\x00", "").strip()[:150]
    if not name:
        name = "model.glb"

    if not name.lower().endswith(".glb"):
        raise HTTPException(400, "Only GLB files supported")

    data = bytearray()

    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_SIZE:
            raise HTTPException(413, "Maximum file size: 30 MB")
        data.extend(chunk)

    stats = inspect_glb(data)
    checksum = hashlib.sha256(data).hexdigest()

    for existing in folder.glob("*.json"):
        item = json.loads(existing.read_text())

        if item.get("sha256") == checksum:
            return item

    asset_id = str(uuid.uuid4())

    metadata = {
        "id": asset_id,
        "name": name,
        "size_bytes": len(data),
        "sha256": checksum,
        "format": "glb",
        "created_at": datetime.now(timezone.utc).isoformat(),
        **stats
    }

    model_path = folder / (asset_id + ".glb")
    metadata_path = folder / (asset_id + ".json")

    try:
        model_path.write_bytes(data)
        metadata_path.write_text(json.dumps(metadata, indent=2))
    except Exception:
        model_path.unlink(missing_ok=True)
        metadata_path.unlink(missing_ok=True)
        raise

    return metadata

@router.get("/projects/{project_id}/assets/{asset_id}/file")
def asset_file(project_id: str, asset_id: uuid.UUID, user: dict = _perm('assets:read')):
    folder = project_folder(project_id, user=user, write=False)
    path = folder / (str(asset_id) + ".glb")

    if not path.is_file():
        raise HTTPException(404, "Asset not found")

    return FileResponse(
        path,
        media_type="model/gltf-binary"
    )
