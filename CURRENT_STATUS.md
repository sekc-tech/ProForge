# CURRENT_STATUS.md

## Özet (v0.6.0)
- Tarih: 2026-12-21
- Durum: **Çalışan yerel MVP + güvenlik/izole regresyon katmanı**
- API: `0.6.0` (health doğrulandı)
- Regresyon (izole, canlı DB/storage dokunmadan): `31 PASS / 0 FAIL / 1 SKIP`

## Bu Turda Tamamlananlar
- Auth/RBAC altyapısı (opsiyonel), token kontrolü, rate-limit, security headers.
- Worker stabilizasyonu: timeout/retry metadata, temiz KeyboardInterrupt çıkışı, env-tabanlı izole çalıştırma.
- İzole regresyon koşucu: `tests/regression_runner.py`.
- Frontend token header desteği (localStorage `proforge_token`).

## Kalan Açıklar
- P2: Gerçek tarayıcıda Playwright ile Babylon render doğrulaması (ortamda headless browser yok).
- P2: Auth varsayılanı local uyumluluk için kapalı; production için etkinleştirilmeli.
- P2: Supervisor/systemd hardening ve reverse-proxy/TLS dokümantasyonu.

## Kanıt
- Son koşu: `.regression_run/results.json` (geçici, gitignore)
- Önceki rapor: `TEST_REPORT.md`


## Önceki Durum (v0.5.2 regresyon özeti)
# CURRENT_STATUS.md

## Özet (regresyon sonrası)
- Tarih: 2026-03-11
- Baseline: `40676ab` (dokunulmadı)
- Durum: **Çalışan yerel MVP iskeleti**; izole regresyon büyük ölçüde PASS.
- Canlı servisler: API `127.0.0.1:8090` aktif, worker aktif (değiştirilmedi/durdurulmadı).

## Regresyon (izole /opt/proforge/.regression)
- Toplam: 90 | Başarılı: 88 | Başarısız: 1 | Atlanan: 1
- P0: 0 | P1: 0 | P2: 1
- İzole HTTP API (8092), izole DB/storage, worker fonksiyonları, FFmpeg render, JS runtime/meshoptimizer/gltf-transform gerçek çalıştırıldı.
- Canlı DB/storage değişmedi (önce/sonra snapshot aynı).

## Çalıştığı Doğrulananlar
- FastAPI: health/system/plugins/projects/jobs/dashboard/engine-status + frontend route'ları.
- Proje oluşturma/listeleme; sahne kaydet/yükle (5MB sınırı, atomik yazım davranışı).
- GLB upload/list/download, SHA-256 dedupe, GLB header/chunk/URI/complexity/size kontrolleri.
- Job queue: system_check/render_test, cancel/retry kuralları, worker işleme, interrupted recovery.
- FFmpeg render_test: gerçek mp4 üretimi + ffprobe metadata.
- Babylon.js NullEngine + glTF export/import (test-engine.mjs), meshoptimizer encode/decode, glTF-Transform GLB okuma.
- Resource guard JSON/exit code; frontend JS endpoint sözleşmesi.

## Kalan Açıklar / Riskler
- P2: Auth/rate-limit yok (bilinen).
- Atlanan: Gerçek tarayıcıda Babylon.js render testi (ortamda browser yok).
- Pluginlerin çoğu source_ready; runtime verified sınırlı.

## Kanıt
- Rapor: `/opt/proforge/TEST_REPORT.md`
- İzole koşum artefaktları: `/opt/proforge/.regression/results.json`, `/opt/proforge/.regression/logs/`
- Canlı kanıtlar (önceden): `database/proforge.db`, `storage/` çıktıları.
