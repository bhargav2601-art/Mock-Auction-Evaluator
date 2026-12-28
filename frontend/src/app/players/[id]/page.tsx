"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Info } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";
import type { PlayerDetail } from "@/lib/types";
import { fmtNum, ratingColorClass, roleBadgeClass } from "@/lib/utils";

const WINDOW_LABELS: Record<string, string> = {
  recent_12m: "Recent T20 Form (12m)",
  ipl_last3: "Last 3 IPL Seasons",
  other_t20: "Other Franchise & Domestic T20",
  career_t20: "Overall Career T20",
  international_t20: "International T20 (T20I)",
};

export default function PlayerDetailPage() {
  const params = useParams<{ id: string }>();
  const [player, setPlayer] = useState<PlayerDetail | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!params?.id) return;
    api.getPlayer(Number(params.id)).then(setPlayer).catch((e) => setErr(e.message));
  }, [params?.id]);

  if (err) return <div className="card-surface p-6 text-rose-500 text-sm">{err}</div>;
  if (!player) return <div className="h-96 rounded-2xl bg-[var(--surface-muted)] animate-pulse" />;

  const career = player.windows.career_t20;
  const iplTimeline = player.season_timeline
    .filter((s) => s.competition_code === "IPL")
    .map((s) => ({ season: s.season, runs: s.runs, sr: s.bat_sr, wickets: s.wickets, econ: s.bowl_econ }));

  const phaseBatData = career
    ? [
        { phase: "Powerplay (1-6)", sr: career.phases_bat.powerplay.sr || 0, balls: career.phases_bat.powerplay.balls },
        { phase: "Middle (7-15)", sr: career.phases_bat.middle.sr || 0, balls: career.phases_bat.middle.balls },
        { phase: "Death (16-20)", sr: career.phases_bat.death.sr || 0, balls: career.phases_bat.death.balls },
      ]
    : [];

  const phaseBowlData = career
    ? [
        { phase: "Powerplay (1-6)", econ: career.phases_bowl.powerplay.econ || 0, wkts: career.phases_bowl.powerplay.wkts || 0 },
        { phase: "Middle (7-15)", econ: career.phases_bowl.middle.econ || 0, wkts: career.phases_bowl.middle.wkts || 0 },
        { phase: "Death (16-20)", econ: career.phases_bowl.death.econ || 0, wkts: career.phases_bowl.death.wkts || 0 },
      ]
    : [];

  return (
    <div className="space-y-6">
      <Link href="/players" className="inline-flex items-center gap-1.5 text-xs text-[var(--text-muted)] hover:text-emerald-500">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Player Intelligence
      </Link>

      {/* Profile Header */}
      <div className="card-surface p-6 flex flex-col lg:flex-row lg:items-center justify-between gap-6">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight">{player.official_name}</h1>
            <span className={`text-xs px-2.5 py-0.5 rounded-full border ${roleBadgeClass(player.primary_role)}`}>{player.primary_role}</span>
            {player.secondary_role && (
              <span className="text-xs px-2 py-0.5 rounded-full border border-[var(--border)] text-[var(--text-muted)]">{player.secondary_role}</span>
            )}
          </div>
          <div className="text-xs text-[var(--text-muted)] flex flex-wrap gap-x-4 gap-y-1">
            <span>Origin: {player.is_overseas ? (player.nationality || "Overseas (country NULL)") : "India"}</span>
            <span>Status: {player.is_capped === true ? "Capped (T20I)" : player.is_capped === false ? "Uncapped" : "Unknown"}</span>
            <span>T20 Matches: {player.total_t20_matches} · IPL: {player.total_ipl_matches} · T20I: {player.total_t20i_matches}</span>
            <span>Cricsheet ID: <code className="text-[var(--text)]">{player.cricsheet_id}</code></span>
          </div>
        </div>
        <div className="flex items-center gap-5 shrink-0">
          <div className="text-center">
            <div className="text-[11px] text-[var(--text-muted)]">Proven Rating</div>
            <div className={`text-4xl font-bold tabular-nums ${ratingColorClass(player.overall_rating)}`}>
              {fmtNum(player.overall_rating, 2)}
            </div>
            <div className="text-[10px] text-[var(--text-muted)] tabular-nums">
              95% CI: {player.rating_breakdown?.uncertainty_95_ci?.[0]}–{player.rating_breakdown?.uncertainty_95_ci?.[1]}
            </div>
          </div>
          <div className="h-14 w-px bg-[var(--border)]" />
          <div className="space-y-1 text-xs">
            <div>Potential: <strong className="tabular-nums text-sky-400">{fmtNum(player.potential_rating, 2)}</strong></div>
            <div>Batting: <strong className="tabular-nums">{fmtNum(player.batting_rating, 2)}</strong></div>
            <div>Bowling: <strong className="tabular-nums">{fmtNum(player.bowling_rating, 2)}</strong></div>
            <div>Confidence: <strong className="tabular-nums">{(player.data_confidence * 100).toFixed(0)}%</strong></div>
          </div>
        </div>
      </div>

      {/* Fixed 35/25/20/10/10 Component Breakdown */}
      {player.rating_breakdown && (
        <div className="card-surface p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold">Fixed Rating Breakdown ({player.rating_breakdown.methodology_version})</h2>
            <span className="text-xs text-[var(--text-muted)]">Proportional weight redistribution applied automatically</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
                  <th className="py-2 pr-2 font-medium">Factor</th>
                  <th className="py-2 px-2 text-right font-medium">Default Wt</th>
                  <th className="py-2 px-2 text-right font-medium">Effective Wt</th>
                  <th className="py-2 px-2 text-right font-medium">Matches</th>
                  <th className="py-2 px-2 text-right font-medium">Comp. Str.</th>
                  <th className="py-2 pl-2 text-right font-medium">Window Score</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {Object.entries(player.rating_breakdown.components).map(([k, c]) => (
                  <tr key={k}>
                    <td className="py-2 pr-2 font-medium">{WINDOW_LABELS[k] || k}</td>
                    <td className="py-2 px-2 text-right tabular-nums text-[var(--text-muted)]">{(c.base_weight * 100).toFixed(0)}%</td>
                    <td className="py-2 px-2 text-right tabular-nums font-medium">{(c.effective_weight * 100).toFixed(1)}%</td>
                    <td className="py-2 px-2 text-right tabular-nums">{c.matches}</td>
                    <td className="py-2 px-2 text-right tabular-nums">{c.competition_strength.toFixed(2)}×</td>
                    <td className={`py-2 pl-2 text-right tabular-nums font-bold ${ratingColorClass(c.score_10)}`}>
                      {c.score_10 !== null ? fmtNum(c.score_10, 2) : "N/A (redistributed)"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="text-[11px] text-[var(--text-muted)] bg-[var(--surface-muted)] p-3 rounded-lg flex gap-2">
            <Info className="h-4 w-4 shrink-0 text-emerald-500 mt-0.5" />
            <span>{player.rating_breakdown.overlap_disclosure}</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-1">
            <div>
              <div className="text-xs font-semibold text-emerald-500 mb-1.5">Evidence-Backed Strengths</div>
              <ul className="text-xs space-y-1 text-[var(--text-muted)]">
                {(player.rating_breakdown.strengths.length ? player.rating_breakdown.strengths : ["Consistent role contributor"]).map((s, i) => <li key={i}>• {s}</li>)}
              </ul>
            </div>
            <div>
              <div className="text-xs font-semibold text-amber-500 mb-1.5">Limitations & Uncertainty</div>
              <ul className="text-xs space-y-1 text-[var(--text-muted)]">
                {(player.rating_breakdown.weaknesses.length ? player.rating_breakdown.weaknesses : ["No significant negative outliers"]).map((s, i) => <li key={i}>• {s}</li>)}
              </ul>
            </div>
          </div>
        </div>
      )}

      {/* Phase-wise Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card-surface p-5">
          <h3 className="text-sm font-semibold mb-3">Phase-wise Batting Strike Rate (Career T20)</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={phaseBatData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
                <XAxis dataKey="phase" tick={{ fontSize: 11, fill: "var(--text-muted)" }} />
                <YAxis tick={{ fontSize: 11, fill: "var(--text-muted)" }} />
                <Tooltip contentStyle={{ backgroundColor: "var(--surface)", border: "1px solid var(--border)", borderRadius: "8px", fontSize: "12px" }} />
                <Bar dataKey="sr" fill="#0ea5e9" radius={[6, 6, 0, 0]} name="Strike Rate" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card-surface p-5">
          <h3 className="text-sm font-semibold mb-3">Phase-wise Bowling Economy (Career T20)</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={phaseBowlData}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
                <XAxis dataKey="phase" tick={{ fontSize: 11, fill: "var(--text-muted)" }} />
                <YAxis tick={{ fontSize: 11, fill: "var(--text-muted)" }} />
                <Tooltip contentStyle={{ backgroundColor: "var(--surface)", border: "1px solid var(--border)", borderRadius: "8px", fontSize: "12px" }} />
                <Bar dataKey="econ" fill="#f43f5e" radius={[6, 6, 0, 0]} name="Economy (RPO)" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* IPL Season Timeline */}
      {iplTimeline.length > 0 && (
        <div className="card-surface p-5">
          <h3 className="text-sm font-semibold mb-3">IPL Career Timeline</h3>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={iplTimeline}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" />
                <XAxis dataKey="season" tick={{ fontSize: 11, fill: "var(--text-muted)" }} />
                <YAxis tick={{ fontSize: 11, fill: "var(--text-muted)" }} />
                <Tooltip contentStyle={{ backgroundColor: "var(--surface)", border: "1px solid var(--border)", borderRadius: "8px", fontSize: "12px" }} />
                <Line type="monotone" dataKey="runs" stroke="#10b981" strokeWidth={2.5} name="Runs" dot={{ r: 3 }} />
                <Line type="monotone" dataKey="wickets" stroke="#f59e0b" strokeWidth={2} name="Wickets" dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Competition Breakdown */}
      <div className="card-surface p-5">
        <h3 className="text-sm font-semibold mb-3">Competition-wise Breakdown (The Hundred Kept Separate)</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
                <th className="py-2 pr-2 font-medium">Competition</th>
                <th className="py-2 px-2 font-medium">Format</th>
                <th className="py-2 px-2 text-right font-medium">M</th>
                <th className="py-2 px-2 text-right font-medium">Runs</th>
                <th className="py-2 px-2 text-right font-medium">Avg</th>
                <th className="py-2 px-2 text-right font-medium">SR</th>
                <th className="py-2 px-2 text-right font-medium">Wkts</th>
                <th className="py-2 pl-2 text-right font-medium">Econ</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {player.competitions.map((c) => (
                <tr key={c.competition_code}>
                  <td className="py-2 pr-2 font-medium">{c.competition_code}</td>
                  <td className="py-2 px-2 text-[var(--text-muted)]">{c.format_type}</td>
                  <td className="py-2 px-2 text-right tabular-nums">{c.matches}</td>
                  <td className="py-2 px-2 text-right tabular-nums">{c.runs}</td>
                  <td className="py-2 px-2 text-right tabular-nums">{fmtNum(c.bat_avg, 1)}</td>
                  <td className="py-2 px-2 text-right tabular-nums">{fmtNum(c.bat_sr, 1)}</td>
                  <td className="py-2 px-2 text-right tabular-nums">{c.wickets}</td>
                  <td className="py-2 pl-2 text-right tabular-nums">{fmtNum(c.bowl_econ, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {player.missing_fields.length > 0 && (
          <div className="mt-4 text-[11px] text-[var(--text-muted)]">
            <strong>Unavailable fields preserved as NULL (never zero-filled):</strong> {player.missing_fields.join(", ")}.
          </div>
        )}
      </div>
    </div>
  );
}
