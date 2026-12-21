# ARCHITECTURE.md

## Üst Seviye
```text
[Browser UI]
  / (studio)  /editor  /assets
      |            |        \
      +------------+---------+--> FastAPI (/opt/proforge/api)
                                      |
                                      +--> SQLite: /opt/proforge/database/proforge.db
                                      +--> Scene JSON: /opt/proforge/storage/scenes/
                                      +--> Asset files: /opt/proforge/storage/assets/<project>/
                                      +--> Plugin registry: /opt/proforge/config/plugins.json

[Worker process] workers/job_worker.py
      |
      +--> polls SQLite jobs (queued -> running -> completed/failed)
      +--> system_check / render_test(ffmpeg, ffprobe)
      +--> writes output: /opt/proforge/storage/jobs/<job_id>/
```

## Bileşenler

### 1) API (`api/`)
- `main.py`: app factory/lifespan, DB connect/init, health/system/plugins/projects/dashboard, static mount, router include.
- `job_queue.py`: job create/get/cancel/retry; queue limit 50; allowed kinds `system_check|render_test`.
- `scenes.py`: project varlığını doğrular; scene JSON 5 MB limit; atomik yazım (temp + fsync + replace).
- `assets.py`: GLB header/chunk/metadata doğrulama; URI/external buffer reddi; complexity limitleri; SHA-256 dedupe; dosya+metadata yazımı.

### 2) Veri Katmanı
- SQLite tabloları: `projects`, `jobs` (FK, status/created_at index).
- Job state: `queued -> running -> completed|failed|cancelled`; retry sadece failed/cancelled için yeni job.
- Scene: proje başına tek JSON dosyası.
- Asset: proje klasörü altında `<uuid>.glb` + `<uuid>.json`.

### 3) Worker (`workers/job_worker.py`)
- `queue/worker.lock` ile tek instance (`fcntl`).
- Başlangıçta `running` job'ları interrupted/failed olarak işaretler.
- Kaynak uygunluğu: RAM < %80, available >= 1GB, disk free >= 8GB.
- Handler'lar:
  - `system_check`: psutil + ffmpeg varlığı.
  - `render_test`: ffmpeg ile 5sn test videosu, ffprobe metadata.

### 4) Kaynak/Çalıştırma Güvenliği
- `core/resource_guard.py`: `/proc/meminfo`, disk, load avg; heavy job izin raporu.
- `tools/run-safe`: flock + resource_guard + `systemd-run` (`CPUQuota=200%`, `MemoryMax=2000M`, `TasksMax=256`, timeout).
- `config/resources.json`: hedef limitler (CPU 2, RAM 2400MB, disk min 8GB, max heavy job 1).

### 5) Plugin Sistemi
- `core/plugin_manager.py`: `repositories/` altındaki bilinen pluginleri tarar, git commit/source üretir, `config/plugins.json` yazar.
- `adapters/plugin_status.py`: npm paket manifestleri ve ffmpeg ile installed/runtime_verified durumunu günceller.
- Kayıt modeli: downloaded/installed/runtime_verified/gpu_recommended/external_application alanları.

### 6) Frontend
- Studio (`frontend/index.html|studio.js|studio.css`): dashboard verisi, proje/job formları, plugin listesi.
- Editor (`frontend/editor/*`): Babylon sahne, obje manipülasyonu, scene serialize/load, GLB export/import, graphics/material paneli, history.
- Asset Studio (`frontend/assets/*`): GLB upload/preview/inspect, editöre yönlendirme.
- Vendor Babylon dosyaları `frontend/vendor/` altında servis edilir.

## 7) Güvenlik (v0.6.0)
- `config/security.json`: `auth_enabled`, rate-limit ayarları, roller ve token hash listesi.
- Auth açıkken API izinleri rol bazlı kontrol edilir; kapalıyken local uyumluluk korunur.
- Tokenlar `Authorization: Bearer` veya `X-ProForge-Token` ile gönderilir; frontend localStorage (`proforge_token`) kullanır.
- Global rate-limit + temel security headers middleware aktiftir.
- Audit log: `logs/security-audit.log` (best-effort).

## Güven Sınırları / Notlar
- Auth yok; CORS varsayılan; local-network/controlled host beklentisi.
- Worker API'den ayrı süreçtir; API job üretir, worker icra eder.
- `tools/status.sh` systemd `proforge.slice` ve araç versiyonlarını raporlar; servis birimi kodu repoda yok.
- Boş modül dizinleri gelecekteki genişleme alanıdır; runtime mimarisine bağlı değildir.
