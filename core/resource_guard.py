import shutil
import os
import json
import sys

ROOT = os.environ.get("PROFORGE_ROOT", "/opt/proforge")

def memory_info():
    values = {}
    with open("/proc/meminfo") as f:
        for line in f:
            key, value = line.split(":", 1)
            values[key] = int(value.split()[0]) * 1024
    return values

mem = memory_info()
disk = shutil.disk_usage(ROOT)

total_ram = mem["MemTotal"]
available_ram = mem["MemAvailable"]
ram_percent = 100 * (1 - available_ram / total_ram)

free_disk = disk.free / 1024**3
load = os.getloadavg()[0]
cores = os.cpu_count() or 1

reasons = []

if ram_percent >= 80:
    reasons.append("RAM limit exceeded")

if available_ram < 1024**3:
    reasons.append("Less than 1 GB available RAM")

if free_disk < 8:
    reasons.append("Disk protection activated")

if load >= cores * 0.8:
    reasons.append("CPU load too high")

report = {
    "ram_usage_percent": round(ram_percent, 2),
    "available_ram_mb": round(available_ram / 1024**2),
    "free_disk_gb": round(free_disk, 2),
    "cpu_load": load,
    "cpu_cores": cores,
    "heavy_job_allowed": not reasons,
    "blocking_reasons": reasons
}

print(json.dumps(report, indent=2))
sys.exit(1 if reasons else 0)
