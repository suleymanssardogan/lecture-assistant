# Ders, Sunum & Toplantı Asistanı (Lecture & Meeting Assistant)

> Ders, sunum ve online toplantı kayıtlarından **zaman damgalı transkript**, **bölüm notları**, **kavramlar**, **karar/aksiyon listesi**, **flashcard/quiz** ve **kaynak atıflı soru-cevap** üreten açık kaynaklı, yerel-öncelikli (local-first) RAG sistemi.

## Öne Çıkan Özellikler

* **3 Farklı Girdi Yöntemi:**
  * Ses/video dosyası yükleme (`.mp4`, `.mp3`, `.wav`, `.m4a`, `.webm` — TR/EN).
  * Tarayıcı içinden **Canlı Ses-Öncelikli Toplantı/Ders Kaydı** (Zoom/Meet/Teams sekmesinin yalnızca sesini ~30 MB/saat olarak veya ekran+mikrofon ile kaydeder).
  * Hazır **Transkript İçe Aktarma** (`.srt`, `.vtt`, `[MM:SS]` veya düz `.txt` — Whisper aşamasını atlayıp saniyeler içinde analiz eder).
* **Halüsinasyon Korumalı Çıktılar:** Her çıkarılan kavram, karar, aksiyon ve RAG atfı, ham transkriptte birebir/bulanık alıntı (`source_quote`) doğrulamasından geçer; kaynağı bulunmayan çıktılar elenir.
* **Tek Kayıt & Tüm Kayıtlar Arası Arama (Global RAG):** Hem tek bir kayda hem de tüm ders/toplantı arşivine soru sorar; atfa tıklandığında medya oynatıcısını ilgili saniyeye sarar.
* **%100 Ücretsiz Yerel Çalışma (Ollama + faster-whisper) veya Cloud API:** OpenAI-uyumlu tek `LLMClient` arayüzü sayesinde `.env` üzerinden sıfır maliyetli yerel modellere (`qwen2.5:7b-instruct` + `bge-m3`) veya bulut API'lere geçilebilir.
* **Tekrarlanabilir Değerlendirme (`eval/run.py`):** Etiketli veri seti üzerinde aksiyon precision/recall, atıf doğruluğu, dayanıksız reddetme oranı ve saatlik süre/maliyet ölçer.

## Sistem Mimarisi

```mermaid
flowchart LR
    UI["Next.js Web UI (:3000)"] --> API["FastAPI (:8000)"]
    API -->|"SHA-256 + ffprobe + ffmpeg"| PG[("PostgreSQL")]
    API -->|"transcribe queue"| WT["worker-transcribe (faster-whisper, c=1)"]
    WT -->|"chunk_and_dispatch"| WL["worker-llm (Celery chord, c=4)"]
    WL -->|"LLMClient + verify.py"| LLM["Ollama (Yerel) / OpenAI API"]
    WL -->|"UUID chunk embeddings"| QD[("Qdrant (:6333)")]
    API -->|"RAG Ask + Citation Verify"| QD
```

## Hızlı Başlangıç (`localhost`)

### 1. Ücretsiz Yerel LLM (Ollama) ile Çalıştırma

Önce bilgisayarında [Ollama](https://ollama.com) kuruluysa modelleri indir:

```bash
ollama pull qwen2.5:7b-instruct
ollama pull bge-m3
```

Ardından `.env` dosyasını oluştur ve tüm sistemi tek komutla başlat:

```bash
cp .env.example .env
# .env içinde Ollama satırlarını aktif et (LLM_BASE_URL=http://host.docker.internal:11434/v1)
docker compose up --build
```

* **Web Arayüzü:** `http://localhost:3000`
* **API Dokümantasyonu (Swagger):** `http://localhost:8000/docs`

### 2. Bulut LLM (OpenAI / Groq / OpenAI-uyumlu) ile Çalıştırma

`.env` dosyasında `LLM_API_KEY` ve `LLM_MODEL` değerlerini girip `docker compose up --build` çalıştırman yeterlidir.

## Değerlendirme (Eval)

```bash
python -m eval.run --labels eval/data/labels.sample.json --output eval/results.json
```

| Metrik | Başlangıç Hedefi | Ölçülen (v1) |
| --- | --- | --- |
| Aksiyon Precision | ≥ 0.80 | *Ölçüm bekleniyor (10 derslik veri seti)* |
| Aksiyon Recall | ≥ 0.70 | *Ölçüm bekleniyor (10 derslik veri seti)* |
| Atıf Doğruluğu (50 soru) | ≥ %85 | *Ölçüm bekleniyor* |
| 1 Saatlik Ses Süre / Maliyet | Raporlanacak | *Ölçüm bekleniyor* |

## Gizlilik & Güvenlik Notları

* Yerel `faster-whisper` + `Ollama` kullanıldığında ses ve transkript verisi makinenizden dışarı çıkmaz.
* Üçüncü taraf bulut LLM kullanıldığında transkript metni ilgili sağlayıcıya gönderilir; başkalarına ait ders/toplantı kayıtlarında kayıt sahibinin izni alınmalıdır.
* `DELETE /lectures/{id}` yüklenen dosyayı, veritabanı satırlarını ve Qdrant vektörlerini kalıcı olarak siler.

## Lisans

[MIT](LICENSE)
