import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function fmtNum(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toFixed(digits);
}

export function fmtPct(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${v.toFixed(digits)}%`;
}

export function ratingColorClass(score: number | null | undefined): string {
  if (score === null || score === undefined) return "text-slate-400";
  if (score >= 7.8) return "text-emerald-500 dark:text-emerald-400";
  if (score >= 6.8) return "text-sky-600 dark:text-sky-400";
  if (score >= 5.8) return "text-amber-600 dark:text-amber-400";
  return "text-rose-500 dark:text-rose-400";
}

export function roleBadgeClass(role: string): string {
  switch (role) {
    case "Batter":
    case "Finisher":
      return "bg-sky-500/10 text-sky-600 dark:text-sky-300 border-sky-500/25";
    case "Bowler":
      return "bg-rose-500/10 text-rose-600 dark:text-rose-300 border-rose-500/25";
    case "All-Rounder":
    case "Batting All-Rounder":
      return "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/25";
    case "Wicketkeeper-Batter":
      return "bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/25";
    default:
      return "bg-slate-500/10 text-slate-600 dark:text-slate-300 border-slate-500/25";
  }
}

export const TEAM_COLOR_MAP: Record<string, string> = {
  MI: "#0062cc",
  CSK: "#eab308",
  RCB: "#dc2626",
  KKR: "#7c3aed",
  SRH: "#f97316",
  GT: "#0f766e",
  DC: "#2563eb",
  RR: "#db2777",
  PBKS: "#ef4444",
  LSG: "#06b6d4",
};
