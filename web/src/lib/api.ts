export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export interface LectureSummary {
  id: string;
  title: string;
  session_type?: string;
  duration_sec: number | null;
  language: string | null;
  recorded_at: string | null;
  created_at: string;
  status: string | null;
  job_id: string | null;
}

export interface LectureDetail {
  id: string;
  title: string;
  session_type?: string;
  duration_sec: number | null;
  language: string | null;
  recorded_at: string | null;
  created_at: string;
  job: {
    id: string;
    status: string;
    stage: string;
    error: string | null;
  } | null;
  sections: {
    id: string;
    order_idx: number;
    start_sec: number;
    end_sec: number;
    summary: string;
  }[];
  concepts: {
    id: string;
    term: string;
    definition: string;
    source_start_sec: number;
    source_quote: string;
  }[];
  actions: {
    id: string;
    kind: string;
    text: string;
    due_text: string | null;
    due_date: string | null;
    source_start_sec: number;
    source_quote: string;
    approved: boolean;
  }[];
  llm_stats: {
    calls: number;
    input_tokens: number;
    output_tokens: number;
    duration_ms: number;
  };
}

export interface TranscriptSegment {
  order_idx: number;
  start_sec: number;
  end_sec: number;
  text: string;
}

export interface QAAnswer {
  answer: string;
  citations: {
    chunk_id: string;
    lecture_id?: string | null;
    lecture_title?: string | null;
    start_sec: number;
    end_sec: number;
    quote: string;
  }[];
  grounded: boolean;
}

export interface StudyMaterial {
  flashcards: { front: string; back: string }[];
  quiz: {
    question: string;
    options: string[];
    correct_index: number;
    explanation: string;
  }[];
}

export function formatSec(sec: number | null | undefined): string {
  if (sec == null || Number.isNaN(sec)) return "00:00";
  const total = Math.max(0, Math.floor(sec));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

export async function fetchLectures(): Promise<LectureSummary[]> {
  const res = await fetch(`${API_BASE}/lectures`, { cache: "no-store" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function uploadLecture(formData: FormData): Promise<{ lecture_id: string; job_id: string }> {
  const res = await fetch(`${API_BASE}/lectures`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Yükleme hatası (HTTP ${res.status})`);
  }
  return res.json();
}

export async function uploadTranscript(
  formData: FormData
): Promise<{ lecture_id: string; job_id: string; segments_count?: number }> {
  const res = await fetch(`${API_BASE}/lectures/transcript`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Transkript hatası (HTTP ${res.status})`);
  }
  return res.json();
}

export async function fetchLectureDetail(id: string): Promise<LectureDetail> {
  const res = await fetch(`${API_BASE}/lectures/${id}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function fetchTranscript(id: string): Promise<{ segments: TranscriptSegment[] }> {
  const res = await fetch(`${API_BASE}/lectures/${id}/transcript`, { cache: "no-store" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function askGlobal(question: string): Promise<QAAnswer> {
  const res = await fetch(`${API_BASE}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}


export async function askLecture(id: string, question: string): Promise<QAAnswer> {
  const res = await fetch(`${API_BASE}/lectures/${id}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function patchAction(
  lectureId: string,
  actionId: string,
  approved: boolean
): Promise<void> {
  const res = await fetch(`${API_BASE}/lectures/${lectureId}/actions/${actionId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ approved }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
}

export async function generateQuiz(id: string): Promise<StudyMaterial> {
  const res = await fetch(`${API_BASE}/lectures/${id}/quiz`, { method: "POST" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export async function deleteLecture(id: string): Promise<void> {
  const res = await fetch(`${API_BASE}/lectures/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
}
