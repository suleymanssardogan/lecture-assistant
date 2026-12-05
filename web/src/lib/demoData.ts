import { LectureDetail, StudyMaterial, TranscriptSegment } from "./api";

export const DEMO_MEETING: LectureDetail = {
  id: "demo-meeting",
  title: "Haftalık Ürün & Mühendislik Sync #14 (Zoom Kaydı)",
  session_type: "toplanti",
  duration_sec: 1890,
  language: "tr",
  recorded_at: "2026-12-03",
  created_at: "2026-12-03T09:00:00Z",
  job: { id: "demo-m-job", status: "done", stage: "done", error: null },
  sections: [
    {
      id: "ms1",
      order_idx: 0,
      start_sec: 0,
      end_sec: 620,
      summary: "v1 canlı demo performansı ve RAM kullanımının değerlendirilmesi.",
    },
    {
      id: "ms2",
      order_idx: 1,
      start_sec: 620,
      end_sec: 1410,
      summary: "Embedding modelinin API tabanlıya alınması kararı ve maliyet analizi.",
    },
    {
      id: "ms3",
      order_idx: 2,
      start_sec: 1410,
      end_sec: 1890,
      summary: "Sprint görev dağılımı ve gelecek hafta salı günkü müşteri demosu hazırlıkları.",
    },
  ],
  concepts: [
    {
      id: "mc1",
      term: "API Embedding Geçişi",
      definition: "Sunucuda 2 GB RAM tasarrufu için yerel BGE-M3 yerine HTTP embedding servisinin kullanılması.",
      source_start_sec: 710,
      source_quote: "Canlı sunucuda RAM sınırına takılmamak için embedding çağrısını API üzerinden yapacağız.",
    },
  ],
  actions: [
    {
      id: "ma1",
      kind: "karar",
      text: "v1 canlı demosunda embedding için API sağlayıcısı kullanılacak",
      due_text: null,
      due_date: null,
      source_start_sec: 710,
      source_quote: "Canlı sunucuda RAM sınırına takılmamak için embedding çağrısını API üzerinden yapacağız.",
      approved: true,
    },
    {
      id: "ma2",
      kind: "gorev",
      text: "Eval veri setindeki 50 soruluk test koşumu tamamlanacak",
      due_text: "gelecek salı",
      due_date: "2026-12-08",
      source_start_sec: 1540,
      source_quote: "Gelecek salı müşteri demosundan önce 50 soruluk eval setini koşmuş olalım.",
      approved: false,
    },
  ],
  llm_stats: { calls: 4, input_tokens: 3100, output_tokens: 820, duration_ms: 3800 },
};

export const DEMO_MEETING_SEGMENTS: TranscriptSegment[] = [
  {
    order_idx: 0,
    start_sec: 710,
    end_sec: 726,
    text: "Canlı sunucuda RAM sınırına takılmamak için embedding çağrısını API üzerinden yapacağız.",
  },
  {
    order_idx: 1,
    start_sec: 1540,
    end_sec: 1558,
    text: "Gelecek salı müşteri demosundan önce 50 soruluk eval setini koşmuş olalım.",
  },
];

export const DEMO_LECTURE: LectureDetail = {
  id: "demo",
  title: "Algoritmalar - Hafta 3: Graf Aramaları (BFS & DFS)",
  duration_sec: 2745,
  language: "tr",
  recorded_at: "2026-12-02",
  created_at: "2026-12-02T10:00:00Z",
  job: {
    id: "demo-job",
    status: "done",
    stage: "done",
    error: null,
  },
  sections: [
    {
      id: "s1",
      order_idx: 0,
      start_sec: 0,
      end_sec: 840,
      summary: "Grafların komşuluk listesi ve komşuluk matrisi ile temsili, bellek karmaşıklıkları.",
    },
    {
      id: "s2",
      order_idx: 1,
      start_sec: 840,
      end_sec: 1920,
      summary: "Breadth-First Search (BFS) algoritması, Queue kullanımı ve ağırlıksız en kısa yol.",
    },
    {
      id: "s3",
      order_idx: 2,
      start_sec: 1920,
      end_sec: 2745,
      summary: "Ara sınav kapsamı duyurusu ve Lab 2 ödev teslim detayları.",
    },
  ],
  concepts: [
    {
      id: "c1",
      term: "BFS (Genişlik Öncelikli Arama)",
      definition: "Başlangıç düğümünden katman katman ilerleyen, Queue (kuyruk) veri yapısını kullanan graf arama algoritması.",
      source_start_sec: 865,
      source_quote: "BFS algoritması kuyruk yapısını kullanarak katman katman ilerler.",
    },
    {
      id: "c2",
      term: "Komşuluk Listesi",
      definition: "Her düğümün yalnızca komşularını tutan O(V + E) bellek karmaşıklığına sahip graf temsili.",
      source_start_sec: 210,
      source_quote: "Seyrek graflarda komşuluk listesi O(V+E) yer kaplar.",
    },
  ],
  actions: [
    {
      id: "a1",
      kind: "odev",
      text: "Lab 2: BFS ile en kısa yol bulma ödevi teslim edilecek",
      due_text: "gelecek perşembe",
      due_date: "2026-12-10",
      source_start_sec: 2180,
      source_quote: "Lab ikiyi gelecek perşembe saat 23:59'a kadar yükleyin.",
      approved: true,
    },
    {
      id: "a2",
      kind: "sinav",
      text: "Ara sınavda ilk 4 ünite sorulacak",
      due_text: null,
      due_date: null,
      source_start_sec: 2412,
      source_quote: "Arkadaşlar ara sınavda ilk dört üniteden sorumlusunuz.",
      approved: false,
    },
  ],
  llm_stats: {
    calls: 6,
    input_tokens: 4820,
    output_tokens: 1140,
    duration_ms: 5420,
  },
};

export const DEMO_SEGMENTS: TranscriptSegment[] = [
  {
    order_idx: 0,
    start_sec: 210,
    end_sec: 224,
    text: "Seyrek graflarda komşuluk listesi O(V+E) yer kaplar, matrise göre çok daha verimlidir.",
  },
  {
    order_idx: 1,
    start_sec: 865,
    end_sec: 882,
    text: "BFS algoritması kuyruk yapısını kullanarak katman katman ilerler ve ağırlıksız graflarda en kısa yolu bulur.",
  },
  {
    order_idx: 2,
    start_sec: 2180,
    end_sec: 2195,
    text: "Lab ikiyi gelecek perşembe saat 23:59'a kadar sistem üzerinden yükleyin.",
  },
  {
    order_idx: 3,
    start_sec: 2412,
    end_sec: 2428,
    text: "Arkadaşlar ara sınavda ilk dört üniteden sorumlusunuz, beşinci ünite finale kalacak.",
  },
];

export const DEMO_STUDY: StudyMaterial = {
  flashcards: [
    {
      front: "BFS hangi veri yapısını kullanır?",
      back: "Queue (Kuyruk) — FIFO mantığıyla katman katman gezer.",
    },
    {
      front: "Komşuluk listesinin bellek karmaşıklığı nedir?",
      back: "O(V + E)",
    },
  ],
  quiz: [
    {
      question: "Ağırlıksız bir grafta iki düğüm arasındaki en kısa yolu bulmak için hangisi kullanılır?",
      options: ["DFS", "BFS", "Bubble Sort", "Stack"],
      correct_index: 1,
      explanation: "BFS düğümleri mesafe katmanlarına göre ziyaret ettiği için ağırlıksız en kısa yolu garanti eder.",
    },
  ],
};
