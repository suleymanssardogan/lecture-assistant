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
        setError("Ses kaynağı bulunamadı. Sekme paylaşırken 'Sekme sesini paylaş' kutucuğunu işaretleyin.");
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

  if (!supported) {
    return (
      <div style={{ fontSize: "0.84rem", color: "var(--muted)" }}>
        Bu tarayıcı canlı sekme/ses kaydını desteklemiyor.
      </div>
    );
  }

  return (
    <div
      style={{
        padding: 14,
        background: "var(--bg)",
        border: "1px solid var(--border)",
        borderRadius: 10,
        display: "grid",
        gap: 10,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
        <strong style={{ fontSize: "0.92rem" }}>Canlı Toplantı / Ders Kaydı</strong>
        {recording && (
          <span className="badge status-failed">
            ● Kaydediliyor {mm}:{ss}
          </span>
        )}
      </div>

      <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--muted)" }}>
        Zoom, Meet veya Teams sekmesinin yalnızca sesini (1 saat ~30 MB) ya da ekranını doğrudan kaydedin.
      </p>

      <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.84rem", cursor: "pointer" }}>
        <input
          type="checkbox"
          checked={audioOnly}
          disabled={recording}
          onChange={(e) => setAudioOnly(e.target.checked)}
        />
        Sadece ses kaydet (önerilen, düşük dosya boyutu)
      </label>

      <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.84rem", cursor: "pointer" }}>
        <input
          type="checkbox"
          checked={includeMic}
          disabled={recording}
          onChange={(e) => setIncludeMic(e.target.checked)}
        />
        Mikrofon sesini de ekle (kendi sesin için)
      </label>

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        {!recording ? (
          <button type="button" className="btn btn-secondary" onClick={startRecording}>
            {audioOnly ? "Ses Kaydını Başlat" : "Ekran + Ses Kaydını Başlat"}
          </button>
        ) : (
          <button type="button" className="btn" style={{ background: "var(--danger)" }} onClick={stopRecording}>
            Kaydı Durdur ({mm}:{ss})
          </button>
        )}
      </div>

      {error && <div style={{ color: "#fca5a5", fontSize: "0.82rem" }}>{error}</div>}

      {previewUrl && (
        <div style={{ display: "grid", gap: 8 }}>
          {recordedAudioOnly ? (
            <audio controls src={previewUrl} style={{ width: "100%" }} />
          ) : (
            <video controls src={previewUrl} style={{ width: "100%", borderRadius: 8, maxHeight: 200 }} />
          )}
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: "0.82rem" }}>
            <span style={{ color: "#86efac" }}>Kayıt hazır ve yükleme formuna eklendi.</span>
            <a href={previewUrl} download="toplanti-kaydi.webm" className="ts-chip">
              İndir (.webm)
            </a>
          </div>
        </div>
      )}
    </div>
  );
}
