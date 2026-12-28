"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Database, ExternalLink, ShieldAlert } from "lucide-react";
import { api } from "@/lib/api";

export default function ResearchPage() {
  const [sources, setSources] = useState<Awaited<ReturnType<typeof api.sources>> | null>(null);
  const [coverage, setCoverage] = useState<Record<string, number> | null>(null);
  const [validation, setValidation] = useState<Awaited<ReturnType<typeof api.validation>> | null>(null);
  const [methodology, setMethodology] = useState<Awaited<ReturnType<typeof api.methodology>> | null>(null);
  const [conflicts, setConflicts] = useState<Awaited<ReturnType<typeof api.conflicts>> | null>(null);

  useEffect(() => {
    Promise.all([api.sources(), api.coverage(), api.validation(), api.methodology(), api.conflicts()])
      .then(([s, c, v, m, cf]) => {
        setSources(s);
        setCoverage(c);
        setValidation(v);
        setMethodology(m);
        setConflicts(cf);
      })
      .catch(() => {});
  }, []);

  if (!sources || !validation || !methodology) {
    return <div className="h-96 rounded-2xl bg-[var(--surface-muted)] animate-pulse" />;
  }

  const fv = validation.factual_validation as Record<string, unknown> | null;
  const bt = validation.model_backtest as {
    selected_model?: string;
    selection_rationale?: string;
    leakage_control?: string;
    models?: Array<{ model: string; log_loss: number; brier_score: number; ece_calibration_error: number; accuracy: number }>;
  } | null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Research & Transparency Center</h1>
        <p className="text-sm text-[var(--text-muted)]">
          Full audit trail of verified open data sources, SHA-256 checksums, factual extraction accuracy, chronological ML backtests, and similar-name conflicts.
        </p>
      </div>

      {/* Measured Validation Accuracy Banner */}
      {fv && (
        <div className="card-surface p-5 border-emerald-500/30 bg-emerald-500/5 grid grid-cols-1 md:grid-cols-3 gap-4 items-center">
          <div>
            <div className="flex items-center gap-1.5 text-emerald-500 text-xs font-semibold uppercase tracking-wider">
              <CheckCircle2 className="h-4 w-4" /> Factual Audit (Target ≥99%)
            </div>
            <div className="text-3xl font-bold tabular-nums mt-1">{String(fv.overall_factual_accuracy_pct)}%</div>
            <div className="text-[11px] text-[var(--text-muted)] mt-0.5">Measured against raw Cricsheet JSON archives</div>
          </div>
          <div className="md:col-span-2 text-xs text-[var(--text-muted)] space-y-1">
            <div><strong className="text-[var(--text)]">Scope:</strong> {String(fv.audit_scope)}</div>
            <div><strong className="text-[var(--text)]">Missing-value policy:</strong> Fields unavailable in Cricsheet (DOB, pace/spin style, injuries, auction prices) are preserved strictly as NULL.</div>
            <div><strong className="text-[var(--text)]">External verification note:</strong> {String(fv.limitations)}</div>
          </div>
        </div>
      )}

      {/* Coverage Strip */}
      {coverage && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[
            { label: "Total Players", val: coverage.players_total },
            { label: "With IPL History", val: coverage.with_ipl_history },
            { label: "With T20I History", val: coverage.with_t20i_history },
            { label: "Open Name Conflicts", val: coverage.open_conflicts },
          ].map((x) => (
            <div key={x.label} className="card-surface p-4">
              <div className="text-xs text-[var(--text-muted)]">{x.label}</div>
              <div className="text-2xl font-bold tabular-nums mt-1">{x.val?.toLocaleString() ?? "—"}</div>
            </div>
          ))}
        </div>
      )}

      {/* Chronological Model Backtest */}
      {bt?.models && (
        <div className="card-surface p-5 space-y-3 overflow-x-auto">
          <div>
            <h2 className="text-base font-semibold">Predictive Model Validation (Chronological Backtest)</h2>
            <p className="text-xs text-[var(--text-muted)]">{bt.selection_rationale}</p>
          </div>
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
                <th className="py-2 pr-2 font-medium">Model</th>
                <th className="py-2 px-2 text-right font-medium">Log Loss ↓</th>
                <th className="py-2 px-2 text-right font-medium">Brier Score ↓</th>
                <th className="py-2 px-2 text-right font-medium">ECE ↓</th>
                <th className="py-2 pl-2 text-right font-medium">Accuracy ↑</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {bt.models.map((m) => (
                <tr key={m.model} className={m.model === bt.selected_model ? "bg-emerald-500/8" : ""}>
                  <td className="py-2.5 pr-2 font-medium">
                    {m.model}
                    {m.model === bt.selected_model && <span className="ml-2 text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-500 font-semibold">SELECTED</span>}
                  </td>
                  <td className="py-2.5 px-2 text-right tabular-nums">{m.log_loss.toFixed(4)}</td>
                  <td className="py-2.5 px-2 text-right tabular-nums">{m.brier_score.toFixed(4)}</td>
                  <td className="py-2.5 px-2 text-right tabular-nums">{m.ece_calibration_error.toFixed(4)}</td>
                  <td className="py-2.5 pl-2 text-right tabular-nums font-semibold">{(m.accuracy * 100).toFixed(2)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="text-[11px] text-[var(--text-muted)]">{bt.leakage_control}</div>
        </div>
      )}

      {/* Data Sources Table */}
      <div className="card-surface p-5 overflow-x-auto space-y-3">
        <div className="flex items-center gap-2">
          <Database className="h-4 w-4 text-emerald-500" />
          <h2 className="text-base font-semibold">Verified Data Sources & Licensing ({sources.sources.length})</h2>
        </div>
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
              <th className="py-2 pr-2 font-medium">Source</th>
              <th className="py-2 px-2 font-medium">Seasons</th>
              <th className="py-2 px-2 text-right font-medium">Records</th>
              <th className="py-2 px-2 font-medium">Cutoff</th>
              <th className="py-2 px-2 font-medium">License</th>
              <th className="py-2 pl-2 font-medium">SHA-256</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {sources.sources.map((s) => (
              <tr key={s.code}>
                <td className="py-2 pr-2">
                  <a href={s.source_url} target="_blank" rel="noreferrer" className="font-medium hover:text-emerald-500 inline-flex items-center gap-1">
                    {s.name} <ExternalLink className="h-3 w-3" />
                  </a>
                </td>
                <td className="py-2 px-2 text-[var(--text-muted)]">{s.season_range || "—"}</td>
                <td className="py-2 px-2 text-right tabular-nums">{s.matches_ingested.toLocaleString()}</td>
                <td className="py-2 px-2 tabular-nums">{s.statistical_cutoff_date || "—"}</td>
                <td className="py-2 px-2 text-[var(--text-muted)]">{s.license}</td>
                <td className="py-2 pl-2 font-mono text-[10px] text-[var(--text-muted)]">{s.checksum_sha256?.slice(0, 12) || "—"}…</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Methodology & Open Conflicts */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <div className="card-surface p-5 space-y-3 text-xs">
          <h2 className="text-base font-semibold">Fixed Methodology ({methodology.version})</h2>
          <div className="text-[var(--text-muted)]">{methodology.overlap_disclosure}</div>
          <div className="font-semibold pt-1">Team Evaluation Rubric (100 Points)</div>
          <ul className="grid grid-cols-2 gap-1.5">
            {methodology.team_categories.map((c) => (
              <li key={c.key} className="flex justify-between bg-[var(--surface-muted)] px-2.5 py-1.5 rounded">
                <span>{c.label}</span>
                <strong className="tabular-nums">{c.max_points}</strong>
              </li>
            ))}
          </ul>
        </div>

        <div className="card-surface p-5 space-y-3">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-amber-500" />
            <h2 className="text-base font-semibold">Similar-Name Identity Conflicts ({conflicts?.items.length || 0})</h2>
          </div>
          <div className="max-h-64 overflow-y-auto space-y-2 pr-1">
            {(conflicts?.items || []).slice(0, 15).map((cf) => (
              <div key={cf.id} className="p-2.5 rounded-lg bg-[var(--surface-muted)] border border-[var(--border)] text-[11px] text-[var(--text-muted)]">
                <strong className="text-[var(--text)] capitalize">{cf.entity_ref}:</strong> {cf.description}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
