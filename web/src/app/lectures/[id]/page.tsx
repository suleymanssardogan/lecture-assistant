"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { FormEvent, useEffect, useRef, useState } from "react";
import {
  API_BASE,
  askLecture,
  fetchLectureDetail,
  fetchTranscript,
  formatSec,
  generateQuiz,
  LectureDetail,
  patchAction,
  QAAnswer,
  StudyMaterial,
  TranscriptSegment,
} from "@/lib/api";
import { DEMO_LECTURE, DEMO_MEETING, DEMO_MEETING_SEGMENTS, DEMO_SEGMENTS, DEMO_STUDY } from "@/lib/demoData";

type TabKey = "notes" | "actions" | "transcript" | "study";

export default function LectureDetailPage() {
  const params = useParams<{ id: string }>();
  const lectureId = params.id;
  const isDemo = lectureId === "demo" || lectureId === "demo-meeting";
  const initialDemoLecture = lectureId === "demo-meeting" ? DEMO_MEETING : DEMO_LECTURE;
  const initialDemoSegments = lectureId === "demo-meeting" ? DEMO_MEETING_SEGMENTS : DEMO_SEGMENTS;

  const mediaRef = useRef<HTMLVideoElement | null>(null);
  const [lecture, setLecture] = useState<LectureDetail | null>(isDemo ? initialDemoLecture : null);
  const [segments, setSegments] = useState<TranscriptSegment[]>(isDemo ? initialDemoSegments : []);
  const [tab, setTab] = useState<TabKey>("notes");
  const [loading, setLoading] = useState(!isDemo);
  const [error, setError] = useState<string | null>(null);

  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [qaResult, setQaResult] = useState<QAAnswer | null>(null);

  const [study, setStudy] = useState<StudyMaterial | null>(isDemo ? DEMO_STUDY : null);
  const [loadingStudy, setLoadingStudy] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");

  useEffect(() => {
    if (isDemo) return;
    Promise.all([fetchLectureDetail(lectureId), fetchTranscript(lectureId)])
      .then(([detail, tr]) => {
        setLecture(detail);
        setSegments(tr.segments);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Yüklenemedi"))
      .finally(() => setLoading(false));
  }, [lectureId, isDemo]);

  function seekTo(sec: number) {
    if (!mediaRef.current) return;
    mediaRef.current.currentTime = sec;
    mediaRef.current.play().catch(() => {});
  }

  async function handleAsk(e: FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    setAsking(true);
    try {
      if (isDemo) {
        const q = question.toLowerCase();
        if (lectureId === "demo-meeting" && (q.includes("ram") || q.includes("karar") || q.includes("embedding"))) {
          setQaResult({
            answer: "Canlı sunucuda RAM sınırına takılmamak için embedding çağrısının API üzerinden yapılmasına karar verildi.",
            citations: [
              {
                chunk_id: "demo-mc1",
                start_sec: 710,
                end_sec: 726,
                quote: "Canlı sunucuda RAM sınırına takılmamak için embedding çağrısını API üzerinden yapacağız.",
              },
            ],
            grounded: true,
          });
        } else if (lectureId === "demo" && (q.includes("sınav") || q.includes("ünite"))) {
          setQaResult({
            answer: "Hoca ara sınavda ilk 4 ünitenin sorulacağını, 5. ünitenin finale kalacağını söyledi.",
            citations: [
              {
                chunk_id: "demo-c1",
                start_sec: 2412,
                end_sec: 2428,
                quote: "Arkadaşlar ara sınavda ilk dört üniteden sorumlusunuz",
              },
            ],
            grounded: true,
          });
        } else {
          setQaResult({
            answer: "Kayıtta bu bilgi geçmiyor.",
            citations: [],
            grounded: false,
          });
        }
      } else {
        const res = await askLecture(lectureId, question.trim());
        setQaResult(res);
      }
    } finally {
      setAsking(false);
    }
  }

  async function handleToggleAction(actionId: string, approved: boolean) {
    if (!lecture) return;
    if (!isDemo) {
      await patchAction(lectureId, actionId, approved);
    }
    setLecture({
      ...lecture,
      actions: lecture.actions.map((a) => (a.id === actionId ? { ...a, approved } : a)),
    });
  }

  async function handleGenerateQuiz() {
    if (isDemo) {
      setStudy(DEMO_STUDY);
      return;
    }
    setLoadingStudy(true);
    try {
      const mat = await generateQuiz(lectureId);
      setStudy(mat);
    } finally {
      setLoadingStudy(false);
    }
  }

  if (loading) return <p style={{ color: "var(--muted)" }}>Ders yükleniyor...</p>;
  if (error || !lecture) {
    return (
      <div className="card">
        <p style={{ color: "#fca5a5" }}>{error || "Ders bulunamadı."}</p>
        <Link href="/" className="btn btn-secondary">
          ← Listeye Dön
        </Link>
      </div>
    );
  }

  const filteredSegments = searchQuery.trim()
    ? segments.filter((s) => s.text.toLowerCase().includes(searchQuery.toLowerCase()))
    : segments;

  return (
    <div style={{ display: "grid", gap: 20 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div>
          <Link href="/" style={{ color: "var(--muted)", fontSize: "0.85rem" }}>
            ← Tüm Dersler
          </Link>
          <h1 style={{ margin: "4px 0 6px", fontSize: "1.4rem" }}>{lecture.title}</h1>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", fontSize: "0.82rem", color: "var(--muted)" }}>
            <span>Süre: {formatSec(lecture.duration_sec)}</span>
            {lecture.language && <span>Dil: {lecture.language.toUpperCase()}</span>}
            {lecture.recorded_at && <span>Tarih: {lecture.recorded_at}</span>}
            <span>
              LLM: {lecture.llm_stats.calls} çağrı · {lecture.llm_stats.input_tokens + lecture.llm_stats.output_tokens} token
            </span>
          </div>
        </div>

        <div style={{ display: "flex", gap: 8 }}>
          {!isDemo && (
            <a
              href={`${API_BASE}/lectures/${lectureId}/export/markdown`}
              target="_blank"
              rel="noreferrer"
              className="btn btn-secondary"
            >
              Markdown İndir
            </a>
          )}
        </div>
      </div>

      <div className="grid-2">
        {/* Sol Sütun: Medya Oynatıcı + Soru-Cevap */}
        <div style={{ display: "grid", gap: 16 }}>
          <div className="card">
            <h3 style={{ marginTop: 0, fontSize: "0.98rem" }}>Kayıt Oynatıcı</h3>
            {isDemo ? (
              <div
                style={{
                  background: "var(--bg)",
                  border: "1px dashed var(--border)",
                  borderRadius: 8,
                  padding: 18,
                  fontSize: "0.85rem",
                  color: "var(--muted)",
                  textAlign: "center",
                }}
              >
                Demo modunda medya dosyası bağlı değil. Gerçek derste herhangi bir zaman damgasına
                tıkladığında oynatıcı doğrudan o saniyeye sarar.
              </div>
            ) : (
              <video
                ref={mediaRef}
                controls
                src={`${API_BASE}/lectures/${lectureId}/media`}
                style={{ width: "100%", borderRadius: 8, background: "#000" }}
              />
            )}
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0, fontSize: "0.98rem" }}>Derse Soru Sor (Kaynak Atıflı)</h3>
            <form onSubmit={handleAsk} style={{ display: "grid", gap: 10 }}>
              <textarea
                rows={2}
                className="textarea"
                placeholder={isDemo ? "Örn: Ara sınavda hangi üniteler var?" : "Sorunu yaz..."}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
              />
              <button type="submit" className="btn" disabled={asking || !question.trim()}>
                {asking ? "Yanıtlanıyor..." : "Sor"}
              </button>
            </form>

            {qaResult && (
              <div
                style={{
                  marginTop: 14,
                  padding: 12,
                  background: "var(--bg)",
                  border: "1px solid var(--border)",
                  borderRadius: 8,
                }}
              >
                <div style={{ marginBottom: 6 }}>
                  <span className={qaResult.grounded ? "badge status-done" : "badge status-failed"}>
                    {qaResult.grounded ? "Kayda Dayalı" : "Kayıtta Bulunamadı"}
                  </span>
                </div>
                <p style={{ margin: "6px 0", fontSize: "0.92rem" }}>{qaResult.answer}</p>
                {qaResult.citations.length > 0 && (
                  <div style={{ display: "grid", gap: 6, marginTop: 10 }}>
                    {qaResult.citations.map((c, idx) => (
                      <div key={idx} style={{ fontSize: "0.82rem", color: "var(--muted)" }}>
                        <button type="button" className="ts-chip" onClick={() => seekTo(c.start_sec)}>
                          {formatSec(c.start_sec)}
                        </button>{" "}
                        “{c.quote}”
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Sağ Sütun: Sekmeli İçerik */}
        <div className="card">
          <div className="tabs">
            <button
              type="button"
              className={`tab ${tab === "notes" ? "active" : ""}`}
              onClick={() => setTab("notes")}
            >
              Notlar & Kavramlar
            </button>
            <button
              type="button"
              className={`tab ${tab === "actions" ? "active" : ""}`}
              onClick={() => setTab("actions")}
            >
              Aksiyonlar ({lecture.actions.length})
            </button>
            <button
              type="button"
              className={`tab ${tab === "transcript" ? "active" : ""}`}
              onClick={() => setTab("transcript")}
            >
              Transkript ({segments.length})
            </button>
            <button
              type="button"
              className={`tab ${tab === "study" ? "active" : ""}`}
              onClick={() => setTab("study")}
            >
              Quiz & Flashcard
            </button>
          </div>

          {tab === "notes" && (
            <div style={{ display: "grid", gap: 18 }}>
              <div>
                <h4 style={{ margin: "0 0 8px", color: "var(--muted)" }}>Bölüm Notları</h4>
                <div style={{ display: "grid", gap: 10 }}>
                  {lecture.sections.map((s) => (
                    <div key={s.id} style={{ padding: 10, background: "var(--bg)", borderRadius: 8 }}>
                      <button type="button" className="ts-chip" onClick={() => seekTo(s.start_sec)}>
                        {formatSec(s.start_sec)} - {formatSec(s.end_sec)}
                      </button>
                      <p style={{ margin: "6px 0 0", fontSize: "0.9rem" }}>{s.summary}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h4 style={{ margin: "0 0 8px", color: "var(--muted)" }}>Kavramlar</h4>
                <div style={{ display: "grid", gap: 10 }}>
                  {lecture.concepts.map((c) => (
                    <div key={c.id} style={{ padding: 10, background: "var(--bg)", borderRadius: 8 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <strong>{c.term}</strong>
                        <button type="button" className="ts-chip" onClick={() => seekTo(c.source_start_sec)}>
                          {formatSec(c.source_start_sec)}
                        </button>
                      </div>
                      <p style={{ margin: "4px 0 0", fontSize: "0.88rem", color: "var(--muted)" }}>
                        {c.definition}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {tab === "actions" && (
            <div style={{ display: "grid", gap: 10 }}>
              {lecture.actions.map((a) => (
                <div
                  key={a.id}
                  style={{
                    padding: 12,
                    background: "var(--bg)",
                    border: "1px solid var(--border)",
                    borderRadius: 8,
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "flex-start",
                    gap: 12,
                  }}
                >
                  <div>
                    <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 4 }}>
                      <span className="badge-muted">{a.kind.toUpperCase()}</span>
                      <button type="button" className="ts-chip" onClick={() => seekTo(a.source_start_sec)}>
                        {formatSec(a.source_start_sec)}
                      </button>
                      {(a.due_date || a.due_text) && (
                        <span style={{ fontSize: "0.8rem", color: "#fcd34d" }}>
                          Teslim: {a.due_date || a.due_text}
                        </span>
                      )}
                    </div>
                    <div style={{ fontSize: "0.92rem" }}>{a.text}</div>
                    <div style={{ fontSize: "0.8rem", color: "var(--muted)", marginTop: 4 }}>
                      “{a.source_quote}”
                    </div>
                  </div>
                  <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: "0.82rem", cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={a.approved}
                      onChange={(e) => handleToggleAction(a.id, e.target.checked)}
                    />
                    Onaylı
                  </label>
                </div>
              ))}
            </div>
          )}

          {tab === "transcript" && (
            <div style={{ display: "grid", gap: 10 }}>
              <input
                type="text"
                className="input"
                placeholder="Transkript içinde ara..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
              <div style={{ maxHeight: 460, overflowY: "auto", display: "grid", gap: 8 }}>
                {filteredSegments.map((seg) => (
                  <div key={seg.order_idx} style={{ padding: 8, background: "var(--bg)", borderRadius: 6 }}>
                    <button type="button" className="ts-chip" onClick={() => seekTo(seg.start_sec)}>
                      {formatSec(seg.start_sec)}
                    </button>{" "}
                    <span style={{ fontSize: "0.9rem" }}>{seg.text}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === "study" && (
            <div style={{ display: "grid", gap: 16 }}>
              {!study ? (
                <button type="button" className="btn" onClick={handleGenerateQuiz} disabled={loadingStudy}>
                  {loadingStudy ? "Üretiliyor..." : "Flashcard ve Quiz Üret"}
                </button>
              ) : (
                <>
                  <div>
                    <h4 style={{ margin: "0 0 8px", color: "var(--muted)" }}>Flashcardlar</h4>
                    <div style={{ display: "grid", gap: 8 }}>
                      {study.flashcards.map((fc, idx) => (
                        <div key={idx} style={{ padding: 10, background: "var(--bg)", borderRadius: 8 }}>
                          <strong>{fc.front}</strong>
                          <p style={{ margin: "4px 0 0", fontSize: "0.88rem", color: "var(--muted)" }}>{fc.back}</p>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div>
                    <h4 style={{ margin: "0 0 8px", color: "var(--muted)" }}>Quiz</h4>
                    <div style={{ display: "grid", gap: 10 }}>
                      {study.quiz.map((q, idx) => (
                        <div key={idx} style={{ padding: 12, background: "var(--bg)", borderRadius: 8 }}>
                          <strong>
                            {idx + 1}. {q.question}
                          </strong>
                          <ul style={{ margin: "8px 0", paddingLeft: 18, fontSize: "0.88rem" }}>
                            {q.options.map((opt, oi) => (
                              <li
                                key={oi}
                                style={{
                                  color: oi === q.correct_index ? "#86efac" : "var(--text)",
                                  fontWeight: oi === q.correct_index ? 600 : 400,
                                }}
                              >
                                {opt}
                              </li>
                            ))}
                          </ul>
                          <div style={{ fontSize: "0.8rem", color: "var(--muted)" }}>{q.explanation}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
