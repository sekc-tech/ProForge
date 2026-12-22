import json
import time
import shutil
import subprocess
import traceback
import fcntl

from pathlib import Path
import os

import psutil

from api.main import connect, now, initialize

ROOT = Path(os.environ.get("PROFORGE_ROOT", "/opt/proforge"))
STORAGE = ROOT / "storage/jobs"
HEARTBEAT = ROOT / "logs/worker-heartbeat.json"

def write_heartbeat(state, **extra):
    try:
        HEARTBEAT.parent.mkdir(parents=True, exist_ok=True)
        payload = {"ts": now(), "pid": os.getpid(), "state": state}
        payload.update(extra)
        tmp = HEARTBEAT.with_suffix('.tmp')
        tmp.write_text(json.dumps(payload, ensure_ascii=False))
        os.replace(tmp, HEARTBEAT)
    except Exception:
        pass

def resources_available():
    ram = psutil.virtual_memory()
    disk = shutil.disk_usage(ROOT)

    return (
        ram.percent < 80
        and ram.available >= 1024**3
        and disk.free >= 8 * 1024**3
    )

def recover_jobs():
    with connect() as db:
        db.execute("""
            UPDATE jobs
            SET status='failed',
                finished_at=?,
                result=?
            WHERE status='running'
        """, (
            now(),
            json.dumps({
                "error": "Worker interrupted",
                "retry_available": True
            })
        ))

def claim_job():
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")

        row = db.execute("""
            SELECT * FROM jobs
            WHERE status='queued'
            ORDER BY created_at ASC
            LIMIT 1
        """).fetchone()

        if not row:
            return None

        db.execute("""
            UPDATE jobs
            SET status='running', started_at=?
            WHERE id=?
        """, (now(), row["id"]))

        return dict(row)

def system_check(job):
    ram = psutil.virtual_memory()
    disk = shutil.disk_usage(ROOT)

    return {
        "cpu_cores": psutil.cpu_count(),
        "cpu_percent": psutil.cpu_percent(interval=1),
        "ram_percent": ram.percent,
        "ram_available_mb": round(ram.available / 1024**2),
        "disk_free_gb": round(disk.free / 1024**3, 2),
        "ffmpeg_available": Path("/usr/bin/ffmpeg").exists()
    }

def render_test(job):
    folder = STORAGE / job["id"]
    folder.mkdir(parents=True, exist_ok=True)

    output = folder / "render.mp4"

    start = time.monotonic()

    subprocess.run([
        "/usr/bin/ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-f", "lavfi",
        "-i", "testsrc2=size=1280x720:rate=30",
        "-t", "5",
        "-c:v", "libx264",
        "-threads", "2",
        "-preset", "fast",
        str(output)
    ], check=True, timeout=120, capture_output=True)

    probe = subprocess.run([
        "/usr/bin/ffprobe",
        "-v", "error",
        "-show_entries", "format=duration,size",
        "-of", "json",
        str(output)
    ], check=True, timeout=15, capture_output=True, text=True)

    return {
        "output": str(output.relative_to(ROOT)),
        "size_bytes": output.stat().st_size,
        "processing_seconds": round(time.monotonic() - start, 2),
        "metadata": json.loads(probe.stdout)
    }

HANDLERS = {
    "system_check": system_check,
    "render_test": render_test
}

def finish(job_id, status, result):
    with connect() as db:
        db.execute("""
            UPDATE jobs
            SET status=?, finished_at=?, result=?
            WHERE id=?
        """, (status, now(), json.dumps(result), job_id))

def main():
    STORAGE.mkdir(parents=True, exist_ok=True)
    (ROOT / "queue").mkdir(parents=True, exist_ok=True)

    lock = open(ROOT / "queue/worker.lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

    initialize()
    recover_jobs()

    print("PROFORGE WORKER v0.6.1 ONLINE", flush=True)
    write_heartbeat("idle", version="0.6.1")

    while True:
        try:
            if not resources_available():
                write_heartbeat("waiting_resources")
                time.sleep(10)
                continue

            job = claim_job()

            if not job:
                write_heartbeat("idle")
                time.sleep(2)
                continue

            print("RUNNING:", job["id"], job["kind"], flush=True)
            write_heartbeat("running", job_id=job["id"], kind=job["kind"])

            try:
                handler = HANDLERS[job["kind"]]
                result = handler(job)
                finish(job["id"], "completed", result)
                print("COMPLETED:", job["id"], flush=True)
                write_heartbeat("idle", last_job=job["id"], last_status="completed")

            except subprocess.TimeoutExpired as exc:
                finish(job["id"], "failed", {
                    "error": "Job timed out",
                    "type": type(exc).__name__,
                    "retry_available": True
                })
                print("FAILED(timeout):", job["id"], flush=True)
                write_heartbeat("idle", last_job=job["id"], last_status="timeout")
            except Exception as exc:
                finish(job["id"], "failed", {
                    "error": str(exc),
                    "type": type(exc).__name__,
                    "retry_available": True
                })
                print("FAILED:", job["id"], flush=True)
                write_heartbeat("idle", last_job=job["id"], last_status="failed")

        except KeyboardInterrupt:
            write_heartbeat("stopped")
            print("PROFORGE WORKER STOPPED", flush=True)
            return
        except Exception:
            traceback.print_exc()
            write_heartbeat("error")
            time.sleep(5)

if __name__ == "__main__":
    main()
