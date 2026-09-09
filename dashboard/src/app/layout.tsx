import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "SIMON Vision",
  description: "Retail vision analytics — rollup metrics dashboard",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <header
          className="border-b"
          style={{ borderColor: "var(--border)", background: "var(--surface-1)" }}
        >
          <nav className="max-w-6xl mx-auto px-5 h-12 flex items-center gap-6">
            <span className="font-semibold text-ink-1">SIMON Vision</span>
            <Link href="/" className="text-sm text-ink-2 hover:text-ink-1">
              Overview
            </Link>
            <Link href="/occupancy" className="text-sm text-ink-2 hover:text-ink-1">
              Occupancy
            </Link>
            <Link href="/trends" className="text-sm text-ink-2 hover:text-ink-1">
              Trends
            </Link>
            <Link href="/zones" className="text-sm text-ink-2 hover:text-ink-1">
              Zone editor
            </Link>
            <Link href="/cameras" className="text-sm text-ink-2 hover:text-ink-1">
              Cameras
            </Link>
          </nav>
        </header>
        <main className="max-w-6xl mx-auto px-5 py-6 w-full flex-1">{children}</main>
      </body>
    </html>
  );
}
