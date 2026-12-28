"use client";

import React, { useEffect, useState } from "react";
import { Download, Printer, ShieldCheck, Trophy } from "lucide-react";
import { api, API_BASE } from "@/lib/api";
import type { EvaluationSnapshot } from "@/lib/types";

export default function ReportPage() {
  const [evalData, setEvalData] = useState<EvaluationSnapshot | null>(null);

  useEffect(() => {
    api.latestEvaluation().then(setEvalData).catch(() => {});
  }, []);

  if (!evalData) return <div className="h-96 rounded-2xl bg-[var(--surface-muted)] animate-pulse" />;

  const winner = evalData.teams[0];
  const runnerUp = evalData.teams[1];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 no-print">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Final Evaluation Report</h1>
          <p className="text-sm text-[var(--text-muted)]">
            Immutable snapshot #{evalData.id} · Data cutoff {evalData.statistical_cutoff_date || "Latest"} · Squad Hash <code className="text-xs">{evalData.frozen_squad_hash}</code>
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a
            href={`${API_BASE}/api/evaluations/${evalData.id}/export/csv`}
            className="px-3.5 py-2 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs font-medium inline-flex items-center gap-1.5"
          >
            <Download className="h-3.5 w-3.5" /> Export CSV
          </a>
          <a
            href={`${API_BASE}/api/evaluations/${evalData.id}/export/pdf`}
            className="px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium inline-flex items-center gap-1.5"
          >
            <Download className="h-3.5 w-3.5" /> Download PDF
          </a>
          <button
            onClick={() => window.print()}
            className="px-3.5 py-2 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs font-medium inline-flex items-center gap-1.5"
          >
            <Printer className="h-3.5 w-3.5" /> Print
          </button>
        </div>
      </div>

      {/* Verdict Banner */}
      <div className="card-surface p-6 space-y-3 border-emerald-500/30">
        <div className="flex items-center gap-2 text-emerald-500 text-xs font-semibold uppercase tracking-wider">
          <Trophy className="h-4 w-4" />
          Executive Verdict — {evalData.session_name}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/25">
            <div className="text-xs text-[var(--text-muted)]">Champion Squad (#1)</div>
            <div className="text-2xl font-bold mt-0.5">{winner.team_name}</div>
            <div className="text-lg font-bold text-emerald-500 tabular-nums">{winner.total_score.toFixed(2)} / 100</div>
          </div>
          {runnerUp && (
            <div className="p-4 rounded-xl bg-[var(--surface-muted)] border border-[var(--border)]">
              <div className="text-xs text-[var(--text-muted)]">Runner-Up (#2)</div>
              <div className="text-2xl font-bold mt-0.5">{runnerUp.team_name}</div>
              <div className="text-lg font-bold tabular-nums">{runnerUp.total_score.toFixed(2)} / 100</div>
            </div>
          )}
        </div>
        {evalData.ai_summary && (
          <p className="text-sm text-[var(--text-muted)] leading-relaxed pt-1">{evalData.ai_summary.narrative}</p>
        )}
      </div>

      {/* Comparative Scorecard */}
      <div className="card-surface p-5 overflow-x-auto space-y-3">
        <h2 className="text-base font-semibold">Comparative 100-Point Scorecard</h2>
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
              <th className="py-2 pr-2">#</th>
              <th className="py-2 px-2">Team</th>
              <th className="py-2 px-2 text-right">Total</th>
              <th className="py-2 px-1 text-right">Top</th>
              <th className="py-2 px-1 text-right">Mid</th>
              <th className="py-2 px-1 text-right">Fin</th>
              <th className="py-2 px-1 text-right">PP</th>
              <th className="py-2 px-1 text-right">MidB</th>
              <th className="py-2 px-1 text-right">Death</th>
              <th className="py-2 px-1 text-right">AR</th>
              <th className="py-2 px-1 text-right">Form</th>
              <th className="py-2 px-1 text-right">Bal</th>
              <th className="py-2 px-1 text-right">B/I</th>
              <th className="py-2 pl-2 text-right">Win%</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {evalData.teams.map((t) => {
              const cs = t.category_scores;
              const sim = evalData.simulation_results?.teams.find((s) => s.team_id === t.team_id);
              return (
                <tr key={t.team_id}>
                  <td className="py-2 pr-2 font-bold tabular-nums">{t.rank}</td>
                  <td className="py-2 px-2 font-semibold">{t.team_code}</td>
                  <td className="py-2 px-2 text-right font-bold tabular-nums text-emerald-500">{t.total_score.toFixed(2)}</td>
                  <td className="py-2 px-1 text-right tabular-nums">{cs.top_order_batting.score.toFixed(1)}</td>
                  <td className="py-2 px-1 text-right tabular-nums">{cs.middle_order_batting.score.toFixed(1)}</td>
                  <td className="py-2 px-1 text-right tabular-nums">{cs.finishing_ability.score.toFixed(1)}</td>
                  <td className="py-2 px-1 text-right tabular-nums">{cs.powerplay_bowling.score.toFixed(1)}</td>
                  <td className="py-2 px-1 text-right tabular-nums">{cs.middle_overs_bowling.score.toFixed(1)}</td>
                  <td className="py-2 px-1 text-right tabular-nums">{cs.death_bowling.score.toFixed(1)}</td>
                  <td className="py-2 px-1 text-right tabular-nums">{cs.all_rounders.score.toFixed(1)}</td>
                  <td className="py-2 px-1 text-right tabular-nums">{cs.recent_t20_form.score.toFixed(1)}</td>
                  <td className="py-2 px-1 text-right tabular-nums">{cs.team_balance_flexibility.score.toFixed(1)}</td>
                  <td className="py-2 px-1 text-right tabular-nums">{cs.bench_impact_player.score.toFixed(1)}</td>
                  <td className="py-2 pl-2 text-right tabular-nums font-medium">{sim ? `${sim.win_probability_pct.toFixed(1)}%` : "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Optimal Playing XIs */}
      <div className="card-surface p-5 space-y-3">
        <h2 className="text-base font-semibold">Verified Legal Playing XIs (Balanced Mode)</h2>
        <div className="space-y-2.5">
          {evalData.teams.map((t) => {
            const bal = t.playing_xis.balanced;
            return (
              <div key={t.team_id} className="p-3 rounded-xl bg-[var(--surface-muted)]/60 border border-[var(--border)] text-xs leading-relaxed">
                <div className="font-semibold mb-1">
                  #{t.rank} {t.team_name} ({t.total_score.toFixed(2)}/100) · OS: {bal.overseas_count}/4 · Bowlers: {bal.bowling_options_count}
                </div>
                <div className="text-[var(--text-muted)]">
                  {bal.playing_xi.map((p, i) => `${i + 1}. ${p.official_name}${p.is_overseas ? " (OS)" : ""}`).join(", ")}
                  {bal.best_impact_player && <span className="text-amber-500 font-medium"> · Impact: {bal.best_impact_player.official_name}</span>}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Independent Verification Checks */}
      <div className="card-surface p-5 space-y-2.5">
        <div className="flex items-center gap-2 font-semibold text-sm">
          <ShieldCheck className="h-4 w-4 text-emerald-500" />
          Independent Verification Audit ({evalData.verification_report.overall_status.toUpperCase()})
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs">
          {evalData.verification_report.checks.map((c) => (
            <div key={c.check} className="p-2.5 rounded-lg bg-[var(--surface-muted)] border border-[var(--border)]">
              <div className="flex justify-between font-medium">
                <span>{c.check}</span>
                <span className={c.status === "passed" ? "text-emerald-500 uppercase" : "text-amber-500 uppercase"}>{c.status}</span>
              </div>
              <div className="text-[11px] text-[var(--text-muted)] mt-0.5">{c.detail}</div>
            </div>
          ))}
        </div>
        <div className="text-[11px] text-[var(--text-muted)] pt-2">
          Citations: {(evalData.ai_summary?.citations || []).join(" · ")} · Attribution: Cricsheet (https://cricsheet.org/) ODC-By 1.0.
        </div>
      </div>
    </div>
  );
}
