import json
import subprocess
import shutil
import os
from pathlib import Path
import os
from datetime import datetime, timezone

ROOT = Path(os.environ.get("PROFORGE_ROOT", "/opt/proforge"))
REPOS = ROOT / "repositories"

GROUPS = {
    "graphics": [
        "Babylon.js", "react-three-fiber", "lygia",
        "Effekseer", "supersplat"
    ],
    "physics": [
        "JoltPhysics", "recastnavigation"
    ],
    "animation": [
        "theatre", "ozz-animation", "lottie-web"
    ],
    "optimization": [
        "meshoptimizer", "draco", "basis_universal",
        "glTF-Transform", "tracy"
    ],
    "world": [
        "FastNoiseLite", "entt", "flecs"
    ],
    "ai": [
        "ComfyUI", "nerfstudio", "audiocraft",
        "BehaviorTree.CPP"
    ],
    "cinematic": [
        "remotion", "hyperframes", "FFmpeg"
    ],
    "audio": [
        "miniaudio", "steam-audio"
    ],
    "multiplayer": [
        "colyseus"
    ],
    "story": [
        "ink"
    ],
    "external_tools": [
        "unreal-mcp", "mcp-for-blender",
        "krita", "colmap"
    ]
}

GPU_RECOMMENDED = {
    "ComfyUI", "nerfstudio", "audiocraft", "colmap"
}

EXTERNAL = {
    "unreal-mcp", "mcp-for-blender", "krita"
}

def git_info(path, *args):
    result = subprocess.run(
        ["git", "-C", str(path), *args],
        capture_output=True,
        text=True,
        timeout=15
    )
    return result.stdout.strip() if result.returncode == 0 else None

plugins = []

for category, names in GROUPS.items():
    for name in names:
        path = REPOS / name
        downloaded = (path / ".git").is_dir()
        commit = git_info(path, "rev-parse", "HEAD") if downloaded else None

        plugins.append({
            "name": name,
            "category": category,
            "path": str(path),
            "downloaded": downloaded,
            "commit": commit,
            "source": git_info(path, "remote", "get-url", "origin")
                      if downloaded else None,
            "status": "source_ready" if commit else "missing_or_invalid",
            "installed": False,
            "runtime_verified": False,
            "gpu_recommended": name in GPU_RECOMMENDED,
            "external_application": name in EXTERNAL,
            "enabled": False
        })

disk = shutil.disk_usage(ROOT)

report = {
    "project": "ProForge AI Game Studio",
    "version": "0.6.0",
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "total_plugins": len(plugins),
    "downloaded_plugins": sum(p["downloaded"] for p in plugins),
    "valid_git_commits": sum(bool(p["commit"]) for p in plugins),
    "disk_free_gb": round(disk.free / 1024**3, 2),
    "cpu_cores": os.cpu_count(),
    "plugins": plugins
}

target = ROOT / "config/plugins.json"
temporary = target.with_suffix(".tmp")
temporary.write_text(
    json.dumps(report, indent=2),
    encoding="utf-8"
)
temporary.replace(target)

print("=" * 55)
print("PROFORGE PLUGIN MANAGER v0.6.0")
print("=" * 55)

for plugin in plugins:
    print(
        f'{plugin["name"]:24} '
        f'{plugin["category"]:16} '
        f'{plugin["status"]}'
    )

print("=" * 55)
print("TOTAL:", report["total_plugins"])
print("DOWNLOADED:", report["downloaded_plugins"])
print("VALID GIT:", report["valid_git_commits"])
print("FREE DISK:", report["disk_free_gb"], "GB")
print("REGISTRY:", target)
