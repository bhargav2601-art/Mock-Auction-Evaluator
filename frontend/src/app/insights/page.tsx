"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Database,
  RefreshCw,
  ShieldCheck,
  Users,
} from "lucide-react";
import { apiFetch } from "@/lib/api";

interface ProviderStatus {
  provider: string;
  name: string;
  freshness_status: string;
  status: string;
  source_url?: string;
  license?: string;
  reliability_score?: number;
  note?: string;
  error?: string;
  latest_cutoff_date?: string | null;
  matches_indexed?: number;
}

interface TeamInsight {
  team_id: number;
  team_name: string;
  team_code: string;
  rank: number;
  original_v1_score: number;
  is_legal_xi: boolean;
  fielding: {
    team_fielding_rating_10: number | null;
    xi_verified_count: number;
    totals: { catches: number; run_outs_direct: number; run_outs_assisted: number; stumpings: number; dropped_catches: number | null };
    players: Array<{
      player_id: number; player_name: string; status: string; matches_fielded: number;
      catches: number | null; run_outs_direct: number | null; run_outs_assisted: number | null;
      stumpings: number | null; fielding_involvement_per_match: number | null;
      fielding_rating_10: number | null; dropped_catches_status: string;
    }>;
  };
  captaincy: {
    status: string;
    candidates: Array<{
      player_id: number; player_name: string; is_designated_captain: boolean;
      status: string; matches_captained: number; win_pct: number | null;
      captaincy_rating_10: number | null; confounding_warning?: string;
    }>;
  };
  lhb_rhb: {
    status: string;
    coverage_pct: number;
    lhb_count_xi?: number;
    rhb_count_xi?: number;
    unknown_count_xi?: number;
    switches_top7?: number;
    max_consecutive_same_hand_top7?: number;
    combo_score_10: number | null;
    note?: string;
    assessment?: string;
  };
  pace_vs_spin: {
    pace_strong: number;
    pace_vulnerable: number;
    spin_strong: number;
    spin_vulnerable: number;
    players: Array<{
      player_id: number; player_name: string; status: string;
      total_matchup_balls: number; unclassified_balls: number;
      vs_pace: { status: string; balls: number; sr: number | null; avg: number | null; boundary_pct: number | null; label: string };
      vs_spin: { status: string; balls: number; sr: number | null; avg: number | null; boundary_pct: number | null; label: string };
    }>;
  };
  domestic_non_t20: {
    players_with_records: number;
    mixed_into_t20_score: boolean;
    entries: Array<{
      player_id: number; player_name: string; formats: string[]; records_count: number;
      entries: Array<{ format_type: string; competition_name: string; season: string; matches: number; runs: number | null; bat_avg: number | null; wickets: number | null; bowl_avg: number | null }>;
    }>;
  };
  completeness: {
    squad_size: number; t20_stats_pct: number; fielding_pct: number;
    nationality_pct: number; batting_hand_pct: number; bowling_family_pct: number;
  };
  strengths_weaknesses: Array<{
    player_id: number; player_name: string; role: string; overall_rating: number;
    confidence: number; strengths: string[]; weaknesses: string[];
  }>;
}

interface InsightsPayload {
  snapshot_id: number;
  session_name: string | null;
  statistical_cutoff_date: string | null;
  scoring_versions: Record<string, { name: string; description: string; includes_supplementary: boolean }>;
  supplementary_verification: { overall_status: string; checks: Array<{ check: string; status: string }>; issues: string[] };
  freshness_and_reliability: {
    primary_freshness: string;
    note: string;
    sources: Array<{ code: string; name: string; cutoff_date: string | null; reliability_score: number; matches_ingested: number; freshness_status: string }>;
  };
  teams: TeamInsight[];
}

function FreshnessBadge({ status }: { status: string }) {
  const s = (status || "unavailable").toLowerCase();
  const cls =
    s === "live"
      ? "bg-emerald-500/15 text-emerald-500 border-emerald-500/30"
      : s === "cached"
      ? "bg-sky-500/15 text-sky-400 border-sky-500/30"
      : s === "static_snapshot"
      ? "bg-amber-500/15 text-amber-500 border-amber-500/30"
      : "bg-rose-500/15 text-rose-400 border-rose-500/30";
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded border text-[10px] font-semibold uppercase tracking-wide ${cls}`}>
      {s.replace("_", " ")}
    </span>
  );
}

function InsightsContent() {
  const search = useSearchParams();
  const initialSnap = search.get("snapshot") || "";
  const [snapId, setSnapId] = useState(initialSnap);
  const [data, setData] = useState<InsightsPayload | null>(null);
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [quality, setQuality] = useState<{
    open_conflicts: number;
    completeness: Record<string, { count: number; pct: number; status: string }>;
    namesake_collisions: Array<{ name_key: string; count: number; policy: string }>;
    statistical_anomalies: Array<{ player_name: string; metric: string; value: number; sample: number; note: string }>;
  } | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const loadAll = async (targetId: string) => {
    setErr(null);
    try {
      let sid = targetId;
      if (!sid) {
        const latestRes = await apiFetch("/api/evaluations/latest");
        if (latestRes.ok) {
          const latest = await latestRes.json();
          sid = String(latest.id);
          setSnapId(sid);
        }
      }
      const [provRes, qualRes] = await Promise.all([
        apiFetch("/api/insights/providers"),
        apiFetch("/api/insights/data-quality"),
      ]);
      if (provRes.ok) {
        const pj = await provRes.json();
        setProviders(pj.providers || []);
      }
      if (qualRes.ok) {
        setQuality(await qualRes.json());
      }
      if (sid) {
        const insRes = await apiFetch(`/api/insights/evaluations/${sid}`);
        if (!insRes.ok) throw new Error((await insRes.json())?.detail || "Could not load evaluation insights");
        setData(await insRes.json());
      }
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Failed to load insights");
    }
  };

  useEffect(() => {
    loadAll(initialSnap);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialSnap]);

  const runSync = async () => {
    setSyncing(true);
    try {
      await apiFetch("/api/insights/providers/sync", { method: "POST" });
      await loadAll(snapId);
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link href={snapId ? `/results/${snapId}` : "/"} className="inline-flex items-center gap-1.5 text-xs text-[var(--text-muted)] hover:text-emerald-500">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to {snapId ? `Results #${snapId}` : "Home"}
          </Link>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight mt-1">Deep Analytics, Matchups & Data Quality</h1>
          <p className="text-xs text-[var(--text-muted)] mt-1">
            Original <strong className="text-[var(--text)]">IPL-SI-v1.0</strong> 100-point rubric preserved unchanged. Supplementary modules shown separately with honest freshness & sample-size labels.
          </p>
        </div>
        <button
          onClick={runSync}
          disabled={syncing}
          className="px-3 py-2 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs font-medium inline-flex items-center gap-1.5 disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`} />
          {syncing ? "Checking Providers..." : "Sync Provider Status"}
        </button>
      </div>

      {err && (
        <div className="card-surface p-4 border-rose-500/40 bg-rose-500/5 text-sm text-rose-400">
          {err}
        </div>
      )}

      {/* Scoring Version Comparison */}
      {data && (
        <div className="card-surface p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-emerald-500" /> Scoring Version Comparison & Audit</h2>
            <FreshnessBadge status={data.supplementary_verification.overall_status === "passed" ? "live" : "unavailable"} />
          </div>
          <div className="grid sm:grid-cols-2 gap-3 text-xs">
            {Object.entries(data.scoring_versions).map(([ver, meta]) => (
              <div key={ver} className="p-3 rounded-lg border border-[var(--border)] bg-[var(--surface-muted)]/30">
                <div className="font-semibold text-[var(--text)]">{ver} — {meta.name}</div>
                <p className="text-[var(--text-muted)] mt-1">{meta.description}</p>
              </div>
            ))}
          </div>
          <div className="flex flex-wrap gap-2 pt-1">
            {data.supplementary_verification.checks.map((c) => (
              <span key={c.check} className="inline-flex items-center gap-1 px-2 py-1 rounded-md border border-[var(--border)] text-[11px]">
                {c.status === "passed" ? <CheckCircle2 className="h-3 w-3 text-emerald-500" /> : <AlertTriangle className="h-3 w-3 text-amber-500" />}
                {c.check}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* A. Fielding Comparison */}
      {data && (
        <section className="card-surface p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold">A. Fielding Comparison (Ball-by-Ball Normalized)</h2>
              <p className="text-xs text-[var(--text-muted)]">Real Cricsheet catches, direct/assisted run-outs & stumpings. Dropped catches & catch success % are unavailable in Cricsheet and remain NULL.</p>
            </div>
            <FreshnessBadge status="static_snapshot" />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
                <tr>
                  <th className="py-2 pr-3">Team</th>
                  <th className="py-2 pr-3">v1.0 (/100)</th>
                  <th className="py-2 pr-3">Fielding (/10)</th>
                  <th className="py-2 pr-3">XI Verified</th>
                  <th className="py-2 pr-3">Catches</th>
                  <th className="py-2 pr-3">Direct RO</th>
                  <th className="py-2 pr-3">Assisted RO</th>
                  <th className="py-2 pr-3">Stumpings</th>
                  <th className="py-2">Dropped Catches</th>
                </tr>
              </thead>
              <tbody>
                {data.teams.map((t) => (
                  <tr key={t.team_id} className="border-b border-[var(--border)]/50">
                    <td className="py-2 pr-3 font-medium">{t.team_name}</td>
                    <td className="py-2 pr-3 tabular-nums">{t.original_v1_score.toFixed(2)}</td>
                    <td className="py-2 pr-3 font-semibold text-emerald-500 tabular-nums">
                      {t.fielding.team_fielding_rating_10 !== null ? t.fielding.team_fielding_rating_10.toFixed(2) : "Insufficient Data"}
                    </td>
                    <td className="py-2 pr-3 tabular-nums">{t.fielding.xi_verified_count}</td>
                    <td className="py-2 pr-3 tabular-nums">{t.fielding.totals.catches}</td>
                    <td className="py-2 pr-3 tabular-nums">{t.fielding.totals.run_outs_direct}</td>
                    <td className="py-2 pr-3 tabular-nums">{t.fielding.totals.run_outs_assisted}</td>
                    <td className="py-2 pr-3 tabular-nums">{t.fielding.totals.stumpings}</td>
                    <td className="py-2 text-[var(--text-muted)]">Unavailable</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* B. Captaincy Comparison & C. LHB/RHB Balance */}
      {data && (
        <div className="grid lg:grid-cols-2 gap-4">
          <section className="card-surface p-5 space-y-3">
            <h2 className="text-base font-semibold">B. Captaincy Comparison</h2>
            <p className="text-xs text-[var(--text-muted)]">Min 10 matches captained required for statistical rating. Win % is confounded by squad strength; Cricsheet JSONs omit captain fields.</p>
            <div className="space-y-2 text-xs">
              {data.teams.map((t) => (
                <div key={t.team_id} className="p-3 rounded-lg border border-[var(--border)]">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">{t.team_name}</span>
                    <FreshnessBadge status={t.captaincy.status === "verified" ? "cached" : "unavailable"} />
                  </div>
                  {t.captaincy.candidates.length === 0 ? (
                    <p className="text-[var(--text-muted)] mt-1">Insufficient verified captaincy data.</p>
                  ) : (
                    t.captaincy.candidates.map((c) => (
                      <div key={c.player_id} className="text-[var(--text-muted)] mt-1">
                        <strong className="text-[var(--text)]">{c.player_name}</strong>{c.is_designated_captain ? " (C)" : ""}:{" "}
                        {c.captaincy_rating_10 !== null ? `${c.captaincy_rating_10.toFixed(2)}/10 (${c.matches_captained}m, ${c.win_pct}% win)` : "Data unavailable — not assumed average"}
                      </div>
                    ))
                  )}
                </div>
              ))}
            </div>
          </section>

          <section className="card-surface p-5 space-y-3">
            <h2 className="text-base font-semibold">C. Left-Hand / Right-Hand Balance</h2>
            <p className="text-xs text-[var(--text-muted)]">Evaluates alternation & consecutive same-hand stretches (does not naively reward more LHBs).</p>
            <div className="space-y-2 text-xs">
              {data.teams.map((t) => (
                <div key={t.team_id} className="p-3 rounded-lg border border-[var(--border)]">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">{t.team_name}</span>
                    {t.lhb_rhb.combo_score_10 !== null ? (
                      <span className="font-semibold text-emerald-500">{t.lhb_rhb.combo_score_10.toFixed(2)}/10</span>
                    ) : (
                      <FreshnessBadge status="unavailable" />
                    )}
                  </div>
                  <p className="text-[var(--text-muted)] mt-1">
                    {t.lhb_rhb.combo_score_10 !== null
                      ? `LHB: ${t.lhb_rhb.lhb_count_xi} · RHB: ${t.lhb_rhb.rhb_count_xi} · Switches (top 7): ${t.lhb_rhb.switches_top7} · Max streak: ${t.lhb_rhb.max_consecutive_same_hand_top7} — ${t.lhb_rhb.assessment}`
                      : `Batting hand coverage ${t.lhb_rhb.coverage_pct}% — import verified metadata to score LHB/RHB balance.`}
                  </p>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {/* D. Pace vs Spin & E. Domestic Non-T20 Insights */}
      {data && (
        <div className="grid lg:grid-cols-2 gap-4">
          <section className="card-surface p-5 space-y-3">
            <h2 className="text-base font-semibold flex items-center gap-2"><Activity className="h-4 w-4 text-emerald-500" /> D. Pace vs Spin Matchups</h2>
            <p className="text-xs text-[var(--text-muted)]">Aggregated from 36,124 real Cricsheet batter-vs-bowler pairs. Minimum 30 balls per split required before assigning strong/vulnerable tags.</p>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
                  <tr>
                    <th className="py-1.5 pr-2">Team</th>
                    <th className="py-1.5 pr-2">Pace +</th>
                    <th className="py-1.5 pr-2">Pace -</th>
                    <th className="py-1.5 pr-2">Spin +</th>
                    <th className="py-1.5">Spin -</th>
                  </tr>
                </thead>
                <tbody>
                  {data.teams.map((t) => (
                    <tr key={t.team_id} className="border-b border-[var(--border)]/50">
                      <td className="py-1.5 pr-2 font-medium">{t.team_name}</td>
                      <td className="py-1.5 pr-2 text-emerald-500 tabular-nums">{t.pace_vs_spin.pace_strong}</td>
                      <td className="py-1.5 pr-2 text-rose-400 tabular-nums">{t.pace_vs_spin.pace_vulnerable}</td>
                      <td className="py-1.5 pr-2 text-emerald-500 tabular-nums">{t.pace_vs_spin.spin_strong}</td>
                      <td className="py-1.5 text-rose-400 tabular-nums">{t.pace_vs_spin.spin_vulnerable}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-[11px] text-[var(--text-muted)]">
              Unclassified balls remain explicitly unlabelled until verified `bowling_family` (`pace`/`spin`) metadata is imported.
            </p>
          </section>

          <section className="card-surface p-5 space-y-3">
            <h2 className="text-base font-semibold">E. Domestic / Non-T20 Supporting Evidence</h2>
            <p className="text-xs text-[var(--text-muted)]">Ranji, Vijay Hazare, U-19, India A kept strictly separate from T20 scores (`mixed_into_t20_score = false`).</p>
            <div className="space-y-2 text-xs">
              {data.teams.map((t) => (
                <div key={t.team_id} className="p-3 rounded-lg border border-[var(--border)] flex items-center justify-between">
                  <span><strong>{t.team_name}</strong> · {t.domestic_non_t20.players_with_records} player(s) with non-T20 records</span>
                  <FreshnessBadge status={t.domestic_non_t20.players_with_records > 0 ? "cached" : "unavailable"} />
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {/* F. Player Data Completeness */}
      {data && (
        <section className="card-surface p-5 space-y-3">
          <h2 className="text-base font-semibold flex items-center gap-2"><Users className="h-4 w-4 text-emerald-500" /> F. Player Data Completeness by Team</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
                <tr>
                  <th className="py-2 pr-3">Team</th>
                  <th className="py-2 pr-3">Squad</th>
                  <th className="py-2 pr-3">T20 Stats</th>
                  <th className="py-2 pr-3">Fielding</th>
                  <th className="py-2 pr-3">Nationality</th>
                  <th className="py-2 pr-3">Batting Hand</th>
                  <th className="py-2">Bowling Family</th>
                </tr>
              </thead>
              <tbody>
                {data.teams.map((t) => (
                  <tr key={t.team_id} className="border-b border-[var(--border)]/50 tabular-nums">
                    <td className="py-2 pr-3 font-medium">{t.team_name}</td>
                    <td className="py-2 pr-3">{t.completeness.squad_size}</td>
                    <td className="py-2 pr-3">{t.completeness.t20_stats_pct}%</td>
                    <td className="py-2 pr-3 text-emerald-500">{t.completeness.fielding_pct}%</td>
                    <td className="py-2 pr-3">{t.completeness.nationality_pct}%</td>
                    <td className="py-2 pr-3">{t.completeness.batting_hand_pct}%</td>
                    <td className="py-2">{t.completeness.bowling_family_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* G. Data Freshness & Provider Reliability */}
      <section className="card-surface p-5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-base font-semibold flex items-center gap-2"><Database className="h-4 w-4 text-emerald-500" /> G. Data Freshness & Source Reliability</h2>
          {quality && <span className="text-xs text-[var(--text-muted)]">{quality.open_conflicts} open quality notice(s)</span>}
        </div>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
          {providers.map((p) => (
            <div key={p.provider} className="p-3 rounded-lg border border-[var(--border)] space-y-1.5">
              <div className="flex items-start justify-between gap-2">
                <strong className="text-[var(--text)]">{p.name}</strong>
                <FreshnessBadge status={p.freshness_status} />
              </div>
              <div className="text-[var(--text-muted)]">
                Reliability: {p.reliability_score !== undefined ? `${Math.round(p.reliability_score * 100)}%` : "—"}
                {p.latest_cutoff_date ? ` · Cutoff: ${p.latest_cutoff_date}` : ""}
              </div>
              {(p.note || p.error) && <p className="text-[11px] text-[var(--text-muted)]">{p.note || p.error}</p>}
            </div>
          ))}
        </div>
        {quality && quality.namesake_collisions.length > 0 && (
          <div className="pt-2 text-[11px] text-[var(--text-muted)]">
            <strong className="text-[var(--text)]">Namesake Collision Protection:</strong> {quality.namesake_collisions.length} shared-name groups kept strictly separate by `cricsheet_id` (e.g., {quality.namesake_collisions.slice(0, 4).map((c) => `${c.name_key} (${c.count})`).join(", ")}).
          </div>
        )}
      </section>

      {/* H. Player Strengths & Weaknesses */}
      {data && (
        <section className="card-surface p-5 space-y-4">
          <h2 className="text-base font-semibold">H. Player Strengths & Weaknesses (Playing XI)</h2>
          <div className="space-y-4">
            {data.teams.map((t) => (
              <details key={t.team_id} className="border border-[var(--border)] rounded-lg p-3">
                <summary className="cursor-pointer font-semibold text-sm flex items-center justify-between">
                  <span>#{t.rank} {t.team_name}</span>
                  <span className="text-xs text-[var(--text-muted)]">{t.strengths_weaknesses.length} players</span>
                </summary>
                <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2 pt-3 text-xs">
                  {t.strengths_weaknesses.map((sw) => (
                    <div key={sw.player_id} className="p-2.5 rounded border border-[var(--border)]/70">
                      <div className="flex justify-between gap-2">
                        <strong>{sw.player_name}</strong>
                        <span className="text-emerald-500 tabular-nums">{sw.overall_rating.toFixed(1)}/10</span>
                      </div>
                      <div className="text-[10px] text-[var(--text-muted)]">{sw.role} · Conf {(sw.confidence * 100).toFixed(0)}%</div>
                      <div className="mt-1 text-[11px] text-emerald-500">+ {sw.strengths.join("; ")}</div>
                      <div className="text-[11px] text-amber-500">- {sw.weaknesses.join("; ")}</div>
                    </div>
                  ))}
                </div>
              </details>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

export default function InsightsPage() {
  return (
    <Suspense fallback={<div className="max-w-6xl mx-auto px-4 py-12 text-sm text-[var(--text-muted)]">Loading deep analytics…</div>}>
      <InsightsContent />
    </Suspense>
  );
}
