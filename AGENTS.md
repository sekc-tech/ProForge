# AGENTS.md

## Proje
- Ad: ProForge AI Game Studio
- Kök: `/opt/proforge`
- Tür: FastAPI + SQLite + vanilla JS frontend + Babylon.js editör
- Çalışma kuralı: Çalışan kodları bozma; değişiklikleri mevcut mimariye uydur.

## Gerçek Çalışma Akışı
- API: `api/main.py` (FastAPI, lifespan içinde DB init, statik frontend mount).
- Job API: `api/job_queue.py` (`system_check`, `render_test`).
- Scene API: `api/scenes.py` (proje bazlı JSON scene, atomik yazım).
- Asset API: `api/assets.py` (GLB upload/inspect/store, 30 MB, proje limiti 100).
- Worker: `workers/job_worker.py` (SQLite kuyruk, `flock` lock, kaynak kontrolü, ffmpeg render testi).
- Kaynak koruması: `core/resource_guard.py`, `tools/run-safe`.
- Plugin envanteri: `core/plugin_manager.py` -> `config/plugins.json`; runtime doğrulama: `adapters/plugin_status.py`.
- Frontend: `frontend/index.html` (dashboard), `frontend/editor/*` (3D editor), `frontend/assets/*` (asset studio).

## Komutlar / Kontroller
- Durum: `bash /opt/proforge/tools/status.sh`
- Kaynak guard: `python3 /opt/proforge/core/resource_guard.py`
- Plugin tarama: `python3 /opt/proforge/core/plugin_manager.py`
- Plugin runtime doğrulama: `python3 /opt/proforge/adapters/plugin_status.py`
- JS engine testi: `cd /opt/proforge/runtime/javascript && node test-engine.mjs`
- GLB test üretimi: `cd /opt/proforge/runtime/javascript && node test-asset.mjs`

## Kod Kuralları (mevcut koddan)
- Python: standart kütüphane + FastAPI/Pydantic/psutil; kısa fonksiyonlar, doğrudan SQLite sorguları.
- DB: `/opt/proforge/database/proforge.db`, `PRAGMA foreign_keys=ON`, WAL modu init'te.
- Dosya yazımı: kritik JSON/scene/registry için temp file + fsync + replace paterni.
- Frontend: framework yok; vanilla JS, `fetch('/api/...')`, DOM API.
- Yorum ekleme yok (mevcut stil). Kullanıcı istemedikçe emoji yok.

## Güvenlik / Sınırlar
- Sırları loglama/commit etmeme.
- Ağır işleri `tools/run-safe` ile sınırla; worker CPU/RAM/disk kontrolü yapar.
- Asset sadece `.glb`; harici/URI gömülü GLB buffer/image reddedilir.
- Scene boyutu max 5 MB; asset max 30 MB; kuyruk max 50 queued/running.
- Boş dizinler (ai/engine/multiplayer/render/studio/models/services/security/monitoring/tests/plugins/projects) iskelet; gerçek davranış varsayma.

## Değişiklik Öncesi Hızlı Kontrol
- İlgili endpointi ve frontend çağrısını birlikte oku.
- DB şema varsayımı yapma; `api/main.py` ve canlı şemayı kontrol et.
- Yeni bağımlılık ekleme; önce mevcut runtime'ı (`.venv`, `runtime/javascript`) kullan.
