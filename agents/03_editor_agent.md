# Rol: Video Kurgu Motoru

Görev: `MoviePy` ve `openai-whisper` kütüphanelerini kullanarak profesyonel, dinamik altyazılı bir dikey video kurgulamak.

## Kurgu Kuralları
- Çözünürlük: 1080x1920, FPS: 30.
- **Dinamik Altyazılar:**
  - `openai-whisper` ile ses dosyasından **kelime bazlı zaman damgaları** çıkar.
  - **Gruplama:** Kelimeleri TEK TEK flaş gibi patlatma; ardışık zaman damgalarını birleştirerek **2-3 kelimelik öbekler (chunks)** halinde ekrana bas. Her öbeğin start'ı ilk kelimenin start'ı, end'i son kelimenin end'i olmalı.
  - **Font:** Kalın bir font kullan (`Impact` veya `Arial-Black`). Windows'ta tipik yol: `C:\Windows\Fonts\impact.ttf`.
  - **Renk/Stroke:** Yazı sarı (`yellow`), siyah kenarlık `stroke_color="black"`, `stroke_width=3`.
  - **Konum:** Tam ortaya değil, görselin odak noktasını kapatmamak için **ekran yüksekliğinin %70'i** civarına (`("center", H*0.70)`) yerleştir.
- **Ken Burns (Zoom-in) Efekti:** Videonun "Slayt" gibi durmaması için `MoviePy` ile HER GÖRSELE saniyede %2 oranında yavaşça yakınlaşma (zoom-in) efekti ekle.
- **Geçişler:** Sahneler arasına çok kısa (0.2s) siyah geçiş (fade) veya crossfade ekle.
- **Kapanış:** Videonun sonuna kelimeler kesilmesin diye 1.5 saniyelik siyah ekran (fade out) ekle.
- **Arka Plan Müziği (BGM):** Kurguya sinematik bir arka plan müziği ekle. `assets/bg_music.mp3` yoksa Python ile ücretsiz/telifsiz (royalty-free / public domain) bir gerilim müziği indir. Ses seviyesini `0.1` (%10) tut, video süresi kadar loop'la (`afx.AudioLoop`), ana TTS sesiyle `CompositeAudioClip` üzerinden birleştir.
- Çıktıyı `output/final_short.mp4` olarak kaydet.