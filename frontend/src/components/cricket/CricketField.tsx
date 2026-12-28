"use client";

import React from "react";
import type { XIPlayer } from "@/lib/types";
import { fmtNum } from "@/lib/utils";

// Normalized field coordinates (percent) for 11 tactical slots around a cricket oval
const SLOT_COORDS: Array<{ x: number; y: number }> = [
  { x: 43, y: 17 }, // 1. Opener
  { x: 57, y: 17 }, // 2. Opener
  { x: 29, y: 31 }, // 3. #3
  { x: 50, y: 36 }, // 4. #4
  { x: 71, y: 31 }, // 5. #5
  { x: 21, y: 52 }, // 6. #6 Finisher
  { x: 50, y: 54 }, // 7. #7 AR
  { x: 79, y: 52 }, // 8. #8
  { x: 30, y: 74 }, // 9. Bowler
  { x: 50, y: 82 }, // 10. Bowler
  { x: 70, y: 74 }, // 11. Bowler
];

export function CricketField({
  players,
  captainId,
  wkId,
  impactPlayer,
}: {
  players: XIPlayer[];
  captainId?: number | null;
  wkId?: number | null;
  impactPlayer?: XIPlayer | null;
}) {
  return (
    <div className="relative w-full aspect-[16/11] min-h-[380px] rounded-2xl overflow-hidden border border-emerald-500/25 bg-gradient-to-b from-emerald-950 via-emerald-900 to-emerald-950 shadow-inner">
      {/* Subtle grass mowing rings & boundary SVG */}
      <svg viewBox="0 0 800 550" className="absolute inset-0 w-full h-full">
        <defs>
          <radialGradient id="pitchGlow" cx="50%" cy="50%" r="55%">
            <stop offset="0%" stopColor="#10b981" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#022c22" stopOpacity="0.05" />
          </radialGradient>
        </defs>
        <rect width="800" height="550" fill="url(#pitchGlow)" />
        {/* Outer boundary rope */}
        <ellipse cx="400" cy="275" rx="350" ry="240" fill="none" stroke="rgba(255,255,255,0.28)" strokeWidth="2.5" strokeDasharray="8 6" />
        {/* 30-yard inner circle */}
        <ellipse cx="400" cy="275" rx="185" ry="135" fill="rgba(16,185,129,0.08)" stroke="rgba(255,255,255,0.25)" strokeWidth="1.5" strokeDasharray="5 5" />
        {/* Center pitch strip */}
        <rect x="383" y="218" width="34" height="114" rx="4" fill="#d6c096" fillOpacity="0.45" stroke="rgba(255,255,255,0.35)" strokeWidth="1" />
        {/* Crease markings */}
        <line x1="378" y1="234" x2="422" y2="234" stroke="rgba(255,255,255,0.7)" strokeWidth="1.5" />
        <line x1="378" y1="316" x2="422" y2="316" stroke="rgba(255,255,255,0.7)" strokeWidth="1.5" />
      </svg>

      {/* Player markers */}
      {players.slice(0, 11).map((p, idx) => {
        const c = SLOT_COORDS[idx] || { x: 50, y: 50 };
        const isCap = captainId === p.id;
        const isWk = wkId === p.id;
        const surname = p.official_name.split(" ").slice(-1)[0];
        return (
          <div
            key={p.id}
            style={{ left: `${c.x}%`, top: `${c.y}%` }}
            className="absolute -translate-x-1/2 -translate-y-1/2 flex flex-col items-center group"
          >
            <div className="relative flex items-center justify-center w-9 h-9 rounded-full bg-slate-950/90 border-2 border-emerald-400/80 text-white text-xs font-bold shadow-lg group-hover:scale-110 transition-transform">
              {idx + 1}
              {isCap && (
                <span className="absolute -top-2 -left-2 px-1 py-0 rounded bg-amber-400 text-slate-950 text-[9px] font-extrabold leading-tight">
                  C
                </span>
              )}
              {isWk && (
                <span className="absolute -top-2 -right-2 px-1 py-0 rounded bg-sky-400 text-slate-950 text-[9px] font-extrabold leading-tight">
                  WK
                </span>
              )}
              {p.is_overseas && (
                <span className="absolute -bottom-1.5 right-0 px-1 py-0 rounded bg-rose-500 text-white text-[8px] font-bold leading-tight">
                  OS
                </span>
              )}
            </div>
            <div className="mt-1 px-2 py-0.5 rounded-md bg-slate-950/85 border border-white/10 text-[11px] font-medium text-white whitespace-nowrap shadow">
              {surname}{" "}
              <span className="text-emerald-400 font-semibold tabular-nums">{fmtNum(p.overall_rating, 1)}</span>
            </div>
          </div>
        );
      })}

      {/* Impact Player Badge */}
      {impactPlayer && (
        <div className="absolute bottom-3 left-3 px-3 py-1.5 rounded-lg bg-slate-950/85 border border-amber-400/40 text-xs text-white flex items-center gap-2 backdrop-blur">
          <span className="text-[10px] font-bold uppercase tracking-wider text-amber-400">Impact Sub</span>
          <span className="font-medium">{impactPlayer.official_name}</span>
          {impactPlayer.is_overseas && <span className="text-[9px] px-1 rounded bg-rose-500/80 font-bold">OS</span>}
          <span className="text-emerald-400 font-semibold tabular-nums">{fmtNum(impactPlayer.overall_rating, 1)}</span>
        </div>
      )}
    </div>
  );
}
