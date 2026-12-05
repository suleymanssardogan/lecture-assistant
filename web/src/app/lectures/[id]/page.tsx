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
import {
  DEMO_LECTURE,
  DEMO_MEETING,
  DEMO_MEETING_SEGMENTS,
  DEMO_SEGMENTS,
  DEMO_STUDY,
} from "@/lib/demoData";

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
  const [mediaUnavailable, setMediaUnavailable] = useState(false);

  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [qaResult, setQaResult] = useState<QAAnswer | null>(null);

  const [study, setStudy] = useState<StudyMaterial | null>(isDemo ? DEMO_STUDY : null);
  const [loadingStudy, setLoadingStudy] = useState(false);
  const [flippedCards, setFlippedCards] = useState<Record<number, boolean>>({});
  const [quizAnswers, setQuizAnswers] = useState<Record<number, number>>({});
  const [searchQuery, setSearchQuery] = useState("");
  const [copiedMd, setCopiedMd] = useState(false);

  useEffect(() => {
    function onKeyDown(ev: KeyboardEvent) {
      const tag = (ev.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (ev.key === "1") setTab("notes");
      if (ev.key === "2") setTab("actions");
      if (ev.key === "3") setTab("transcript");
      if (ev.key === "4") setTab("study");
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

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

  async function runQuestion(qText: string) {
    if (!qText.trim()) return;
    setQuestion(qText);
    setAsking(true);
    try {
      if (isDemo) {
        const q = qText.toLowerCase();
        if (lectureId === "demo-meeting" && (q.includes("ram") || q.includes("karar") || q.includes("embedding"))) {
          setQaResult({
            answer:
              "Canlı sunucuda RAM sınırına takılmamak için embedding çağrısının API üzerinden yapılmasına karar verildi.",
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
          setQaResult({ answer: "Kayıtta bu bilgi geçmiyor.", citations: [], grounded: false });
        }
      } else {
        setQaResult(await askLecture(lectureId, qText.trim()));
      }
    } finally {
      setAsking(false);
    }
  }

  async function handleAsk(e: FormEvent) {
    e.preventDefault();
    await runQuestion(question);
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
      setStudy(await generateQuiz(lectureId));
    } finally {
      setLoadingStudy(false);
    }
  }

  async function handleCopyMarkdown() {
    if (!lecture) return;
    const lines = [
      `# ${lecture.title}`,
      "",
      "## Bölüm Notları",
      ...lecture.sections.map((s) => `- [${formatSec(s.start_sec)} - ${formatSec(s.end_sec)}] ${s.summary}`),
      "",
      "## Aksiyonlar & Kararlar",
      ...lecture.actions.map(
        (a) => `- [${a.approved ? "x" : " "}] [${a.kind.toUpperCase()}] ${a.text}${a.due_date ? ` (${a.due_date})` : ""}`
      ),
    ];
    await navigator.clipboard.writeText(lines.join("\n"));
    setCopiedMd(true);
    setTimeout(() => setCopiedMd(false), 2000);
  }

  if (loading) return <p style={{ color: "var(--text-subtle)" }}>Kayıt yükleniyor...</p>;
  if (error || !lecture) {
    return (
      <div className="card">
        <p style={{ color: "#fca5a5" }}>{error || "Kayıt bulunamadı."}</p>
        <Link href="/" className="btn-capsule">
          ← Kütüphaneye Dön
        </Link>
      </div>
    );
  }

  const filteredSegments = searchQuery.trim()
    ? segments.filter((s) => s.text.toLowerCase().includes(searchQuery.toLowerCase()))
    : segments;

  const isMeeting = lecture.session_type === "toplanti" || lectureId === "demo-meeting";

  return (
    <div className="td-reveal" style={{ display: "grid", gap: 20 }}>
      {/* Header Card */}
      <div
        className="card"
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 16,
          padding: "20px 22px",
        }}
      >
        <div>
          <Link href="/" className="nav-pill" style={{ paddingLeft: 0, height: 26, marginBottom: 4 }}>
            ← Tüm Kayıtlar
          </Link>
          <h1 style={{ margin: "0 0 10px", fontSize: 24, fontWeight: 500, letterSpacing: "-0.02em" }}>
            {lecture.title}
          </h1>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
            <span className="badge badge-blue">{isMeeting ? "Online Toplantı" : "Ders / Sunum"}</span>
            <span className="badge badge-neutral" style={{ fontFamily: "var(--font-mono)" }}>
              {formatSec(lecture.duration_sec)}
            </span>
            {lecture.language && <span className="badge badge-neutral">{lecture.language.toUpperCase()}</span>}
            {lecture.recorded_at && <span className="badge badge-neutral">{lecture.recorded_at}</span>}
            <span className="badge badge-neutral">
              {lecture.llm_stats.calls} çağrı · {lecture.llm_stats.input_tokens + lecture.llm_stats.output_tokens} token
            </span>
          </div>
        </div>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button type="button" className="btn-capsule" onClick={handleCopyMarkdown}>
            {copiedMd ? "✓ Kopyalandı" : "Markdown Kopyala"}
          </button>
          {!isDemo && (
            <a
              href={`${API_BASE}/lectures/${lectureId}/export/markdown`}
              target="_blank"
              rel="noreferrer"
              className="btn-white"
            >
              .md İndir
            </a>
          )}
        </div>
      </div>

      {/* Main Split Workspace */}
      <div className="detail-grid">
        {/* Left Sidebar */}
        <div className="detail-sidebar">
          <div className="bento-card">
            <div style={{ fontSize: 13.5, fontWeight: 500, marginBottom: 12 }}>Kayıt Oynatıcı</div>
            {isDemo || mediaUnavailable ? (
              <div className="stage" style={{ fontSize: 12.5, color: "var(--text-subtle)", textAlign: "center" }}>
                {isDemo
                  ? "Demo modunda medya akışı bağlı değil. Gerçek kayıtta zaman damgalarına tıklayınca oynatıcı o saniyeye sarar."
                  : "Sadece transkript olarak yüklendi (medya dosyası yok)."}
              </div>
            ) : (
              <video
                ref={mediaRef}
                controls
                onError={() => setMediaUnavailable(true)}
                src={`${API_BASE}/lectures/${lectureId}/media`}
                style={{ width: "100%", borderRadius: 12, background: "#000" }}
              />
            )}
          </div>

          <div className="bento-card">
            <div style={{ fontSize: 13.5, fontWeight: 500, marginBottom: 4 }}>Kayda Soru Sor (RAG)</div>
            <p style={{ margin: "0 0 12px", fontSize: 12, color: "var(--text-subtle)" }}>
              Yalnızca doğrulanmış alıntılarla yanıt verir.
            </p>

            <form onSubmit={handleAsk} style={{ display: "grid", gap: 10 }}>
              <textarea
                rows={2}
                className="textarea"
                placeholder={isMeeting ? "Örn: Hangi karar alındı?" : "Örn: Ara sınavda hangi üniteler var?"}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
              />
              <div className="capsule-bar">
                <button
                  type="button"
                  className="btn-capsule"
                  style={{ height: 28, padding: "0 11px", fontSize: 12 }}
                  onClick={() =>
                    runQuestion(
                      isMeeting ? "RAM ve embedding hakkında ne karar alındı?" : "Ara sınavda hangi üniteler var?"
                    )
                  }
                >
                  {isMeeting ? "Hangi karar alındı?" : "Ara sınav kapsamı?"}
                </button>
              </div>
              <button type="submit" className="btn-white" style={{ width: "100%" }} disabled={asking || !question.trim()}>
                {asking ? "Yanıtlanıyor..." : "Sor"}
              </button>
            </form>

            {qaResult && (
              <div className="stage td-reveal" style={{ marginTop: 14 }}>
                <div style={{ marginBottom: 6 }}>
                  <span className={qaResult.grounded ? "badge badge-done" : "badge badge-err"}>
                    {qaResult.grounded ? "✓ Kayda Dayalı" : "Kayıtta Bulunamadı"}
                  </span>
                </div>
                <p style={{ margin: "6px 0 0", fontSize: 13.5, color: "var(--text)" }}>{qaResult.answer}</p>
                {qaResult.citations.length > 0 && (
                  <div style={{ display: "grid", gap: 8, marginTop: 10 }}>
                    {qaResult.citations.map((c, idx) => (
                      <div key={idx} style={{ fontSize: 12, color: "var(--text-muted)" }}>
                        <button type="button" className="ts-chip" onClick={() => seekTo(c.start_sec)}>
                          ▶ {formatSec(c.start_sec)}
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

        {/* Right Main Content */}
        <div className="bento-card">
          <div className="capsule-bar" style={{ marginBottom: 18 }}>
            <button
              type="button"
              className={`btn-capsule ${tab === "notes" ? "active" : ""}`}
              onClick={() => setTab("notes")}
            >
              Özet & Kavramlar
            </button>
            <button
              type="button"
              className={`btn-capsule ${tab === "actions" ? "active" : ""}`}
              onClick={() => setTab("actions")}
            >
              Kararlar & Aksiyonlar ({lecture.actions.length})
            </button>
            <button
              type="button"
              className={`btn-capsule ${tab === "transcript" ? "active" : ""}`}
              onClick={() => setTab("transcript")}
            >
              Transkript ({segments.length})
            </button>
            <button
              type="button"
              className={`btn-capsule ${tab === "study" ? "active" : ""}`}
              onClick={() => setTab("study")}
            >
              Quiz & Flashcard
            </button>
          </div>

          {tab === "notes" && (
            <div key="notes" className="td-reveal" style={{ display: "grid", gap: 22 }}>
              <div>
                <div style={{ fontSize: 12, fontWeight: 500, color: "var(--text-subtle)", marginBottom: 10 }}>
                  BÖLÜM ZAMAN ÇİZELGESİ
                </div>
                <div className="timeline">
                  {lecture.sections.map((s) => (
                    <div key={s.id} className="timeline-item">
                      <button type="button" className="ts-chip" onClick={() => seekTo(s.start_sec)}>
                        ▶ {formatSec(s.start_sec)} – {formatSec(s.end_sec)}
                      </button>
                      <p style={{ margin: "8px 0 0", fontSize: 14, color: "var(--text)" }}>{s.summary}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <div style={{ fontSize: 12, fontWeight: 500, color: "var(--text-subtle)", marginBottom: 10 }}>
                  KAVRAMLAR
                </div>
                <div className="concept-grid">
                  {lecture.concepts.map((c) => (
                    <div key={c.id} className="stage" style={{ display: "grid", gap: 6 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8 }}>
                        <span style={{ fontWeight: 500, fontSize: 14 }}>{c.term}</span>
                        <button type="button" className="ts-chip" onClick={() => seekTo(c.source_start_sec)}>
                          {formatSec(c.source_start_sec)}
                        </button>
                      </div>
                      <p style={{ margin: 0, fontSize: 13, color: "var(--text-muted)" }}>{c.definition}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {tab === "actions" && (
            <div key="actions" className="td-reveal" style={{ display: "grid", gap: 10 }}>
              {lecture.actions.length === 0 ? (
                <div className="stage" style={{ color: "var(--text-subtle)", fontSize: 13.5 }}>
                  Bu kayıtta çıkarılan aksiyon yok.
                </div>
              ) : (
                lecture.actions.map((a) => (
                  <div
                    key={a.id}
                    className="stage"
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "flex-start",
                      gap: 14,
                    }}
                  >
                    <div style={{ display: "grid", gap: 6 }}>
                      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                        <span className="badge badge-neutral">{a.kind.toUpperCase()}</span>
                        <button type="button" className="ts-chip" onClick={() => seekTo(a.source_start_sec)}>
                          ▶ {formatSec(a.source_start_sec)}
                        </button>
                        {(a.due_date || a.due_text) && (
                          <span className="badge badge-warn">Teslim: {a.due_date || a.due_text}</span>
                        )}
                      </div>
                      <div style={{ fontSize: 14, fontWeight: 500 }}>{a.text}</div>
                      <div style={{ fontSize: 12.5, color: "var(--text-subtle)" }}>“{a.source_quote}”</div>
                    </div>

                    <button
                      type="button"
                      className={`btn-capsule ${a.approved ? "active" : ""}`}
                      style={{ height: 30, padding: "0 12px", fontSize: 12, flexShrink: 0 }}
                      onClick={() => handleToggleAction(a.id, !a.approved)}
                    >
                      {a.approved ? "✓ Onaylı" : "Onayla"}
                    </button>
                  </div>
                ))
              )}
            </div>
          )}

          {tab === "transcript" && (
            <div key="transcript" className="td-reveal" style={{ display: "grid", gap: 12 }}>
              <input
                type="text"
                className="input"
                placeholder="Transkript içinde ara..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
              <div style={{ maxHeight: 500, overflowY: "auto", display: "grid", gap: 8 }}>
                {filteredSegments.map((seg) => (
                  <div
                    key={seg.order_idx}
                    className="stage"
                    style={{ padding: "10px 12px", display: "flex", gap: 10, alignItems: "flex-start" }}
                  >
                    <button
                      type="button"
                      className="ts-chip"
                      style={{ flexShrink: 0, marginTop: 1 }}
                      onClick={() => seekTo(seg.start_sec)}
                    >
                      {formatSec(seg.start_sec)}
                    </button>
                    <span style={{ fontSize: 13.5, color: "var(--text-muted)" }}>{seg.text}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === "study" && (
            <div key="study" className="td-reveal" style={{ display: "grid", gap: 20 }}>
              {!study ? (
                <div className="stage" style={{ textAlign: "center", padding: "32px 16px" }}>
                  <p style={{ color: "var(--text-muted)", marginTop: 0, fontSize: 13.5 }}>
                    Bu kayıttaki kavramlardan etkileşimli flashcard ve quiz soruları üret.
                  </p>
                  <button type="button" className="btn-white" onClick={handleGenerateQuiz} disabled={loadingStudy}>
                    {loadingStudy ? "Üretiliyor..." : "Flashcard & Quiz Üret"}
                  </button>
                </div>
              ) : (
                <>
                  <div>
                    <div style={{ fontSize: 12, fontWeight: 500, color: "var(--text-subtle)", marginBottom: 10 }}>
                      FLASHCARDLAR (ÇEVİRMEK İÇİN TIKLA)
                    </div>
                    <div className="concept-grid">
                      {study.flashcards.map((fc, idx) => {
                        const flipped = !!flippedCards[idx];
                        return (
                          <div
                            key={idx}
                            className="flashcard"
                            onClick={() => setFlippedCards((prev) => ({ ...prev, [idx]: !prev[idx] }))}
                          >
                            <div style={{ fontSize: 11, color: "var(--accent-pill-text)", fontWeight: 500, marginBottom: 6 }}>
                              {flipped ? "CEVAP" : "SORU"}
                            </div>
                            <div style={{ fontSize: 13.5, fontWeight: flipped ? 400 : 500 }}>
                              {flipped ? fc.back : fc.front}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  <div>
                    <div style={{ fontSize: 12, fontWeight: 500, color: "var(--text-subtle)", marginBottom: 10 }}>
                      KENDİNİ TEST ET (QUIZ)
                    </div>
                    <div style={{ display: "grid", gap: 12 }}>
                      {study.quiz.map((q, idx) => {
                        const picked = quizAnswers[idx];
                        return (
                          <div key={idx} className="stage" style={{ display: "grid", gap: 10 }}>
                            <div style={{ fontWeight: 500, fontSize: 14 }}>
                              {idx + 1}. {q.question}
                            </div>
                            <div style={{ display: "grid", gap: 7 }}>
                              {q.options.map((opt, oi) => {
                                let cls = "quiz-option";
                                if (picked !== undefined) {
                                  if (oi === q.correct_index) cls += " correct";
                                  else if (oi === picked) cls += " wrong";
                                }
                                return (
                                  <button
                                    key={oi}
                                    type="button"
                                    className={cls}
                                    onClick={() => setQuizAnswers((prev) => ({ ...prev, [idx]: oi }))}
                                  >
                                    {opt}
                                  </button>
                                );
                              })}
                            </div>
                            {picked !== undefined && (
                              <div style={{ fontSize: 12.5, color: "var(--text-muted)", paddingTop: 4 }}>
                                {q.explanation}
                              </div>
                            )}
                          </div>
                        );
                      })}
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
