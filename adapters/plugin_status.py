import json
import subprocess
from pathlib import Path
import os
from datetime import datetime, timezone

ROOT = Path(os.environ.get("PROFORGE_ROOT", "/opt/proforge"))
JS = ROOT / "runtime/javascript"

registry = json.loads(
    (ROOT / "config/plugins.json").read_text()
)

package_map = {
    "Babylon.js": "@babylonjs/core",
    "glTF-Transform": "@gltf-transform/core",
    "meshoptimizer": "meshoptimizer",
    "draco": "draco3dgltf",
    "lottie-web": "lottie-web",
    "FastNoiseLite": "fastnoise-lite"
}

verified = set()

test = subprocess.run(
    ["node", "test-engine.mjs"],
    cwd=JS,
    capture_output=True,
    text=True,
    timeout=90
) if (JS / "test-engine.mjs").exists() else None

if test and test.returncode == 0:
    verified.update({
        "Babylon.js",
        "glTF-Transform",
        "meshoptimizer"
    })
elif test is not None:
    print(test.stderr)

ffmpeg = subprocess.run(
    ["/usr/bin/ffmpeg", "-version"],
    capture_output=True,
    text=True,
    timeout=10
)

if ffmpeg.returncode == 0:
    verified.add("FFmpeg")

for plugin in registry["plugins"]:
    name = plugin["name"]
    package = package_map.get(name)

    installed = False
    version = None

    if package:
        manifest = JS / "node_modules" / package / "package.json"

        if manifest.exists():
            installed = True
            version = json.loads(
                manifest.read_text()
            ).get("version")

    if name == "FFmpeg":
        installed = ffmpeg.returncode == 0
        if installed:
            version = ffmpeg.stdout.splitlines()[0]

    plugin["installed"] = installed
    plugin["runtime_verified"] = name in verified
    plugin["runtime_version"] = version
    plugin["enabled"] = name in verified

    if name in verified:
        plugin["status"] = "runtime_verified"
    elif installed:
        plugin["status"] = "installed_unverified"
    elif plugin["downloaded"]:
        plugin["status"] = "source_ready"
    else:
        plugin["status"] = "missing"

registry["installed_plugins"] = sum(
    p["installed"] for p in registry["plugins"]
)

registry["verified_plugins"] = sum(
    p["runtime_verified"] for p in registry["plugins"]
)

registry["updated_at"] = datetime.now(
    timezone.utc
).isoformat()

target = ROOT / "config/plugins.json"
temporary = target.with_suffix(".tmp")

temporary.write_text(
    json.dumps(registry, indent=2)
)

temporary.replace(target)

for plugin in registry["plugins"]:
    print(
        f'{plugin["name"]:24}',
        plugin["status"]
    )

print("=" * 50)
print("TOTAL:", registry["total_plugins"])
print("INSTALLED:", registry["installed_plugins"])
print("VERIFIED:", registry["verified_plugins"])
