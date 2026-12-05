import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Ders, Sunum & Toplantı Asistanı",
  description:
    "Ders, sunum ve online toplantı kayıtları için zaman damgalı notlar, kararlar, aksiyonlar ve kaynak atıflı soru-cevap",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="tr">
      <body>
        <header className="topbar">
          <div className="container topbar-inner">
            <a href="/" className="brand">
              <span className="brand-cube" aria-hidden="true">
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
                  <path d="M12 2L2 7l10 5 10-5-10-5z" />
                  <path d="M2 17l10 5 10-5" />
                  <path d="M2 12l10 5 10-5" />
                </svg>
              </span>
              <span>Lecture & Meeting AI</span>
            </a>

            <nav className="topbar-nav">
              <a href="/lectures/demo-meeting" className="nav-pill">
                Örnek Toplantı
              </a>
              <a href="/lectures/demo" className="nav-pill">
                Örnek Ders
              </a>
              <a
                href="https://github.com/suleymanssardogan/lecture-assistant"
                target="_blank"
                rel="noreferrer"
                className="pill-blue"
              >
                GitHub ↗
              </a>
            </nav>
          </div>
        </header>
        <main className="container main-content">{children}</main>
      </body>
    </html>
  );
}
