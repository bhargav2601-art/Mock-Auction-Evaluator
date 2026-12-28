"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import type { EvaluationSnapshot } from "@/lib/types";
import { CricketField } from "@/components/cricket/CricketField";
import { fmtNum, roleBadgeClass } from "@/lib/utils";

const MODE_LABELS: Array<{ key: string; label: string }> = [
  { key: "balanced", label: "Balanced XI" },
  { key: "batting_heavy", label: "Batting-Heavy" },
  { key: "bowling_heavy", label: "Bowling-Heavy" },
  { key: "spin_friendly", label: "Spin-Friendly" },
  { key: "pace_friendly", label: "Pace-Friendly" },
  { key: "bat_first", label: "Bat-First" },
  { key: "bowl_first", label: "Bowl-First" },
];

export default function PlayingXIPage() {
  const [evalData, setEvalData] = useState<EvaluationSnapshot | null>(null);
  const [teamCode, setTeamCode] = useState<string>("");
  const [mode, setMode] = useState<string>("balanced");

  useEffect(() => {
    api.latestEvaluation().then((d) => {
      setEvalData(d);
      setTeamCode(d.teams[0]?.team_code || "");
    }).catch(() => {});
  }, []);

  if (!evalData) return <div className="h-96 rounded-2xl bg-[var(--surface-muted)] animate-pulse" />;

  const team = evalData.teams.find((t) => t.team_code === teamCode) || evalData.teams[0];
  const xiRes = team?.playing_xis[mode] || team?.playing_xis.balanced;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Playing XI Builder & OR-Tools Optimizer</h1>
          <p className="text-sm text-[var(--text-muted)]">
            Deterministic CP-SAT constraint optimization enforcing overseas limits, keeper cover, bowling depth, and BCCI Impact Player rules.
          </p>
        </div>
        <select
          value={teamCode}
          onChange={(e) => setTeamCode(e.target.value)}
          className="px-3 py-2 rounded-lg text-sm bg-[var(--surface)] border border-[var(--border)] font-medium"
        >
          {evalData.teams.map((t) => (
            <option key={t.team_code} value={t.team_code}>
              #{t.rank} {t.team_name} ({t.total_score.toFixed(2)}/100)
            </option>
          ))}
        </select>
      </div>

      {/* 7 Tactical Combinations */}
      <div className="flex flex-wrap gap-2">
        {MODE_LABELS.map((m) => (
          <button
            key={m.key}
            onClick={() => setMode(m.key)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
              mode === m.key
                ? "bg-emerald-600 text-white border-emerald-500"
                : "bg-[var(--surface)] border-[var(--border)] text-[var(--text-muted)] hover:text-[var(--text)]"
            }`}
          >
            {m.label}
          </button>
        ))}
      </div>

      {xiRes && (
        <>
          {/* Compliance Status Strip */}
          <div className="card-surface p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex flex-wrap items-center gap-4">
              <span className={`inline-flex items-center gap-1.5 font-semibold ${xiRes.is_legal ? "text-emerald-500" : "text-rose-500"}`}>
                {xiRes.is_legal ? <CheckCircle2 className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}
                {xiRes.is_legal ? "Legal Playing XI" : "Constraint Violation"} ({xiRes.solver_status})
              </span>
              <span>Overseas: <strong>{xiRes.overseas_count}/{xiRes.overseas_limit ?? 4}</strong></span>
              <span>Bowling Options: <strong>{xiRes.bowling_options_count}</strong></span>
              <span>Avg Starter Rating: <strong className="text-emerald-500 tabular-nums">{fmtNum(xiRes.xi_avg_rating, 2)}/10</strong></span>
            </div>
            {xiRes.impact_rule_note && <span className="text-[var(--text-muted)]">{xiRes.impact_rule_note}</span>}
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
            {/* Field Visual */}
            <div className="xl:col-span-7 space-y-4">
              <CricketField
                players={xiRes.playing_xi}
                captainId={xiRes.captain?.id}
                wkId={xiRes.wicketkeeper?.id}
                impactPlayer={xiRes.best_impact_player}
              />

              {/* Bowling Over Distribution */}
              {xiRes.bowling_distribution && xiRes.bowling_distribution.length > 0 && (
                <div className="card-surface p-4 space-y-2.5">
                  <div className="text-sm font-semibold flex items-center gap-2">
                    <ShieldCheck className="h-4 w-4 text-emerald-500" />
                    Projected 20-Over Bowling Allocation
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                    {xiRes.bowling_distribution.map((b) => (
                      <div key={b.player_id} className="p-2.5 rounded-lg bg-[var(--surface-muted)] border border-[var(--border)] text-xs">
                        <div className="font-medium truncate">{b.name}</div>
                        <div className="flex items-center justify-between text-[var(--text-muted)] mt-1">
                          <span>{b.overs} overs</span>
                          <span className="text-emerald-500 font-semibold tabular-nums">{b.bowling_rating.toFixed(1)}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Batting Order + Impact Options + Strong Exclusions */}
            <div className="xl:col-span-5 space-y-4">
              <div className="card-surface p-4">
                <h2 className="text-sm font-semibold mb-3">Batting Order (1–11)</h2>
                <div className="divide-y divide-[var(--border)]">
                  {xiRes.playing_xi.map((p, idx) => (
                    <Link key={p.id} href={`/players/${p.id}`} className="flex items-center justify-between py-2 hover:bg-[var(--surface-muted)]/60 rounded px-1">
                      <div className="flex items-center gap-2.5 min-w-0">
                        <span className="w-5 text-xs font-bold text-[var(--text-muted)] tabular-nums">{idx + 1}</span>
                        <div className="min-w-0">
                          <div className="text-xs font-medium truncate flex items-center gap-1.5">
                            {p.official_name}
                            {xiRes.captain?.id === p.id && <span className="text-[9px] px-1 rounded bg-amber-400 text-slate-950 font-bold">C</span>}
                            {xiRes.wicketkeeper?.id === p.id && <span className="text-[9px] px-1 rounded bg-sky-500/20 text-sky-400 font-bold">WK</span>}
                            {p.is_overseas && <span className="text-[9px] px-1 rounded bg-rose-500/20 text-rose-400 font-bold">OS</span>}
                          </div>
                          <span className={`text-[10px] px-1.5 py-0 rounded-full border ${roleBadgeClass(p.primary_role)}`}>{p.primary_role}</span>
                        </div>
                      </div>
                      <span className="text-xs font-bold tabular-nums text-emerald-500">{fmtNum(p.overall_rating, 2)}</span>
                    </Link>
                  ))}
                </div>
              </div>

              <div className="card-surface p-4 space-y-2.5">
                <h3 className="text-sm font-semibold">Impact Player Candidates & Strong Exclusions</h3>
                {xiRes.impact_player_options.slice(0, 3).map((imp) => (
                  <div key={imp.id} className="p-2.5 rounded-lg bg-amber-500/8 border border-amber-500/25 text-xs">
                    <div className="flex justify-between font-medium">
                      <span>{imp.official_name} {imp.is_overseas ? "(OS)" : "(IND)"}</span>
                      <span className="text-emerald-500 tabular-nums">{fmtNum(imp.overall_rating, 2)}</span>
                    </div>
                    <div className="text-[11px] text-[var(--text-muted)] mt-0.5">{imp.impact_use_case}</div>
                  </div>
                ))}
                {xiRes.strong_excluded_players.length > 0 && (
                  <div className="pt-2 border-t border-[var(--border)] space-y-1.5">
                    <div className="text-[11px] font-semibold text-[var(--text-muted)]">Strong Players Unable to Fit Legal XI</div>
                    {xiRes.strong_excluded_players.slice(0, 3).map((ex) => (
                      <div key={ex.id} className="text-[11px] flex justify-between gap-2">
                        <span className="font-medium truncate">{ex.official_name} ({fmtNum(ex.overall_rating, 2)})</span>
                        <span className="text-rose-400 truncate max-w-[55%] text-right">{ex.exclusion_reason}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
