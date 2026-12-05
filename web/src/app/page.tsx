"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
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
  toplanti: "Toplantı",
  ders: "Ders",
  sunum: "Sunum",
  genel: "Genel",
};

function statusBadge(status: string | null) {
  if (status === "done") return { label: "Hazır", cls: "badge badge-done" };
  if (status === "failed") return { label: "Hata", cls: "badge badge-err" };
  return { label: status || "Kuyrukta", cls: "badge badge-warn" };
}

export default function HomePage() {
  const [lectures, setLectures] = useState<LectureSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [apiOffline, setApiOffline] = useState(false);
  const [filterType, setFilterType] = useState<string>("all");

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

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    function onKeyDown(ev: KeyboardEvent) {
      if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === "k") {
        ev.preventDefault();
        composerRef.current?.focus();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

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

  async function runGlobalSearch(qText: string) {
    if (!qText.trim()) return;
    setGlobalQuery(qText);
    setGlobalAsking(true);
    try {
      if (apiOffline) {
        const q = qText.toLowerCase();
        if (q.includes("ram") || q.includes("embedding") || q.includes("karar")) {
          setGlobalAnswer({
            answer:
              "Haftalık Ürün & Mühendislik Sync #14 toplantısında canlı sunucuda RAM tasarrufu için embedding çağrısının API üzerinden yapılmasına karar verildi.",
            citations: [
              {
                chunk_id: "demo-mc1",
                lecture_id: "demo-meeting",
                lecture_title: "Haftalık Ürün & Mühendislik Sync #14",
                start_sec: 710,
                end_sec: 726,
                quote: "Canlı sunucuda RAM sınırına takılmamak için embedding çağrısını API üzerinden yapacağız.",
              },
            ],
            grounded: true,
          });
        } else if (q.includes("sınav") || q.includes("ünite")) {
          setGlobalAnswer({
            answer: "Algoritmalar - Hafta 3 dersinde ara sınavda ilk 4 ünitenin sorulacağı belirtildi.",
            citations: [
              {
                chunk_id: "demo-c1",
                lecture_id: "demo",
                lecture_title: "Algoritmalar - Hafta 3: Graf Aramaları",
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
        setGlobalAnswer(await askGlobal(qText.trim()));
      }
    } finally {
      setGlobalAsking(false);
    }
  }

  async function handleGlobalAsk(e: FormEvent) {
    e.preventDefault();
    await runGlobalSearch(globalQuery);
  }

  const filteredLectures =
    filterType === "all" ? lectures : lectures.filter((l) => l.session_type === filterType);

  return (
    <div className="td-reveal">
      {/* transitions.dev-inspired Centered Hero + Ambient Beam Prompt Composer */}
      <section className="hero-wrap">
        <h1 className="hero-h1">
          Ders ve toplantı kayıtların
          <br />
          doğrulanmış bilgiye dönüşsün.
        </h1>
        <p className="hero-lead">
          Zaman damgalı notlar, kararlar, aksiyonlar ve kaynak atıflı soru-cevap. Tamamen yerel ve açık kaynaklı.
        </p>

        <div className="composer-shell">
          <div className="composer-beam" aria-hidden="true" />
          <form className="composer-box" onSubmit={handleGlobalAsk}>
            <textarea
              ref={composerRef}
              rows={2}
              className="composer-input"
              placeholder="Tüm ders ve toplantı arşivine sor... (Örn: Hangi toplantıda RAM kararı alındı?)"
              value={globalQuery}
              onChange={(e) => setGlobalQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  runGlobalSearch(globalQuery);
                }
              }}
            />

            <div className="composer-bar">
              <div className="capsule-bar">
                <button
                  type="button"
                  className="btn-capsule"
                  style={{ height: 30, padding: "0 12px", fontSize: 12 }}
                  onClick={() => runGlobalSearch("Hangi toplantıda RAM kararı alındı?")}
                >
                  RAM kararı?
                </button>
                <button
                  type="button"
                  className="btn-capsule"
                  style={{ height: 30, padding: "0 12px", fontSize: 12 }}
                  onClick={() => runGlobalSearch("Ara sınavda hangi üniteler var?")}
                >
                  Ara sınav kapsamı?
                </button>
              </div>

              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span className="kbd-hint">⌘K</span>
                <button
                  type="submit"
                  className="composer-submit"
                  disabled={globalAsking || !globalQuery.trim()}
                  aria-label="Sor"
                >
                  {globalAsking ? (
                    <span style={{ fontSize: 12 }}>…</span>
                  ) : (
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
                      <line x1="12" y1="19" x2="12" y2="5" />
                      <polyline points="5 12 12 5 19 12" />
                    </svg>
                  )}
                </button>
              </div>
            </div>
          </form>
        </div>

        {globalAnswer && (
          <div
            className="card td-reveal"
            style={{ maxWidth: 680, margin: "16px auto 0", textAlign: "left", padding: "16px 18px" }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
              <span className={globalAnswer.grounded ? "badge badge-done" : "badge badge-err"}>
                {globalAnswer.grounded ? "✓ Kayda Dayalı" : "Kayıtta Bulunamadı"}
              </span>
            </div>
            <p style={{ margin: 0, fontSize: 14.5, color: "var(--text)" }}>{globalAnswer.answer}</p>
            {globalAnswer.citations.length > 0 && (
              <div style={{ display: "grid", gap: 8, marginTop: 12 }}>
                {globalAnswer.citations.map((c, idx) => (
                  <div
                    key={idx}
                    style={{ fontSize: 12.5, color: "var(--text-muted)", display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}
                  >
                    <Link
                      href={`/lectures/${c.lecture_id || "demo"}?t=${Math.floor(c.start_sec)}`}
                      className="ts-chip"
                    >
                      ▶ {c.lecture_title || c.lecture_id} · {formatSec(c.start_sec)}
                    </Link>
                    <span>“{c.quote}”</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      {/* Two-Tone Editorial Heading */}
      <h2 className="section-h2">
        Çalışma Alanı{" "}
        <span>— ses kaydet, transkript yükle ve tüm kayıtlarını tek yerden yönet.</span>
      </h2>

      {/* Matte Bento Workspace */}
      <div className="workspace-grid">
        {/* Left: Capture & Upload Bento */}
        <section className="bento-card" style={{ display: "grid", gap: 16 }}>
          <div className="capsule-bar">
            <button
              type="button"
              className={`btn-capsule ${inputMode === "media" ? "active" : ""}`}
              onClick={() => setInputMode("media")}
            >
              Ses / Medya
            </button>
            <button
              type="button"
              className={`btn-capsule ${inputMode === "transcript" ? "active" : ""}`}
              onClick={() => setInputMode("transcript")}
            >
              Sadece Transkript
            </button>
          </div>

          <form onSubmit={handleUpload} style={{ display: "grid", gap: 14 }}>
            {inputMode === "media" ? (
              <>
                <ScreenRecorder
                  onRecordingReady={(recordedFile) => {
                    setFile(recordedFile);
                    if (!title.trim()) {
                      setTitle(`Kayıt · ${new Date().toLocaleDateString("tr-TR")}`);
                    }
                  }}
                />

                <div>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".mp3,.wav,.m4a,.webm,.mp4,audio/*,video/*"
                    style={{ display: "none" }}
                    onChange={(e) => setFile(e.target.files?.[0] || null)}
                  />
                  <div className="dropzone" onClick={() => fileInputRef.current?.click()}>
                    <div style={{ color: "var(--text)", fontWeight: 500, fontSize: 13.5 }}>
                      {file ? file.name : "Ses veya video dosyası seç"}
                    </div>
                    <div style={{ color: "var(--text-subtle)", fontSize: 12, marginTop: 3 }}>
                      {file
                        ? `${(file.size / (1024 * 1024)).toFixed(2)} MB · Hazır`
                        : "MP3, WAV, M4A, WEBM, MP4 (TR / EN)"}
                    </div>
                  </div>
                </div>
              </>
            ) : (
              <div className="stage td-reveal" style={{ display: "grid", gap: 12 }}>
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
                  <label className="label">veya Metni Yapıştır</label>
                  <textarea
                    rows={5}
                    className="textarea"
                    placeholder="[00:10] Bugün sprint kararlarını alıyoruz..."
                    value={transcriptText}
                    onChange={(e) => setTranscriptText(e.target.value)}
                  />
                </div>
              </div>
            )}

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <div>
                <label className="label">Tür</label>
                <select
                  className="select"
                  value={sessionType}
                  onChange={(e) => setSessionType(e.target.value)}
                >
                  <option value="toplanti">Online Toplantı</option>
                  <option value="ders">Ders</option>
                  <option value="sunum">Sunum</option>
                  <option value="genel">Genel</option>
                </select>
              </div>
              <div>
                <label className="label">Tarih</label>
                <input
                  type="date"
                  className="input"
                  value={recordedAt}
                  onChange={(e) => setRecordedAt(e.target.value)}
                />
              </div>
            </div>

            <div>
              <label className="label">Başlık (opsiyonel)</label>
              <input
                type="text"
                className="input"
                placeholder="Örn: Sprint Planlama #15"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </div>

            {error && <div style={{ color: "#fca5a5", fontSize: 12.5 }}>{error}</div>}

            <button
              type="submit"
              className="btn-white"
              style={{ width: "100%" }}
              disabled={
                uploading ||
                apiOffline ||
                (inputMode === "media" ? !file : !transcriptFile && !transcriptText.trim())
              }
            >
              {uploading ? "İşleniyor..." : "Yükle ve Analiz Et"}
            </button>
          </form>
        </section>

        {/* Right: Library Bento */}
        <section className="bento-card">
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: 10,
              marginBottom: 16,
            }}
          >
            <div className="capsule-bar">
              {[
                { key: "all", label: `Tümü (${lectures.length})` },
                { key: "toplanti", label: "Toplantı" },
                { key: "ders", label: "Ders" },
                { key: "sunum", label: "Sunum" },
              ].map((f) => (
                <button
                  key={f.key}
                  type="button"
                  className={`btn-capsule ${filterType === f.key ? "active" : ""}`}
                  style={{ height: 32, padding: "0 13px", fontSize: 12.5 }}
                  onClick={() => setFilterType(f.key)}
                >
                  {f.label}
                </button>
              ))}
            </div>
          </div>

          {apiOffline && (
            <div
              className="stage"
              style={{
                marginBottom: 14,
                fontSize: 13,
                color: "var(--text-muted)",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 12,
                flexWrap: "wrap",
              }}
            >
              <span>Backend API çevrimdışı — üstteki demo bağlantılarıyla inceleyebilirsin.</span>
              <Link href="/lectures/demo-meeting" className="ts-chip">
                Örnek Toplantı →
              </Link>
            </div>
          )}

          {loading ? (
            <div className="stage" style={{ color: "var(--text-subtle)", fontSize: 13.5 }}>
              Yükleniyor...
            </div>
          ) : filteredLectures.length === 0 ? (
            <div className="stage" style={{ padding: "40px 20px", textAlign: "center" }}>
              <div style={{ fontWeight: 500, fontSize: 14, marginBottom: 4 }}>Henüz kayıt yok</div>
              <div style={{ color: "var(--text-subtle)", fontSize: 13 }}>
                Soldan canlı ses kaydı al, dosya yükle veya transkript yapıştır.
              </div>
            </div>
          ) : (
            <div style={{ display: "grid", gap: 10 }}>
              {filteredLectures.map((lec) => {
                const st = statusBadge(lec.status);
                return (
                  <div key={lec.id} className="lecture-row">
                    <div style={{ minWidth: 0 }}>
                      <Link
                        href={`/lectures/${lec.id}`}
                        style={{ fontWeight: 500, fontSize: 14.5, display: "block", marginBottom: 6 }}
                      >
                        {lec.title}
                      </Link>
                      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                        <span className="badge badge-neutral">
                          {SESSION_LABELS[lec.session_type || "genel"] || "Genel"}
                        </span>
                        <span style={{ fontSize: 12, color: "var(--text-subtle)", fontFamily: "var(--font-mono)" }}>
                          {formatSec(lec.duration_sec)}
                        </span>
                        {lec.language && (
                          <span style={{ fontSize: 12, color: "var(--text-subtle)" }}>
                            {lec.language.toUpperCase()}
                          </span>
                        )}
                        {lec.recorded_at && (
                          <span style={{ fontSize: 12, color: "var(--text-subtle)" }}>{lec.recorded_at}</span>
                        )}
                      </div>
                    </div>

                    <div style={{ display: "flex", alignItems: "center", gap: 8, flexShrink: 0 }}>
                      <span className={st.cls}>{st.label}</span>
                      <button
                        type="button"
                        className="btn-danger-pill"
                        onClick={() => handleDelete(lec.id)}
                      >
                        Sil
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
