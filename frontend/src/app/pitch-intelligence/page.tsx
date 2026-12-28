"use client";

import React, { useEffect, useState } from "react";
import { Compass } from "lucide-react";
import { api } from "@/lib/api";
import type { EvaluationSnapshot } from "@/lib/types";
import { TEAM_COLOR_MAP } from "@/lib/utils";

export default function PitchIntelligencePage() {
  const [evalData, setEvalData] = useState<EvaluationSnapshot | null>(null);
  const [venues, setVenues] = useState<Array<{ id: number; name: string; city: string | null; matches_count: number; avg_first_innings_score: number | null; chase_win_pct: number | null; pp_run_rate: number | null; mid_run_rate: number | null; death_run_rate: number | null; profile_tag: string | null }>>([]);
  const [cond, setCond] = useState("neutral_ipl");

  useEffect(() => {
    api.latestEvaluation().then(setEvalData).catch(() => {});
    api.venues().then((r) => setVenues(r.items)).catch(() => {});
  }, []);

  if (!evalData || !evalData.pitch_rankings) return <div className="h-96 rounded-2xl bg-[var(--surface-muted)] animate-pulse" />;

  const condEntries = Object.values(evalData.teams[0]?.pitch_ratings || {});
  const selectedMeta = condEntries.find((c) => c.code === cond) || condEntries[0];
  const rankings = evalData.pitch_rankings[cond] || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Pitch & Conditions Intelligence</h1>
        <p className="text-sm text-[var(--text-muted)]">
          Evaluate every franchise across all 10 mandatory match environments, distinguishing historical phase benchmarks from hypothetical scenarios.
        </p>
      </div>

      {/* 10 Condition Selector Pills */}
      <div className="flex flex-wrap gap-2">
        {condEntries.map((c) => (
          <button
            key={c.code}
            onClick={() => setCond(c.code)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
              cond === c.code
                ? "bg-emerald-600 text-white border-emerald-500"
                : "bg-[var(--surface)] border-[var(--border)] text-[var(--text-muted)] hover:text-[var(--text)]"
            }`}
          >
            {c.name}
          </button>
        ))}
      </div>

      {selectedMeta && (
        <div className="card-surface p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="space-y-1">
            <div className="flex items-center gap-2 font-semibold text-base">
              <Compass className="h-4 w-4 text-emerald-500" />
              {selectedMeta.name}
            </div>
            <p className="text-xs text-[var(--text-muted)]">{selectedMeta.description}</p>
          </div>
          <div className="text-[11px] px-2.5 py-1 rounded-full border border-[var(--border)] bg-[var(--surface-muted)] capitalize shrink-0">
            {selectedMeta.evidence_type.replaceAll("_", " ")}
          </div>
        </div>
      )}

      {/* Rankings for Selected Condition */}
      <div className="card-surface p-5 overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
              <th className="py-2 pr-2 font-medium">Rank</th>
              <th className="py-2 px-2 font-medium">Team</th>
              <th className="py-2 px-2 text-right font-medium">Condition Score</th>
              <th className="py-2 px-2 font-medium">Best XI Mode</th>
              <th className="py-2 px-2 font-medium">Tactical Advantages</th>
              <th className="py-2 pl-2 font-medium">Vulnerabilities</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {rankings.map((r) => (
              <tr key={r.team_code}>
                <td className="py-3 pr-2 font-bold tabular-nums">#{r.rank}</td>
                <td className="py-3 px-2 font-semibold">
                  <span className="inline-block h-2.5 w-2.5 rounded-full mr-2" style={{ backgroundColor: TEAM_COLOR_MAP[r.team_code] || "#10b981" }} />
                  {r.team_name} ({r.team_code})
                </td>
                <td className="py-3 px-2 text-right font-bold tabular-nums text-emerald-500 text-sm">{r.score_10.toFixed(2)}/10</td>
                <td className="py-3 px-2 capitalize text-[var(--text-muted)]">{r.recommended_xi_mode.replace("_", " ")}</td>
                <td className="py-3 px-2 text-emerald-600 dark:text-emerald-400">{r.advantages.join(", ")}</td>
                <td className="py-3 pl-2 text-amber-600 dark:text-amber-400">{r.disadvantages.join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Real Historical Indian Venues */}
      <div className="card-surface p-5 overflow-x-auto space-y-3">
        <div>
          <h2 className="text-base font-semibold">Historical Indian Venue Profiles (Cricsheet ODC-By)</h2>
          <p className="text-xs text-[var(--text-muted)]">Measured directly from completed T20 matches with ≥10 games hosted.</p>
        </div>
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
              <th className="py-2 pr-2 font-medium">Venue</th>
              <th className="py-2 px-2 text-right font-medium">Matches</th>
              <th className="py-2 px-2 text-right font-medium">Avg 1st Inn</th>
              <th className="py-2 px-2 text-right font-medium">Chase Win%</th>
              <th className="py-2 px-2 text-right font-medium">PP RR</th>
              <th className="py-2 px-2 text-right font-medium">Mid RR</th>
              <th className="py-2 px-2 text-right font-medium">Death RR</th>
              <th className="py-2 pl-2 font-medium">Tag</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {venues.map((v) => (
              <tr key={v.id}>
                <td className="py-2 pr-2 font-medium">{v.name}</td>
                <td className="py-2 px-2 text-right tabular-nums">{v.matches_count}</td>
                <td className="py-2 px-2 text-right tabular-nums font-semibold">{v.avg_first_innings_score ?? "—"}</td>
                <td className="py-2 px-2 text-right tabular-nums">{v.chase_win_pct ? `${v.chase_win_pct}%` : "—"}</td>
                <td className="py-2 px-2 text-right tabular-nums">{v.pp_run_rate ?? "—"}</td>
                <td className="py-2 px-2 text-right tabular-nums">{v.mid_run_rate ?? "—"}</td>
                <td className="py-2 px-2 text-right tabular-nums">{v.death_run_rate ?? "—"}</td>
                <td className="py-2 pl-2 capitalize text-[var(--text-muted)]">{v.profile_tag?.replace("_", " ") || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
