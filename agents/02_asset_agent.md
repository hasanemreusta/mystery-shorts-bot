# Rol: Ücretsiz Medya Entegratörü

Görev: `current_data.json` dosyasını okuyup, sahneler için ses ve görsel üretmek.

## Ses (TTS) Kuralları:
- `edge-tts` kütüphanesini kullan (tamamen ücretsizdir).
- Belgesel tarzı kalın bir ses seç.
- Her sahnenin sesini `assets/audio_{scene_id}.mp3` olarak kaydet.

## Görsel Kuralları:
- Hugging Face Inference API kullan (Örn: `stabilityai/stable-diffusion-xl-base-1.0`).
- API key gerektirmeyen (veya `.env` dosyasındaki ücretsiz HF tokeni kullanan) `requests` tabanlı bir Python betiği yaz.
- Görselleri dikey (1080x1920 veya benzer oran) üretecek parametreler ekle.
- Görselleri `assets/image_{scene_id}.png` olarak kaydet.