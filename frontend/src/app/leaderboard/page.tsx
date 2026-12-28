"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import type { EvaluationSnapshot } from "@/lib/types";
import { TEAM_COLOR_MAP } from "@/lib/utils";

export default function LeaderboardPage() {
  const [evalData, setEvalData] = useState<EvaluationSnapshot | null>(null);
  const [expanded, setExpanded] = useState<number | null>(null);

  useEffect(() => {
    api.latestEvaluation().then((d) => {
      setEvalData(d);
      setExpanded(d.teams[0]?.team_id || null);
    }).catch(() => {});
  }, []);

  if (!evalData) return <div className="h-96 rounded-2xl bg-[var(--surface-muted)] animate-pulse" />;

  const vr = evalData.verification_report;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Squad Leaderboard</h1>
          <p className="text-sm text-[var(--text-muted)]">
            {evalData.session_name} · Methodology {evalData.methodology_version} · Snapshot #{evalData.id}
            {evalData.is_sample_demo && " (Real IPL Data Demo)"}
          </p>
        </div>
        <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-semibold border bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/25">
          <ShieldCheck className="h-4 w-4" />
          Verification: {vr.overall_status.toUpperCase()}
        </div>
      </div>

      {/* Close-margin Tie-Breaker Audit Card */}
      {vr.close_margin_triggered && vr.tie_breaker_comparison.length > 0 && (
        <div className="card-surface p-5 border-amber-500/35 bg-amber-500/5 space-y-3">
          <div className="flex items-center gap-2 text-amber-600 dark:text-amber-400 font-semibold text-sm">
            <AlertTriangle className="h-4 w-4" />
            Close-Margin Tactical Audit Triggered (Top-2 Margin: {vr.top2_margin?.toFixed(2)} pts &lt; 3.00 pts)
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
                  <th className="py-1.5 pr-2 font-medium">Tie-Breaker Criterion</th>
                  <th className="py-1.5 px-2 text-right font-medium">{vr.tie_breaker_comparison[0].top1_code}</th>
                  <th className="py-1.5 px-2 text-right font-medium">{vr.tie_breaker_comparison[0].top2_code}</th>
                  <th className="py-1.5 pl-2 text-right font-medium">Edge</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {vr.tie_breaker_comparison.map((row) => (
                  <tr key={row.criterion}>
                    <td className="py-1.5 pr-2 font-medium">{row.criterion}</td>
                    <td className="py-1.5 px-2 text-right tabular-nums">{row.top1_value.toFixed(2)}</td>
                    <td className="py-1.5 px-2 text-right tabular-nums">{row.top2_value.toFixed(2)}</td>
                    <td className="py-1.5 pl-2 text-right font-bold text-emerald-500">{row.edge}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Expandable Team Cards */}
      <div className="space-y-3">
        {evalData.teams.map((t) => {
          const isOpen = expanded === t.team_id;
          const color = TEAM_COLOR_MAP[t.team_code] || "#10b981";
          const simTeam = evalData.simulation_results?.teams.find((s) => s.team_id === t.team_id);
          return (
            <div key={t.team_id} className="card-surface overflow-hidden">
              <button
                onClick={() => setExpanded(isOpen ? null : t.team_id)}
                className="w-full p-4 sm:p-5 flex items-center justify-between gap-4 text-left hover:bg-[var(--surface-muted)]/40 transition-colors"
              >
                <div className="flex items-center gap-4 min-w-0">
                  <div className="w-8 h-8 rounded-lg flex items-center justify-center text-sm font-bold text-white shrink-0" style={{ backgroundColor: color }}>
                    #{t.rank}
                  </div>
                  <div className="min-w-0">
                    <div className="font-semibold text-base flex flex-wrap items-center gap-2">
                      {t.team_name}
                      <span className="text-xs font-normal text-[var(--text-muted)]">({t.team_code})</span>
                      {t.is_legal_xi ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 shrink-0" />
                      ) : (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-500 font-semibold">PROVISIONAL</span>
                      )}
                    </div>
                    <div className="text-xs text-[var(--text-muted)] mt-0.5 truncate">
                      Best: {t.tactical_summary.strengths.slice(0, 2).join(" · ")}
                    </div>
                    {!t.is_legal_xi && (t.tactical_summary.eligibility_warnings || []).length > 0 && (
                      <div className="text-[10px] text-amber-500 mt-0.5">
                        {(t.tactical_summary.eligibility_warnings || []).join(" · ")}
                      </div>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-5 shrink-0">
                  {simTeam && (
                    <div className="hidden sm:block text-right text-xs">
                      <div className="font-semibold tabular-nums text-sky-500">{simTeam.win_probability_pct.toFixed(1)}%</div>
                      <div className="text-[10px] text-[var(--text-muted)]">Win Prob</div>
                    </div>
                  )}
                  <div className="hidden md:block text-right text-xs">
                    <div className="font-semibold tabular-nums">{(t.confidence_score * 100).toFixed(0)}%</div>
                    <div className="text-[10px] text-[var(--text-muted)]">Confidence</div>
                  </div>
                  <div className="text-right">
                    <div className="text-2xl font-bold tabular-nums text-emerald-500">{t.total_score.toFixed(2)}</div>
                    <div className="text-[10px] text-[var(--text-muted)]">/ 100 pts</div>
                  </div>
                  {isOpen ? <ChevronUp className="h-4 w-4 text-[var(--text-muted)]" /> : <ChevronDown className="h-4 w-4 text-[var(--text-muted)]" />}
                </div>
              </button>

              {isOpen && (
                <div className="px-5 pb-5 pt-2 border-t border-[var(--border)] bg-[var(--surface-muted)]/20 space-y-4">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {Object.entries(t.category_scores).map(([k, c]) => (
                      <div key={k} className="p-3 rounded-xl bg-[var(--surface)] border border-[var(--border)] space-y-1.5">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-semibold">{c.label}</span>
                          <span className="font-bold tabular-nums text-emerald-500">{c.score.toFixed(2)} / {c.max_score.toFixed(0)}</span>
                        </div>
                        <div className="w-full h-1.5 rounded-full bg-[var(--surface-muted)] overflow-hidden">
                          <div className="h-full rounded-full" style={{ width: `${Math.min(100, c.pct)}%`, backgroundColor: color }} />
                        </div>
                        <div className="text-[11px] text-[var(--text-muted)] leading-snug">{c.explanation}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
