# TEST_REPORT.md

## Kapsam
- Tarih: 2026-12-21
- Tip: Statik kod incelemesi + dosya/DB/konfigürasyon doğrulaması (canlı servis başlatılmadı, çalışan kod değiştirilmedi).
- Not: Bu rapor runtime entegrasyon testi yerine kaynak incelemesine dayanır.

## Çalıştırılan Kontroller
| Kontrol | Komut/Yöntem | Sonuç | Gözlem |
|---|---|---:|---|
| Dosya yapısı | `ls/find` | PASS | API, worker, frontend, config, runtime, tools mevcut. |
| API/worker kodu inceleme | `sed` ile kaynak okuma | PASS | Endpointler, job akışı, scene/asset doğrulamaları tutarlı görünüyor. |
| DB şema/örnek veri | `sqlite3 .tables/.schema/select` | PASS | `projects`, `jobs` var; 1 proje, 2 completed job kayıtlı. |
| Plugin registry | `config/plugins.json` inceleme | PASS | 33 kayıt, 33 downloaded, 7 installed, 4 runtime_verified. |
| Scene/asset/job çıktıları | `storage/` inceleme | PASS | Scene JSON, asset dosyaları, render-test mp4 mevcut. |
| Syntax/derleme | çalıştırılmadı | N/A | Kod değiştirilmedi; derleme/test koşturulmadı. |
| API smoke / worker e2e | çalıştırılmadı | N/A | Servisleri başlatma/yeniden başlatma yapılmadı. |

## Koddan Çıkarılan Davranış Kontrolleri (statik)
- PASS: Job türü kısıtı (`system_check`, `render_test`).
- PASS: Job cancel sadece queued; retry sadece failed/cancelled.
- PASS: Scene boyutu 5 MB, atomik yazım.
- PASS: Asset sadece GLB, 30 MB, proje başına 100, disk koruması, SHA-256 dedupe, GLB header/chunk kontrolü.
- PASS: Worker tek instance lock + interrupted job recovery.
- PASS: Render test ffmpeg/ffprobe kullanıyor, timeout/capture ayarlı.

## Tespit Edilen Boşluklar
- FAIL (kapsam): `tests/` dizini boş; otomatik test yok.
- FAIL (kapsam): Auth/rate-limit yok.
- RISK: `status.sh` systemd slice/servis bekliyor; servis tanımı repoda yok.
- RISK: API/worker ayrı süreç; worker down ise job execution durur.
- RISK: Çoğu plugin source-ready ama runtime doğrulanmamış.

## Önerilen Sonraki Testler (uygulama değiştirmeden)
1. `python3 -m compileall api workers core adapters` (syntax smoke).
2. Uvicorn ile lokal açılış + `GET /api/health`, `/api/dashboard`.
3. Worker çalışırken `system_check` ve `render_test` job e2e.
4. Geçersiz GLB / >30MB / URI içeren GLB reddi doğrulaması.
5. Aynı sahne için eşzamanlı kayıt denemesi (atomik replace beklenir).