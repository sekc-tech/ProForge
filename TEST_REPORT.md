# TEST_REPORT.md

## v0.6.0 Regresyon Özeti (2026-12-21)
- Koşucu: `python3 tests/regression_runner.py` (izole `.regression_run/`, canlı DB/storage dokunmaz)
- Sonuç: **31 PASS / 0 FAIL / 1 SKIP** (P0=0, P1=0, P2=0)
- Kapsam: Python/JS syntax, FastAPI health/system/frontend routes, proje/scene/asset/job API, worker system_check+render_test (gerçek FFmpeg mp4), RBAC/hash mantığı, security headers, runtime `test-engine.mjs`.
- SKIP: `BROWSER-001` gerçek tarayıcı render testi (ortamda Playwright/headless browser yok).

---
# TEST_REPORT.md

## Kapsam
- Tarih: 2026-03-11
- Ortam: `/opt/proforge/.regression` (izole kopya + izole DB/storage)
- Canlı servis/DB/storage: **dokunulmadı** (öncesi/sonrası snapshot aynı). Canlı 8090 çalışır durumda bırakıldı.
- API testleri: izole Uvicorn `127.0.0.1:8092` (venv python) ile gerçek HTTP istekleri.
- Worker/DB testleri: izole kopya modülleri + izole SQLite üzerinde gerçek çalıştırma.
- Tarayıcı (gerçek Babylon.js render): **ÇALIŞTIRILAMADI** (ortamda headless/browser yok).

## Özet
- Toplam: **90** | Başarılı: **88** | Başarısız: **1** | Çalıştırılamayan/Atlanan: **1**
- P0: **0** | P1: **0** | P2: **1**

## Ön Kontroller
- `/opt/proforge/.regression` oluşturuldu; tüm testler burada koştu.
- İzole DB: `/opt/proforge/.regression/data/database/proforge.db` (test öncesi temizlendi).
- İzole storage: `/opt/proforge/.regression/data/storage/*`.
- Canlı DB/storage değişmedi doğrulandı (test öncesi/sonrası).

## Sonuç Tablosu (özet)
| ID | Test | Durum | Detay |
|---|---|---:|---|
| PY-SYN-001 | Python syntax (all project .py, excl repos/venv) | PASS | 38 files |
| PY-SYN-002 | compileall api | PASS |  |
| PY-SYN-003 | compileall workers | PASS |  |
| PY-SYN-004 | compileall core | PASS |  |
| PY-SYN-005 | compileall adapters | PASS |  |
| JS-SYN-001 | JS syntax (frontend+runtime, excl vendor) | PASS | 7 files |
| ISO-001 | Live DB/storage unchanged before tests | PASS |  |
| SRV-001 | Isolated server starts on 127.0.0.1:8092 | PASS | health={'status': 'online', 'version': '0.5.2', 'database': 'connected'} |
| API-001 | GET /api/health | PASS | st=200 body={'status': 'online', 'version': '0.5.2', 'database': 'connected'} |
| API-002 | GET /api/system | PASS | st=200 keys=['cpu_cores', 'cpu_percent', 'ram_total_mb', 'ram_available_mb', 'ram_percent', 'disk_free_gb'] |
| API-003 | GET /api/plugins | PASS | st=200 total=33 |
| API-004 | GET /api/projects (empty) | PASS | st=200 body=[] |
| API-005 | GET /api/dashboard | PASS | st=200 projects=0 |
| API-006 | GET /api/engine/status | PASS | st=200 |
| API-007 | GET / (index) | PASS | st=200 ct=text/html; charset=utf-8 len=4451 |
| API-008 | GET /editor (editor) | PASS | st=200 ct=text/html; charset=utf-8 len=6484 |
| API-009 | GET /assets (assets-page) | PASS | st=200 ct=text/html; charset=utf-8 len=1351 |
| API-010 | GET /studio-assets/studio.js | PASS | st=200 len=7740 |
| PRJ-001 | POST /api/projects create | PASS | st=201 id=fc21f05d-e6aa-4b3f-93fd-a7a8622d6f29 |
| PRJ-002 | GET /api/projects lists created | PASS | st=200 count=1 |
| PRJ-003 | Reject unsupported engine | PASS | st=400 body={'detail': 'Unsupported engine'} |
| PRJ-004 | Reject empty name | PASS | st=400 body={'detail': 'Empty project name'} |
| SCN-001 | POST scene save | PASS | st=200 body={'saved': True, 'size_bytes': 354} |
| SCN-002 | GET scene reload + material color persisted | PASS | st=200 color=#ff0000 |
| SCN-003 | Reject extra field (extra=forbid) | PASS | st=422 body={'detail': [{'type': 'extra_forbidden', 'loc': ['body', 'extra'], 'msg': 'Extra inputs are not permitted', 'input': 1}]} |
| SCN-004 | Reject invalid project UUID | PASS | st=400 body={'detail': 'Invalid project ID'} |
| SCN-005 | 404 for unknown project scene | PASS | st=404 body={'detail': 'Project not found'} |
| SCN-006 | Reject scene >5MB | PASS | st=413 body={'detail': 'Scene exceeds 5 MB'} |
| SCN-007 | Reject malformed JSON | PASS | st=422 |
| AST-001 | Upload valid GLB | PASS | st=201 body={'id': '472a272f-1c55-4ca4-8ee7-712d39fa31b6', 'name': 'test.glb', 'size_bytes': 536, 'sha256': '7cfa9a917d88e67812efd9bedfbb575 |
| AST-002 | List assets contains uploaded | PASS | st=200 count=1 |
| AST-003 | Download GLB matches bytes | PASS | st=200 ct=model/gltf-binary len=536 |
| AST-004 | Dedup same SHA256 returns existing | PASS | st=201 id=472a272f-1c55-4ca4-8ee7-712d39fa31b6 |
| AST-005 | Reject non-.glb extension | PASS | st=400 body={'detail': 'Only GLB files supported'} |
| AST-006 | Reject invalid GLB header | PASS | st=400 body={'detail': 'Invalid GLB'} |
| AST-007 | Reject GLB with external URI buffer | PASS | st=400 body={'detail': 'External or embedded URI not supported'} |
| AST-008 | Reject GLB with embedded image URI | PASS | st=400 body={'detail': 'External or embedded URI not supported'} |
| AST-009 | Reject asset >30MB | PASS | st=413 body={'detail': 'Maximum file size: 30 MB'} |
| AST-010 | Reject GLB exceeding mesh complexity | PASS | st=413 body={'detail': 'Model complexity limit'} |
| AST-011 | Asset list 404 unknown project | PASS | st=404 |
| MAT-001 | Material/color/roughness/metallic round-trip | PASS | mat={'color': '#123abc', 'roughness': 0.77, 'metallic': 0.33, 'emissive': '#abcdef', 'opacity': 0.5} |
| JOB-001 | POST /api/jobs system_check queued | PASS | st=201 body={'id': 'b9fcc514-0fc1-4cb1-b178-7756f3423bb2', 'kind': 'system_check', 'status': 'queued'} |
| JOB-002 | GET /api/jobs/{id} | PASS | st=200 body={'id': 'b9fcc514-0fc1-4cb1-b178-7756f3423bb2', 'project_id': 'fc21f05d-e6aa-4b3f-93fd-a7a8622d6f29', 'kind': 'system_check', 'st |
| JOB-003 | Cancel queued job | PASS | st=200 body={'id': 'b9fcc514-0fc1-4cb1-b178-7756f3423bb2', 'status': 'cancelled'} |
| JOB-004 | Cancel non-queued job rejected | PASS | st=409 body={'detail': 'Only queued jobs can be cancelled'} |
| JOB-005 | Retry cancelled job creates new queued job | PASS | st=201 body={'id': 'a4ab3d60-e640-4129-9e12-c5c0bc8daf98', 'kind': 'system_check', 'status': 'queued'} |
| JOB-006 | Reject invalid job kind | PASS | st=422 body={'detail': [{'type': 'literal_error', 'loc': ['body', 'kind'], 'msg': "Input should be 'system_check' or 'render_test'", 'input' |
| JOB-007 | Reject job for unknown project | PASS | st=404 body={'detail': 'Project not found'} |
| JOB-008 | GET unknown job 404 | PASS | st=404 |
| WRK-000 | Worker module uses isolated ROOT | PASS | jw.ROOT=/opt/proforge/.regression/data |
| WRK-001 | Worker executes system_check -> completed | PASS | st=200 status=completed result_keys=['cpu_cores', 'cpu_percent', 'ram_percent', 'ram_available_mb', 'disk_free_gb', 'ffmpeg_available'] |
| WRK-002 | Create render_test job | PASS | st=201 body={'id': '266f0fd8-c166-4d50-8135-726dab7bb76d', 'kind': 'render_test', 'status': 'queued'} |
| WRK-003 | Worker executes render_test -> mp4 produced | PASS | status=completed out=storage/jobs/266f0fd8-c166-4d50-8135-726dab7bb76d/render.mp4 exists=True size=1900992 meta={'format': {'duration': '5.0 |
| WRK-004 | render_test ffprobe duration ~5s | PASS | duration=5.0 |
| WRK-005 | recover_jobs marks running->failed | PASS | status=failed result={'error': 'Worker interrupted', 'retry_available': True} |
| WRK-006 | resources_available() returns bool | PASS | val=True |
| RES-001 | resource_guard.py outputs valid JSON report | PASS | rc=0 out={   "ram_usage_percent": 30.27,   "available_ram_mb": 2730,   "free_disk_gb": 17.78,   "cpu_load": 0.19287109375,   "cpu_cores": 3, |
| RES-002 | resource_guard exit code matches allowed flag | PASS | rc=0 allowed=True |
| RES-003 | tools/run-safe exists + executable | PASS | exists=True |
| FE-001 | index.html exists and loads studio.js | PASS |  |
| FE-002 | studio.js calls dashboard endpoint | PASS |  |
| FE-003 | studio.js calls projects endpoint | PASS |  |
| FE-004 | studio.js calls jobs endpoint | PASS |  |
| FE-005 | editor/editor.js calls /api/projects | PASS |  |
| FE-006 | editor/editor.js calls scene endpoint | PASS |  |
| FE-007 | assets/assets.js calls assets endpoint | PASS |  |
| FE-008 | Dashboard JSON has expected keys | PASS | keys=['system', 'projects', 'plugins_total', 'plugins_downloaded', 'jobs'] |
| ERR-001 | GET bad job id -> 404 (no 500) | PASS | st=404 |
| ERR-002 | Save scene unknown project -> 404 | PASS | st=404 |
| ERR-003 | Upload asset unknown project -> 404 | PASS | st=404 |
| ERR-004 | DELETE /api/projects -> 405 | PASS | st=405 |
| ERR-005 | Invalid project name type -> 422 | PASS | st=422 body={'detail': [{'type': 'string_type', 'loc': ['body', 'name'], 'msg': 'Input should be a valid string', 'input': 123}]} |
| SEC-001 | Asset name path traversal does not escape dir | PASS | wrote_outside=False st=201 |
| SEC-002 | Health response has no obvious secrets | PASS | found keyword |
| SEC-003 | Auth/rate-limit present | FAIL | No auth/rate-limit implemented (known gap) |
| SEC-004 | Reject truncated GLB chunk | PASS | st=400 body={'detail': 'Invalid GLB chunk length'} |
| JS-RT-001 | runtime/javascript/test-engine.mjs | PASS | glTF Transform",       "status": "passed",       "details": {         "vertices": 3,         "meshes": 1       }     },     {       "name":  |
| PKG-001 | meshoptimizer installed | PASS |  |
| PKG-002 | @gltf-transform/core installed | PASS |  |
| PKG-003 | @gltf-transform/functions installed | PASS |  |
| PKG-004 | @babylonjs/core installed | PASS |  |
| PKG-005 | @babylonjs/loaders installed | PASS |  |
| PKG-006 | @babylonjs/serializers installed | PASS |  |
| PKG-007 | glTF-Transform reads real GLB (mesh/material count) | PASS | {'meshes': 1, 'mats': 1} file=472a272f-1c55-4ca4-8ee7-712d39fa31b6.glb |
| PKG-008 | meshoptimizer encode/decode round-trip | PASS | {'encodedLen': 46, 'ok': True} |
| BROWSER-001 | Babylon.js real browser render test | SKIP | No browser available in environment (headless browser not installed/verified) |
| ISO-002 | Live DB/storage unchanged after tests | PASS |  |
| ISO-003 | Isolated DB created | PASS | /opt/proforge/.regression/data/database/proforge.db exists=True |
| ISO-004 | Isolated scene/artifacts written | PASS | scenes=1 assets=1 |
| ISO-005 | Isolated render output written | PASS | mp4s=[PosixPath('/opt/proforge/.regression/data/storage/jobs/266f0fd8-c166-4d50-8135-726dab7bb76d/render.mp4')] |

## Kategori Bulguları
- 1) Python syntax: PASS (`py_compile` 38 dosya + compileall api/workers/core/adapters).
- 2) JS syntax: PASS (`node --check` frontend + runtime top-level mjs/js, vendor hariç; 6 dosya).
- 3) FastAPI endpoint: PASS (health/system/plugins/projects/jobs/dashboard/engine-status/frontend routes/static).
- 4) Proje oluşturma/listeleme: PASS (create/list, unsupported engine/empty name reddi).
- 5) Sahne kaydet/yükle: PASS (round-trip, extra field 422, invalid/missing UUID, >5MB 413, malformed JSON).
- 6) GLB upload/download: PASS (valid upload/list/download/dedupe, non-glb/ext, bad header, external/embedded URI reject, >30MB reject, complexity reject, unknown project 404).
- 7) Materyal/renk kalıcılığı: PASS (color/roughness/metallic/emissive round-trip).
- 8) Babylon.js runtime testleri: PASS (`runtime/javascript/test-engine.mjs` gerçek çalıştı, NullEngine + GLB export/import + material).
- 9) Meshoptimizer: PASS (paket mevcut; encode/decode round-trip gerçek çalıştı).
- 10) glTF-Transform: PASS (paketler mevcut; gerçek GLB okunup mesh/material sayısı alındı).
- 11) FFmpeg gerçek render: PASS (worker render_test ile 5sn 1280x720 mp4 üretildi, ffprobe duration ~5s).
- 12) Job Queue/Worker: PASS (create/get/cancel/retry/invalid kind/unknown project, worker system_check+render_test completed, interrupted job recovery).
- 13) Kaynak koruma: PASS (`core/resource_guard.py` JSON rapor + exit code; `tools/run-safe` mevcut+executable).
- 14) Frontend-backend entegrasyonu: PASS (statik kontrat: studio/editor/assets JS doğru endpointleri çağırıyor; dashboard JSON anahtarları uyumlu).
- 15) Geçersiz veri/hata senaryoları: PASS (404/405/422 kontrolleri).
- 16) Güvenlik/dosya yükleme: PASS (path traversal dışarı yazmadı, truncated chunk reject). Auth/rate-limit yok (bilinen açık, P2).

## Başarısız / Atlananlar
- **FAIL SEC-003 (P2)**: Auth/rate-limit present — No auth/rate-limit implemented (known gap)
- **SKIP BROWSER-001 (-)**: Babylon.js real browser render test — No browser available in environment (headless browser not installed/verified)

## P0 / P1 / P2
### P0
- Yok
### P1
- Yok
### P2
- SEC-003 Auth/rate-limit present: No auth/rate-limit implemented (known gap)

## Notlar
- Testler sırasında test koşumunda (izole `.regression/run_tests.py`) 2 uyarlama yapıldı: FE endpoint kontrolü gerçek `studio.js` sözleşmesine göre düzeltildi; meshoptimizer/gltf-transform Node ESM çözümleme/call şekli düzeltildi. **Canlı kaynak koduna değişiklik yapılmadı.**
- İzole sunucu test sonunda kapatıldı; 8092 dinlemede değil.
- Gerçek tarayıcı testi yapılmadığı için Babylon.js "browser render" doğrulaması atlandı (Node NullEngine testleri geçti).
