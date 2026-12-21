# CURRENT_STATUS.md

## Özet (kaynak kod incelemesi)
- Tarih: 2026-12-21
- Durum: **Çalışan yerel MVP iskeleti** (API + DB + frontend + worker + sınırlı plugin doğrulaması).
- Ana sürüm göstergesi: `api/main.py` -> `ProForge AI Game Studio v0.5.2`.

## Çalıştığı Doğrulanan Bileşenler
- FastAPI endpointleri mevcut: health/system/dashboard/plugins/projects/jobs/scenes/assets/editor route.
- SQLite şeması aktif: `projects`, `jobs` tabloları mevcut; örnek proje ve tamamlanmış 2 job kaydı var.
- Storage mevcut: scene JSON, asset GLB+metadata, render-test çıktısı (`storage/jobs/.../render.mp4`).
- Worker kodu mevcut: queue claim, resource gate, ffmpeg render_test, ffprobe, interrupted recovery.
- Plugin registry: 33 plugin kaydı; 4 runtime verified (Babylon.js, glTF-Transform, meshoptimizer, FFmpeg), 7 installed.
- Frontend: dashboard + 3D editor + asset studio sayfaları ve JS/CSS/vendor dosyaları mevcut.

## Kısmi / Sınırlı
- Job türleri sadece `system_check` ve `render_test`.
- Proje motor seçimi API'de `babylon|three|unreal` kabul ediyor; editor/asset akışı pratikte Babylon odaklı.
- Pluginlerin büyük çoğunluğu `source_ready` (indirilmiş) ama runtime verified değil.
- `run-safe` ve `status.sh` systemd/slice varsayıyor; birim dosyaları repoda görünmüyor.

## Boş / Uygulanmamış Alanlar
- Boş dizinler: `ai/`, `assets/` (kök), `engine/`, `models/`, `monitoring/`, `multiplayer/`, `plugins/`, `projects/`, `render/`, `security/`, `services/`, `studio/`, `tests/`.
- Kimlik doğrulama, rol/yetki, rate limiting yok.
- Otomatik test suite yok.

## Riskler
- Auth olmadan API dosya yazma/okuma uçları yerel güven sınırına dayanıyor.
- Worker ayrı süreç; servisleşme/monitoring yoksa kuyruk birikebilir.
- Büyük repositories ağacı disk/operasyon yükü oluşturur.

## Kanıt Dosyaları
- API: `api/main.py`, `api/job_queue.py`, `api/scenes.py`, `api/assets.py`
- Worker/guard: `workers/job_worker.py`, `core/resource_guard.py`, `tools/run-safe`, `tools/status.sh`
- Plugin: `core/plugin_manager.py`, `adapters/plugin_status.py`, `config/plugins.json`
- UI: `frontend/index.html`, `frontend/editor/index.html`, `frontend/assets/index.html`
- DB örnek: `database/proforge.db` (1 proje, 2 tamamlanmış job)
