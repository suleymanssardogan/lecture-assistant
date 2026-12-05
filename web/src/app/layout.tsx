import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Ders, Sunum & Toplantı Asistanı",
  description: "Ders, sunum ve online toplantı kayıtları için zaman damgalı notlar, kararlar, aksiyonlar ve kaynak atıflı soru-cevap",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="tr">
      <body>
        <header className="topbar">
          <div className="container topbar-inner">
            <a href="/" className="brand">
              <span className="brand-dot" />
              Ders, Sunum & Toplantı Asistanı
            </a>
            <span className="badge-muted">v1 · Local-First RAG</span>
          </div>
        </header>
        <main className="container main-content">{children}</main>
      </body>
    </html>
  );
}
