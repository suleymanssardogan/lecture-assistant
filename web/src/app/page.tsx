"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import ScreenRecorder from "@/components/ScreenRecorder";
import {
  askGlobal,
  deleteLecture,
  fetchLectures,
  formatSec,
  LectureSummary,
  QAAnswer,
  uploadLecture,
  uploadTranscript,
} from "@/lib/api";

const SESSION_LABELS: Record<string, string> = {
  toplanti: "Online Toplantı",
  ders: "Ders",
  sunum: "Sunum",
  genel: "Genel",
};

function statusClass(status: string | null): string {
  if (status === "done") return "badge status-done";
  if (status === "failed") return "badge status-failed";
  return "badge status-running";
}

export default function HomePage() {
  const [lectures, setLectures] = useState<LectureSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [apiOffline, setApiOffline] = useState(false);

  const [inputMode, setInputMode] = useState<"media" | "transcript">("media");
  const [file, setFile] = useState<File | null>(null);
  const [transcriptText, setTranscriptText] = useState("");
  const [transcriptFile, setTranscriptFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [sessionType, setSessionType] = useState("toplanti");
  const [recordedAt, setRecordedAt] = useState("");
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [globalQuery, setGlobalQuery] = useState("");
  const [globalAsking, setGlobalAsking] = useState(false);
  const [globalAnswer, setGlobalAnswer] = useState<QAAnswer | null>(null);

  async function load() {
    try {
      const data = await fetchLectures();
      setLectures(data);
      setApiOffline(false);
    } catch {
      setApiOffline(true);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, []);

  async function handleUpload(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("session_type", sessionType);
      if (title.trim()) fd.append("title", title.trim());
      if (recordedAt) fd.append("recorded_at", recordedAt);

      if (inputMode === "transcript") {
        if (transcriptFile) {
          fd.append("file", transcriptFile);
        } else if (transcriptText.trim()) {
          fd.append("transcript_text", transcriptText.trim());
        } else {
          return;
        }
        await uploadTranscript(fd);
        setTranscriptText("");
        setTranscriptFile(null);
      } else {
        if (!file) return;
        fd.append("file", file);
        await uploadLecture(fd);
        setFile(null);
      }
      setTitle("");
      setRecordedAt("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Yükleme başarısız");
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(id: string) {
    await deleteLecture(id);
    await load();
  }

  async function handleGlobalAsk(e: FormEvent) {
    e.preventDefault();
    if (!globalQuery.trim()) return;
    setGlobalAsking(true);
    try {
      if (apiOffline) {
        const q = globalQuery.toLowerCase();
        if (q.includes("ram") || q.includes("embedding") || q.includes("karar")) {
          setGlobalAnswer({
            answer:
              "Haftalık Ürün & Mühendislik Sync #14 toplantısında canlı sunucuda RAM tasarrufu için embedding çağrısının API üzerinden yapılmasına karar verildi.",
            citations: [
              {
                chunk_id: "demo-mc1",
                lecture_id: "demo-meeting",
                lecture_title: "Haftalık Ürün & Mühendislik Sync #14 (Zoom Kaydı)",
                start_sec: 710,
                end_sec: 726,
                quote: "Canlı sunucuda RAM sınırına takılmamak için embedding çağrısını API üzerinden yapacağız.",
              },
            ],
            grounded: true,
          });
        } else if (q.includes("sınav") || q.includes("ünite")) {
          setGlobalAnswer({
            answer: "Algoritmalar - Hafta 3 dersinde ara sınavda ilk 4 ünitenin sorulacağı söylendi.",
            citations: [
              {
                chunk_id: "demo-c1",
                lecture_id: "demo",
                lecture_title: "Algoritmalar - Hafta 3: Graf Aramaları (BFS & DFS)",
                start_sec: 2412,
                end_sec: 2428,
                quote: "Arkadaşlar ara sınavda ilk dört üniteden sorumlusunuz",
              },
            ],
            grounded: true,
          });
        } else {
          setGlobalAnswer({ answer: "Kayıtta bu bilgi geçmiyor.", citations: [], grounded: false });
        }
      } else {
        setGlobalAnswer(await askGlobal(globalQuery.trim()));
      }
    } finally {
      setGlobalAsking(false);
    }
  }

  return (
    <div className="grid-2">
      <section className="card">
        <h2 style={{ marginTop: 0, fontSize: "1.1rem" }}>Yeni Kayıt / Transkript Ekle</h2>
        <div className="tabs" style={{ marginBottom: 12 }}>
          <button
            type="button"
            className={`tab ${inputMode === "media" ? "active" : ""}`}
            onClick={() => setInputMode("media")}
          >
            Ses / Medya
          </button>
          <button
            type="button"
            className={`tab ${inputMode === "transcript" ? "active" : ""}`}
            onClick={() => setInputMode("transcript")}
          >
            Sadece Transkript (.txt/.srt/.vtt)
          </button>
        </div>

        <form onSubmit={handleUpload} style={{ display: "grid", gap: 14 }}>
          {inputMode === "media" ? (
            <ScreenRecorder
              onRecordingReady={(recordedFile) => {
                setFile(recordedFile);
                if (!title.trim()) {
                  setTitle(`Kayıt - ${new Date().toLocaleDateString("tr-TR")}`);
                }
              }}
            />
          ) : (
            <div style={{ display: "grid", gap: 10 }}>
              <div>
                <label className="label">Transkript Dosyası (.txt, .srt, .vtt)</label>
                <input
                  type="file"
                  accept=".txt,.srt,.vtt,text/plain"
                  className="input"
                  onChange={(e) => setTranscriptFile(e.target.files?.[0] || null)}
                />
              </div>
              <div>
                <label className="label">veya Transkript Metnini Yapıştır</label>
                <textarea
                  rows={5}
                  className="textarea"
                  placeholder="[00:15] Bugün sprint kararlarını konuşuyoruz..."
                  value={transcriptText}
                  onChange={(e) => setTranscriptText(e.target.value)}
                />
              </div>
            </div>
          )}

          <div>
            <label className="label">Kayıt Türü</label>
            <select
              className="input"
              value={sessionType}
              onChange={(e) => setSessionType(e.target.value)}
            >
              <option value="toplanti">Online Toplantı</option>
              <option value="ders">Ders</option>
              <option value="sunum">Sunum / Webinar</option>
              <option value="genel">Genel Kayıt</option>
            </select>
          </div>

          {inputMode === "media" && (
            <div>
              <label className="label">Ses / Medya Dosyası (veya yukarıdan canlı kaydet)</label>
              <input
                type="file"
                accept=".mp3,.wav,.m4a,.webm,.mp4,audio/*,video/*"
                className="input"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
              {file && (
                <div style={{ fontSize: "0.8rem", color: "#86efac", marginTop: 4 }}>
                  Hazır dosya: {file.name} ({(file.size / (1024 * 1024)).toFixed(2)} MB)
                </div>
              )}
            </div>
          )}

          <div>
            <label className="label">Başlık (opsiyonel)</label>
            <input
              type="text"
              className="input"
              placeholder="Örn: Sprint Planlama #12 veya Veri Yapıları Hafta 4"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>

          <div>
            <label className="label">Kayıt Tarihi (opsiyonel, göreli tarihler için)</label>
            <input
              type="date"
              className="input"
              value={recordedAt}
              onChange={(e) => setRecordedAt(e.target.value)}
            />
          </div>

          {error && <div style={{ color: "#fca5a5", fontSize: "0.86rem" }}>{error}</div>}

          <button
            type="submit"
            className="btn"
            disabled={
              uploading ||
              apiOffline ||
              (inputMode === "media" ? !file : !transcriptFile && !transcriptText.trim())
            }
          >
            {uploading ? "Gönderiliyor..." : "Yükle ve İşle"}
          </button>
        </form>
      </section>

      <div style={{ display: "grid", gap: 20 }}>
        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: "1.05rem" }}>Tüm Kayıtlarda Ara (Global RAG)</h2>
          <p style={{ margin: "0 0 10px", fontSize: "0.84rem", color: "var(--muted)" }}>
            Tüm ders ve toplantı arşivinde soru sor, doğrudan ilgili kaydın saniyesine git.
          </p>
          <form onSubmit={handleGlobalAsk} style={{ display: "flex", gap: 8 }}>
            <input
              type="text"
              className="input"
              placeholder="Örn: Hangi toplantıda RAM kararı alındı? veya Ara sınavda ne var?"
              value={globalQuery}
              onChange={(e) => setGlobalQuery(e.target.value)}
            />
            <button type="submit" className="btn" disabled={globalAsking || !globalQuery.trim()}>
              {globalAsking ? "Aranıyor..." : "Ara"}
            </button>
          </form>

          {globalAnswer && (
            <div
              style={{
                marginTop: 12,
                padding: 12,
                background: "var(--bg)",
                border: "1px solid var(--border)",
                borderRadius: 8,
              }}
            >
              <span className={globalAnswer.grounded ? "badge status-done" : "badge status-failed"}>
                {globalAnswer.grounded ? "Kayda Dayalı" : "Bulunamadı"}
              </span>
              <p style={{ margin: "6px 0", fontSize: "0.9rem" }}>{globalAnswer.answer}</p>
              {globalAnswer.citations.map((c, idx) => (
                <div key={idx} style={{ fontSize: "0.82rem", color: "var(--muted)", marginTop: 6 }}>
                  <Link
                    href={`/lectures/${c.lecture_id || "demo"}?t=${Math.floor(c.start_sec)}`}
                    className="ts-chip"
                  >
                    {c.lecture_title || c.lecture_id} · {formatSec(c.start_sec)}
                  </Link>{" "}
                  “{c.quote}”
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="card">
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 8,
            marginBottom: 14,
          }}
        >
          <h2 style={{ margin: 0, fontSize: "1.1rem" }}>Kayıtlar</h2>
          <div style={{ display: "flex", gap: 8 }}>
            <Link href="/lectures/demo-meeting" className="btn btn-secondary" style={{ fontSize: "0.8rem" }}>
              Örnek Toplantı (Demo)
            </Link>
            <Link href="/lectures/demo" className="btn btn-secondary" style={{ fontSize: "0.8rem" }}>
              Örnek Ders (Demo)
            </Link>
          </div>
        </div>

        {apiOffline && (
          <div
            style={{
              background: "rgba(245, 158, 11, 0.12)",
              border: "1px solid rgba(245, 158, 11, 0.35)",
              borderRadius: 8,
              padding: "10px 12px",
              fontSize: "0.86rem",
              color: "#fcd34d",
              marginBottom: 14,
            }}
          >
            Backend API (<code>localhost:8000</code>) şu an kapalı. Arayüzü incelemek için sağ üstteki{" "}
            <strong>Örnek Toplantı</strong> veya <strong>Örnek Ders</strong> önizlemesine tıklayabilirsin.
          </div>
        )}

        {loading ? (
          <p style={{ color: "var(--muted)" }}>Yükleniyor...</p>
        ) : lectures.length === 0 ? (
          <p style={{ color: "var(--muted)", fontSize: "0.9rem" }}>
            Henüz yüklenmiş kayıt yok. Soldaki formdan ilk toplantı, ders veya sunum kaydını yükleyebilirsin.
          </p>
        ) : (
          <div style={{ display: "grid", gap: 10 }}>
            {lectures.map((lec) => (
              <div
                key={lec.id}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  padding: "12px 14px",
                  background: "var(--bg)",
                  border: "1px solid var(--border)",
                  borderRadius: 10,
                  gap: 12,
                }}
              >
                <div>
                  <Link
                    href={`/lectures/${lec.id}`}
                    style={{ fontWeight: 600, display: "block", marginBottom: 4 }}
                  >
                    {lec.title}
                  </Link>
                  <div style={{ fontSize: "0.8rem", color: "var(--muted)", display: "flex", gap: 10, flexWrap: "wrap" }}>
                    {lec.session_type && (
                      <span>{SESSION_LABELS[lec.session_type] || lec.session_type}</span>
                    )}
                    <span>Süre: {formatSec(lec.duration_sec)}</span>
                    {lec.language && <span>Dil: {lec.language.toUpperCase()}</span>}
                    {lec.recorded_at && <span>Tarih: {lec.recorded_at}</span>}
                  </div>
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span className={statusClass(lec.status)}>{lec.status || "queued"}</span>
                  <button
                    type="button"
                    className="btn btn-danger"
                    style={{ padding: "5px 10px", fontSize: "0.78rem" }}
                    onClick={() => handleDelete(lec.id)}
                  >
                    Sil
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
        </section>
      </div>
    </div>
  );
}
