# CHANGELOG.md

## [0.6.0] - 2026-12-21
### Security
- API için opsiyonel token tabanlı kimlik doğrulama + rol/izin kontrolü (`config/security.json`, varsayılan: local uyumluluk için auth kapalı).
- Global rate-limit middleware ve temel güvenlik başlıkları eklendi.
- Frontend API çağrılarına Bearer/X-ProForge-Token header desteği eklendi (localStorage `proforge_token`).

### Stability / Worker
- Worker timeout/hata durumlarında `retry_available` alanı eklendi; KeyboardInterrupt ile temiz çıkış.
- Worker ve core modüllerinde `PROFORGE_ROOT`/`PROFORGE_DB` ortam değişkeni desteği (izole test/operasyon).
- Resource guard disk yolu ortam değişkeniyle yapılandırılabilir hale getirildi.

### Testing / Ops
- İzole regresyon koşucu eklendi: `tests/regression_runner.py` (canlı DB/storage dokunmadan API/worker/GLB/FFmpeg/security smoke).
- Güvenlik durum endpointi: `GET /api/security/status`.
- Versiyon: API/worker `0.6.0`.


Bu dosya repodaki mevcut kod/yedeklerden gözlemlenen durumu özetler; git geçmişi bulunmuyor.

## [0.5.2] - Mevcut çalışma kopyası (2026-12-21 gözlemi)
### Backend
- FastAPI uygulaması `v0.5.2` (`api/main.py`) lifespan ile DB init yapıyor.
- Endpointler: health, system, plugins, projects, jobs, dashboard, engine/status, scenes, assets.
- Job queue: `system_check`, `render_test`; cancel/retry; kuyruk limiti.
- Scene store: proje doğrulama + atomik JSON yazımı (5 MB).
- Asset store: GLB doğrulama, SHA-256 dedupe, complexity limitleri, 30 MB / 100 asset.

### Worker / Runtime
- Tek instance worker (`flock`), interrupted running job recovery.
- Kaynak kontrolü (RAM/disk) ve ffmpeg render testi + ffprobe metadata.
- `resource_guard.py` ve `tools/run-safe` ile ağır iş sınırlama.

### Frontend
- Studio dashboard: proje/job/plugin/sistem panelleri.
- 3D Editor: Babylon sahne, primitive/transform, GLB export, asset import, undo/redo, snap, autosave, graphics panel.
- Asset Studio: GLB upload/preview/inspect/editor'e aktarım.

### Plugin/Repo Envanteri
- `config/plugins.json`: 33 plugin kaydı, 33 indirilmiş, 4 runtime verified, 7 installed.
- Doğrulananlar: Babylon.js, glTF-Transform, meshoptimizer, FFmpeg.

## Yedeklerden görülen önceki snapshotlar
- `backups/main-20261221-172630.py`: erken v0.2.x çekirdek.
- `backups/main-v020-20261221-173355.py`: v0.2.0 snapshot.
- `backups/main-v030-20261221-174135.py`: v0.3.0 snapshot.
- `backups/main-v040-20261221-174413.py`: v0.4.0 snapshot.
- `backups/v051-*`, `v052-*`, `v053-*`, `ui-fix-*`, `material-fix-*`: editor/UI/material iyileştirme yedekleri.

## Not
- Semantik sürümleme resmi olarak uygulanmıyor; sürüm numarası API içinde sabit (`0.5.2`).
