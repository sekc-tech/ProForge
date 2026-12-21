# ROADMAP.md

## P0 - Stabilizasyon (mevcut davranışı koru)
- [ ] API/worker servis yönetimini dokümante et (systemd unit/slice repoda yok; `status.sh` varsayıyor).
- [ ] `/api/health` ve gerçek servis durumu için basit smoke test scripti (`tests/` boş).
- [ ] Job worker için process supervisor/healthcheck (çalışmıyorsa job'lar queued kalır).
- [ ] DB yedekleme/retention politikası (job result/log büyümesi).

## P1 - Ürün Tamamlama
- [ ] Proje silme/düzenleme, sahne versiyonlama.
- [ ] Asset silme/yeniden adlandırma, thumbnail, format doğrulama genişletme (güvenli sınırlarla).
- [ ] Job tipi genişletme: gerçek build/export görevleri, hata ayrımı, log dosyası.
- [ ] Editör sahne formatını version'lu şema ile doğrulama (mevcut `format:1`).
- [ ] Basit auth (en azından local token) veya reverse-proxy arkasında çalıştırma kılavuzu.

## P2 - Plugin/Runtime Olgunluğu
- [ ] `config/plugins.json` içindeki source-ready pluginler için kurulum/doğrulama matrisi.
- [ ] Node/Python bağımlılık pinning ve reproducible setup.
- [ ] GPU gereken pluginler (ComfyUI/nerfstudio/audiocraft/colmap) için ayrı opsiyonel profil.
- [ ] Harici araçlar (krita/blender/unreal-mcp) için adapter sözleşmesi.

## P3 - Gelişmiş Oyun Stüdyosu
- [ ] `engine/`, `render/`, `ai/`, `multiplayer/` boş dizinleri için net modül sınırları.
- [ ] Asset -> scene -> playable build pipeline.
- [ ] Otomatik testler (API contract, scene/asset validation, worker job handlers).
- [ ] Gözlemlenebilirlik: yapılandırılmış log, metrik, hata raporu.

## Bilinen Teknik Borç
- Frontend state yönetimi global/script tabanlı; modül/test yok.
- Güvenlik katmanı yok (auth/rate limit/audit).
- Plugin registry statik/manuel güncelleniyor; gerçek capability runtime ile tam eşleşmiyor.
- Büyük `repositories/` klasörü çalışma alanını şişiriyor; seçimli senkronizasyon gerekebilir.
