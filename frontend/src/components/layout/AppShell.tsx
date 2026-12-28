"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, AlertTriangle, Moon, Sun } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [dark, setDark] = useState(true);
  const [backendWarning, setBackendWarning] = useState<string | null>(null);

  useEffect(() => {
    const saved = typeof window !== "undefined" ? localStorage.getItem("ipl-si-theme") : null;
    const isDark = saved ? saved === "dark" : true;
    setDark(isDark);
    document.documentElement.classList.toggle("dark", isDark);
  }, []);

  useEffect(() => {
    let active = true;
    api
      .health()
      .then((h) => {
        if (!active) return;
        if (!h.db_ok) {
          setBackendWarning("Connected to backend API, but its database is unavailable. Check DATABASE_URL and backend logs.");
        } else if (h.data_ready === false) {
          setBackendWarning("Backend API is connected, but the player database is empty. Run backend/scripts/ensure_data.py to ingest verified Cricsheet data.");
        } else {
          setBackendWarning(null);
        }
      })
      .catch((err) => {
        if (!active) return;
        setBackendWarning(err instanceof Error ? err.message : "Backend API unreachable.");
      });
    return () => {
      active = false;
    };
  }, []);

  const toggleTheme = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem("ipl-si-theme", next ? "dark" : "light");
  };

  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg)] text-[var(--text)]">
      {/* Minimal, uncluttered top header — zero sidebar */}
      <header className="sticky top-0 z-30 h-15 px-4 sm:px-6 border-b border-[var(--border)] bg-[var(--surface)]/90 backdrop-blur no-print">
        <div className="max-w-5xl mx-auto h-full flex items-center justify-between gap-4">
          <Link href="/" className="flex items-center gap-2.5 shrink-0">
            <div className="h-8 w-8 rounded-lg bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center text-emerald-500">
              <Activity className="h-4 w-4" />
            </div>
            <span className="font-semibold text-sm sm:text-[15px] tracking-tight">
              IPL Squad Analyser
            </span>
          </Link>

          <div className="flex items-center gap-1.5 sm:gap-2">
            <Link
              href="/"
              className={cn(
                "px-2.5 py-1.5 rounded-lg text-xs font-medium transition-colors",
                pathname === "/"
                  ? "bg-emerald-500/12 text-emerald-600 dark:text-emerald-400"
                  : "text-[var(--text-muted)] hover:text-[var(--text)] hover:bg-[var(--surface-muted)]"
              )}
            >
              Analyse
            </Link>
            <Link
              href="/players"
              className={cn(
                "px-2.5 py-1.5 rounded-lg text-xs font-medium transition-colors",
                pathname.startsWith("/players")
                  ? "bg-emerald-500/12 text-emerald-600 dark:text-emerald-400"
                  : "text-[var(--text-muted)] hover:text-[var(--text)] hover:bg-[var(--surface-muted)]"
              )}
            >
              Players
            </Link>
            <Link
              href="/research"
              className={cn(
                "hidden sm:inline-flex px-2.5 py-1.5 rounded-lg text-xs font-medium transition-colors",
                pathname.startsWith("/research")
                  ? "bg-emerald-500/12 text-emerald-600 dark:text-emerald-400"
                  : "text-[var(--text-muted)] hover:text-[var(--text)] hover:bg-[var(--surface-muted)]"
              )}
            >
              Sources & Accuracy
            </Link>
            <button
              onClick={toggleTheme}
              aria-label="Toggle dark mode"
              className="ml-1 p-2 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] transition-colors"
            >
              {dark ? <Sun className="h-3.5 w-3.5 text-amber-400" /> : <Moon className="h-3.5 w-3.5 text-slate-600" />}
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1 w-full max-w-5xl mx-auto px-4 sm:px-6 py-8 sm:py-10">
        {backendWarning && (
          <div className="mb-6 p-3.5 rounded-xl border border-amber-500/35 bg-amber-500/10 text-amber-700 dark:text-amber-300 text-xs flex items-start gap-2.5">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
            <div className="leading-relaxed">
              <strong className="font-semibold">Backend connection issue: </strong>
              {backendWarning}
            </div>
          </div>
        )}
        {children}
      </main>

      <footer className="border-t border-[var(--border)] py-5 px-4 text-center text-[11px] text-[var(--text-muted)] no-print">
        Verified cricket data from Cricsheet ODC-By 1.0 · Fixed 100-point methodology (IPL-SI-v1.0) · No fabricated statistics
      </footer>
    </div>
  );
}
