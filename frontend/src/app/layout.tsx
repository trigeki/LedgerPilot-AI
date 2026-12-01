import type { Metadata } from "next";
import Link from "next/link";

import { Nav } from "@/components/Nav";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "LedgerPilot AI", template: "%s · LedgerPilot AI" },
  description: "Open-source AI-assisted bookkeeping with deterministic calculations and human review.",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:shadow">
          Skip to main content
        </a>
        <div className="mx-auto flex min-h-screen max-w-[1400px] flex-col lg:flex-row">
          <header className="border-b border-slate-200 bg-white px-4 py-4 lg:sticky lg:top-0 lg:h-screen lg:w-60 lg:shrink-0 lg:border-b-0 lg:border-r">
            <Link href="/" className="mb-4 flex items-center gap-2 px-2">
              <span aria-hidden="true" className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-700 text-sm font-bold text-white">
                LP
              </span>
              <span className="text-base font-semibold text-slate-900">LedgerPilot AI</span>
            </Link>
            <Nav />
            <p className="mt-6 hidden px-2 text-xs leading-relaxed text-slate-600 lg:block">
              AI suggestions are reviewed against deterministic checks. Not tax, legal or accounting advice.
            </p>
          </header>
          <main id="main" className="min-w-0 flex-1 px-4 py-6 sm:px-8">
            {children}
          </main>
        </div>
      </body>
    </html>
  );
}
