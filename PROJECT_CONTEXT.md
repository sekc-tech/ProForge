# PROJECT_CONTEXT.md

## Amaç
ProForge, tek sunucuda çalışan yerel bir AI oyun stüdyosu iskeletidir. Hedef; proje yönetimi, 3D sahne düzenleme, asset yükleme/önizleme ve kontrollü arka plan görevlerini tek panelde birleştirmektir.

## Mevcut Ürün Yüzeyi
- **Kontrol Merkezi** (`/`): sağlık/sistem özeti, proje oluşturma, plugin durumu, job oluşturma/izleme.
- **3D Editör** (`/editor`): Babylon.js sahnesi; primitive ekleme, taşı/döndür/ölçek, scene kaydet/yükle, GLB export, undo/redo, kopyala/yapıştır, snap, autosave, asset import.
- **Asset Studio** (`/assets`): proje bazlı GLB yükleme, metadata inceleme, Babylon ile önizleme, editöre aktarma.
- **API** (`/api/*`): health, system, dashboard, plugins, projects, jobs, scenes, assets.

## Teknoloji Gerçeği
- Backend: Python FastAPI (`api/main.py`, v0.6.0), Pydantic modelleri.
- Veri: SQLite (`database/proforge.db`, projects/jobs tabloları, WAL).
- Kuyruk/Worker: DB tabanlı job queue + ayrı `workers/job_worker.py` süreci.
- Frontend: Statik HTML/CSS/JS (`frontend/`), build aracı yok.
- 3D: Babylon.js 9.40.0 vendor + npm runtime paketleri (`runtime/javascript`).
- Medya: FFmpeg/ffprobe sistem binary (`/usr/bin/ffmpeg`).
- Sistem: `psutil`, `/proc/meminfo`, `systemd-run`/slice ile sınırlama tasarımı.

## Çalışan Akışlar
1. Proje oluştur (`POST /api/projects`).
2. Scene kaydet/yükle (`/api/projects/{id}/scene`, JSON dosyası `storage/scenes/<project>.json`).
3. GLB yükle/önizle (`/api/projects/{id}/assets*`, dosyalar `storage/assets/<project>/`).
4. Job oluştur (`system_check` veya `render_test`), worker işler, sonuç JSON olarak DB'ye yazılır.
5. Dashboard/engine status plugin registry ve sistem metriklerini gösterir.

## Depo/Alan Durumu
- Dolu/aktif: `api/`, `core/`, `workers/`, `adapters/`, `frontend/`, `runtime/javascript/`, `config/`, `tools/`, `storage/`, `database/`, `backups/`.
- Büyük veri: `repositories/` (33 indirilmiş kaynak repo; çoğu kaynak hazır, runtime doğrulaması sınırlı).
- Boş/iskelet: `ai/`, `assets/`, `engine/`, `models/`, `monitoring/`, `multiplayer/`, `plugins/`, `projects/`, `render/`, `security/`, `services/`, `studio/`, `tests/`.

## Kısıtlar
- Tek makineli kaynak limiti (config: 3 çekirdek/3840MB RAM, GPU compute yok).
- Kimlik doğrulama/yetki katmanı opsiyoneldir (`config/security.json`); varsayılan local modda auth kapalı, rate-limit açık.
- Job türleri sadece 2 adet; gerçek render pipeline değil, FFmpeg test üretimi.
- Pluginlerin çoğu indirilmiş ama kurulmuş/doğrulanmış değil.
