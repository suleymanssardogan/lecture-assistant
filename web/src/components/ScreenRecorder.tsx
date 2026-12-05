"use client";

import { useEffect, useRef, useState } from "react";

interface ScreenRecorderProps {
  onRecordingReady: (file: File) => void;
}

export default function ScreenRecorder({ onRecordingReady }: ScreenRecorderProps) {
  const [supported, setSupported] = useState(true);
  const [audioOnly, setAudioOnly] = useState(true);
  const [includeMic, setIncludeMic] = useState(true);
  const [recording, setRecording] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [recordedAudioOnly, setRecordedAudioOnly] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamsRef = useRef<MediaStream[]>([]);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getDisplayMedia) {
      setSupported(false);
    }
    return () => {
      cleanupMedia();
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function cleanupMedia() {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    for (const s of streamsRef.current) {
      s.getTracks().forEach((t) => t.stop());
    }
    streamsRef.current = [];
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
  }

  async function startRecording() {
    setError(null);
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      setPreviewUrl(null);
    }

    try {
      const displayStream = await navigator.mediaDevices.getDisplayMedia({
        video: true,
        audio: true,
      });
      streamsRef.current.push(displayStream);

      const tracks: MediaStreamTrack[] = [];
      if (!audioOnly) {
        tracks.push(...displayStream.getVideoTracks());
      }

      const audioTracks: MediaStreamTrack[] = [...displayStream.getAudioTracks()];

      if (includeMic && navigator.mediaDevices.getUserMedia) {
        try {
          const micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
          streamsRef.current.push(micStream);
          audioTracks.push(...micStream.getAudioTracks());
        } catch {
          // Proceed with display audio only if mic permission is declined
        }
      }

      if (audioTracks.length === 0) {
        cleanupMedia();
        setError("Ses kaynağı bulunamadı. Sekme paylaşırken 'Sekme sesini paylaş' seçeneğini işaretleyin.");
        return;
      }

      if (audioTracks.length > 1) {
        const ctx = new AudioContext();
        audioCtxRef.current = ctx;
        const dest = ctx.createMediaStreamDestination();
        for (const t of audioTracks) {
          const src = ctx.createMediaStreamSource(new MediaStream([t]));
          src.connect(dest);
        }
        tracks.push(...dest.stream.getAudioTracks());
      } else {
        tracks.push(audioTracks[0]);
      }

      const combined = new MediaStream(tracks);
      const mimeType = audioOnly
        ? MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
          ? "audio/webm;codecs=opus"
          : "audio/webm"
        : MediaRecorder.isTypeSupported("video/webm;codecs=vp9,opus")
          ? "video/webm;codecs=vp9,opus"
          : "video/webm";

      const recorder = new MediaRecorder(combined, { mimeType });
      chunksRef.current = [];
      const isAudioMode = audioOnly;

      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };

      recorder.onstop = () => {
        const outType = isAudioMode ? "audio/webm" : "video/webm";
        const blob = new Blob(chunksRef.current, { type: outType });
        const url = URL.createObjectURL(blob);
        setPreviewUrl(url);
        setRecordedAudioOnly(isAudioMode);
        const file = new File([blob], `kayit-${Date.now()}.webm`, { type: outType });
        onRecordingReady(file);
        cleanupMedia();
        setRecording(false);
      };

      displayStream.getVideoTracks()[0]?.addEventListener("ended", () => {
        if (recorder.state !== "inactive") recorder.stop();
      });

      recorder.start(1000);
      recorderRef.current = recorder;
      setElapsedSec(0);
      setRecording(true);
      timerRef.current = setInterval(() => setElapsedSec((s) => s + 1), 1000);
    } catch (err) {
      cleanupMedia();
      setRecording(false);
      setError(
        err instanceof Error
          ? err.message
          : "Kayıt başlatılamadı (izin verilmedi veya tarayıcı desteklemiyor)."
      );
    }
  }

  function stopRecording() {
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    }
  }

  const mm = String(Math.floor(elapsedSec / 60)).padStart(2, "0");
  const ss = String(elapsedSec % 60).padStart(2, "0");

  if (!supported) return null;

  return (
    <div className="stage" style={{ display: "grid", gap: 12 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
        <div>
          <div style={{ fontWeight: 500, fontSize: 13.5, color: "var(--text)" }}>
            Canlı Toplantı / Ders Kaydı
          </div>
          <div style={{ fontSize: 12, color: "var(--text-subtle)" }}>
            Zoom, Meet veya Teams sekmesinden doğrudan kaydet
          </div>
        </div>

        {recording && (
          <span className="badge badge-err" style={{ fontFamily: "var(--font-mono)", gap: 7 }}>
            <span className="eq-bars" aria-hidden="true">
              <span className="eq-bar" />
              <span className="eq-bar" />
              <span className="eq-bar" />
              <span className="eq-bar" />
            </span>
            {mm}:{ss}
          </span>
        )}
      </div>

      <div style={{ display: "flex", gap: 14, flexWrap: "wrap", fontSize: 12.5, color: "var(--text-muted)" }}>
        <label style={{ display: "inline-flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
          <input
            type="checkbox"
            checked={audioOnly}
            disabled={recording}
            onChange={(e) => setAudioOnly(e.target.checked)}
          />
          Sadece ses (~30 MB/saat)
        </label>
        <label style={{ display: "inline-flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
          <input
            type="checkbox"
            checked={includeMic}
            disabled={recording}
            onChange={(e) => setIncludeMic(e.target.checked)}
          />
          Mikrofonu ekle
        </label>
      </div>

      {!recording ? (
        <button type="button" className="btn-capsule" onClick={startRecording} style={{ width: "100%" }}>
          {audioOnly ? "Ses Kaydını Başlat" : "Ekran + Ses Kaydını Başlat"}
        </button>
      ) : (
        <button
          type="button"
          className="btn-capsule"
          style={{ width: "100%", background: "rgba(239, 68, 68, 0.22)", color: "#fca5a5" }}
          onClick={stopRecording}
        >
          Kaydı Durdur ({mm}:{ss})
        </button>
      )}

      {error && <div style={{ color: "#fca5a5", fontSize: 12 }}>{error}</div>}

      {previewUrl && (
        <div className="td-reveal" style={{ display: "grid", gap: 8 }}>
          {recordedAudioOnly ? (
            <audio controls src={previewUrl} style={{ width: "100%" }} />
          ) : (
            <video controls src={previewUrl} style={{ width: "100%", borderRadius: 10, maxHeight: 170 }} />
          )}
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 12 }}>
            <span style={{ color: "#86efac" }}>✓ Kayıt hazır ve forma eklendi</span>
            <a href={previewUrl} download="toplanti-kaydi.webm" className="ts-chip">
              İndir (.webm)
            </a>
          </div>
        </div>
      )}
    </div>
  );
}
