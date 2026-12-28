"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowLeft,
  Check,
  ChevronDown,
  Copy,
  Download,
  Image as ImageIcon,
  Share2,
  ShieldCheck,
  Trophy,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { API_BASE, apiFetch } from "@/lib/api";
import { CricketField } from "@/components/cricket/CricketField";
import type { EvaluationSnapshot } from "@/lib/types";
import { fmtNum, TEAM_COLOR_MAP } from "@/lib/utils";

interface AwardItem { team_name: string; team_code: string; label: string; score: number; max_score: number }
interface ResultsPayload {
  snapshot_id: number;
  session_name: string;
  methodology_version: string;
  statistical_cutoff_date: string | null;
  frozen_squad_hash: string;
  winner: { team_id: number; team_name: string; team_code: string; total_score: number; confidence_score: number };
  awards: Record<string, AwardItem>;
  top2_comparison: {
    team1_code: string; team1_name: string; team1_score: number;
    team2_code: string; team2_name: string; team2_score: number;
    margin: number;
    categories: Array<{ key: string; label: string; max_score: number; team1_score: number; team2_score: number; delta: number; edge: string }>;
  } | null;
  ai_summary: EvaluationSnapshot["ai_summary"];
  verification_report: EvaluationSnapshot["verification_report"];
  simulation_results: EvaluationSnapshot["simulation_results"];
  pitch_rankings: EvaluationSnapshot["pitch_rankings"];
  whatsapp_share_text: string;
  sources: Array<{ name: string; url: string; license: string; matches_ingested: number; cutoff_date: string | null }>;
  teams: EvaluationSnapshot["teams"];
}

function Expandable({ title, subtitle, defaultOpen = false, children }: { title: string; subtitle?: string; defaultOpen?: boolean; children: React.ReactNode }) {
  return (
    <details open={defaultOpen} className="group card-surface overflow-hidden">
      <summary className="list-none cursor-pointer p-5 flex items-center justify-between gap-4 hover:bg-[var(--surface-muted)]/40 transition-colors">
        <div>
          <h2 className="text-base font-semibold">{title}</h2>
          {subtitle && <p className="text-xs text-[var(--text-muted)] mt-0.5">{subtitle}</p>}
        </div>
        <ChevronDown className="h-4 w-4 text-[var(--text-muted)] transition-transform group-open:rotate-180 shrink-0" />
      </summary>
      <div className="px-5 pb-5 pt-2 border-t border-[var(--border)]">{children}</div>
    </details>
  );
}

export default function CleanResultsPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<ResultsPayload | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [copied, setCopied] = useState<"wa" | "link" | null>(null);
  const [selectedXiTeam, setSelectedXiTeam] = useState<string>("");
  const [selectedPitch, setSelectedPitch] = useState("neutral_ipl");

  useEffect(() => {
    if (!params?.id) return;
    apiFetch(`/api/whatsapp/results/${params.id}`, undefined, 30000)
      .then(async (r) => {
        if (!r.ok) throw new Error((await r.json())?.detail || "Results not found");
        return r.json();
      })
      .then((d: ResultsPayload) => {
        setData(d);
        setSelectedXiTeam(d.teams[0]?.team_code || "");
      })
      .catch((e) => setErr(e.message));
  }, [params?.id]);

  const copy = async (txt: string, kind: "wa" | "link") => {
    await navigator.clipboard.writeText(txt);
    setCopied(kind);
    setTimeout(() => setCopied(null), 1800);
  };

  const downloadPng = () => {
    if (!data) return;
    const width = 1080;
    const height = 270 + data.teams.length * 74 + 100;
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.fillStyle = "#070b14";
    ctx.fillRect(0, 0, width, height);
    ctx.fillStyle = "#10b981";
    ctx.fillRect(0, 0, width, 8);
    ctx.font = "bold 20px system-ui, sans-serif";
    ctx.fillText("IPL SQUAD ANALYSER  ·  VERIFIED EVALUATION", 56, 58);
    ctx.fillStyle = "#f8fafc";
    ctx.font = "bold 36px system-ui, sans-serif";
    ctx.fillText(`Winner: ${data.winner.team_name} (${data.winner.total_score.toFixed(2)}/100)`, 56, 112);
    ctx.fillStyle = "#94a3b8";
    ctx.font = "18px system-ui, sans-serif";
    ctx.fillText(`${data.session_name}  ·  Cutoff ${data.statistical_cutoff_date || "Latest"}`, 56, 148);
    let y = 195;
    data.teams.forEach((t, idx) => {
      const sm = data.simulation_results?.teams.find((s) => s.team_id === t.team_id);
      ctx.fillStyle = idx === 0 ? "#064e3b" : "#0f172a";
      ctx.beginPath();
      ctx.roundRect(56, y, width - 112, 58, 10);
      ctx.fill();
      ctx.fillStyle = idx === 0 ? "#34d399" : "#94a3b8";
      ctx.font = "bold 22px system-ui, sans-serif";
      ctx.fillText(`#${t.rank}`, 80, y + 36);
      ctx.fillStyle = "#f8fafc";
      ctx.fillText(t.team_name, 140, y + 36);
      if (sm) {
        ctx.fillStyle = "#38bdf8";
        ctx.font = "600 17px system-ui, sans-serif";
        ctx.fillText(`Win ${sm.win_probability_pct.toFixed(1)}% · PO ${sm.playoff_probability_pct.toFixed(1)}%`, width - 385, y + 35);
      }
      if (!t.is_legal_xi) {
        ctx.fillStyle = "#f59e0b";
        ctx.font = "bold 12px system-ui, sans-serif";
        ctx.fillText("PROVISIONAL", width - 510, y + 34);
      }
      ctx.textAlign = "right";
      ctx.fillStyle = idx === 0 ? "#34d399" : "#f8fafc";
      ctx.font = "bold 24px system-ui, sans-serif";
      ctx.fillText(`${t.total_score.toFixed(2)}/100`, width - 80, y + 37);
      ctx.textAlign = "left";
      y += 74;
    });
    ctx.fillStyle = "#64748b";
    ctx.font = "15px system-ui, sans-serif";
    ctx.fillText(`Methodology ${data.methodology_version}  ·  Cricsheet ODC-By 1.0`, 56, height - 38);
    const a = document.createElement("a");
    a.download = `ipl-results-${data.snapshot_id}.png`;
    a.href = canvas.toDataURL("image/png");
    a.click();
  };

  if (err) return <div className="card-surface p-6 text-rose-500 text-sm">{err}</div>;
  if (!data) return <div className="h-96 rounded-2xl bg-[var(--surface-muted)] animate-pulse" />;

  const chartData = data.teams.map((t) => ({
    name: t.team_name,
    code: t.team_code,
    score: Number(t.total_score.toFixed(2)),
    color: TEAM_COLOR_MAP[t.team_code] || "#10b981",
  }));

  const xiTeam = data.teams.find((t) => t.team_code === selectedXiTeam) || data.teams[0];
  const xiBal = xiTeam?.playing_xis.balanced;
  const pitchOptions = Object.values(data.teams[0]?.pitch_ratings || {});
  const pitchList = data.pitch_rankings?.[selectedPitch] || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/" className="inline-flex items-center gap-1.5 text-xs text-[var(--text-muted)] hover:text-emerald-500">
          <ArrowLeft className="h-3.5 w-3.5" /> Analyse Another Set of Squads
        </Link>
        <div className="flex flex-wrap gap-1.5">
          <Link href={`/insights?snapshot=${data.snapshot_id}`} className="px-3 py-1.5 rounded-lg border border-emerald-500/40 text-emerald-500 hover:bg-emerald-500/10 text-xs font-medium inline-flex items-center gap-1">
            Deep Insights
          </Link>
          <button onClick={() => copy(data.whatsapp_share_text, "wa")} className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium inline-flex items-center gap-1">
            {copied === "wa" ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            {copied === "wa" ? "Copied" : "Copy Summary"}
          </button>
          <button onClick={downloadPng} className="px-3 py-1.5 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs font-medium inline-flex items-center gap-1">
            <ImageIcon className="h-3.5 w-3.5" /> PNG
          </button>
          <a href={`${API_BASE}/api/evaluations/${data.snapshot_id}/export/pdf`} className="px-3 py-1.5 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs font-medium inline-flex items-center gap-1">
            <Download className="h-3.5 w-3.5" /> PDF
          </a>
          <a href={`${API_BASE}/api/whatsapp/results/${data.snapshot_id}/export/xlsx`} className="px-3 py-1.5 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs font-medium inline-flex items-center gap-1">
            <Download className="h-3.5 w-3.5" /> Excel
          </a>
          <button onClick={() => copy(window.location.href, "link")} className="px-3 py-1.5 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs font-medium inline-flex items-center gap-1">
            {copied === "link" ? <Check className="h-3.5 w-3.5" /> : <Share2 className="h-3.5 w-3.5" />}
            {copied === "link" ? "Copied" : "Link"}
          </button>
        </div>
      </div>

      {/* Winner Hero + Final Verdict */}
      <div className="card-surface p-6 sm:p-8 border-emerald-500/35 bg-emerald-500/5 space-y-4">
        <div className="flex items-center gap-2 text-emerald-500 text-xs font-semibold uppercase tracking-wider">
          <Trophy className="h-4 w-4" /> Overall Winner
        </div>
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{data.winner.team_name}</h1>
            <div className="text-xs text-[var(--text-muted)] mt-1">
              Data cutoff {data.statistical_cutoff_date || "Latest"} · Verified {data.verification_report.overall_status.toUpperCase()} · Confidence {(data.winner.confidence_score * 100).toFixed(0)}%
            </div>
          </div>
          <div className="text-4xl sm:text-5xl font-bold tabular-nums text-emerald-500">
            {data.winner.total_score.toFixed(2)}<span className="text-base text-[var(--text-muted)]">/100</span>
          </div>
        </div>
        {data.ai_summary && <p className="text-sm text-[var(--text-muted)] leading-relaxed">{data.ai_summary.narrative}</p>}
      </div>

      {/* Rankings + Win Probabilities (Always Visible) */}
      <div className="card-surface p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold">Team Rankings & Title Odds</h2>
          <div className="flex gap-3 text-xs">
            <span className="text-[var(--text-muted)]">Best Batting: <strong className="text-[var(--text)]">{data.awards.best_batting_team?.team_name}</strong></span>
            <span className="text-[var(--text-muted)]">Best Bowling: <strong className="text-[var(--text)]">{data.awards.best_bowling_team?.team_name}</strong></span>
          </div>
        </div>
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ left: -16 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
              <XAxis dataKey="name" tick={{ fontSize: 12, fill: "var(--text-muted)" }} />
              <YAxis domain={[0, 85]} tick={{ fontSize: 11, fill: "var(--text-muted)" }} />
              <Tooltip
                cursor={{ fill: "rgba(148,163,184,0.08)" }}
                contentStyle={{ backgroundColor: "var(--surface)", border: "1px solid var(--border)", borderRadius: "8px", fontSize: "12px", color: "var(--text)" }}
                itemStyle={{ color: "var(--text)" }}
                labelStyle={{ color: "var(--text-muted)", marginBottom: "2px" }}
                formatter={(v: unknown) => [`${Number(v).toFixed(2)}/100`, "Score"]}
              />
              <Bar dataKey="score" radius={[6, 6, 0, 0]} maxBarSize={54}>
                {chartData.map((d) => <Cell key={d.code} fill={d.color} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="divide-y divide-[var(--border)] text-sm">
          {data.teams.map((t) => {
            const sm = data.simulation_results?.teams.find((s) => s.team_id === t.team_id);
            const warns = t.tactical_summary.eligibility_warnings || [];
            return (
              <div key={t.team_id} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 sm:gap-4">
                <div className="flex items-start gap-3 min-w-0">
                  <span className="w-7 text-sm font-bold text-[var(--text-muted)] tabular-nums shrink-0 mt-0.5">#{t.rank}</span>
                  <div className="min-w-0">
                    <div className="font-semibold flex flex-wrap items-center gap-2">
                      <span>{t.team_name}</span>
                      {t.is_legal_xi ? (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-500 font-semibold">IPL LEGAL</span>
                      ) : (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-500 font-semibold">PROVISIONAL</span>
                      )}
                    </div>
                    <div className="text-[11px] text-[var(--text-muted)] truncate">
                      {t.tactical_summary.strengths[0] || t.tactical_summary.verdict_note}
                    </div>
                    {warns.length > 0 && (
                      <div className="text-[10px] text-amber-500 mt-0.5">{warns.join(" · ")}</div>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-5 shrink-0 text-right pl-10 sm:pl-0">
                  {sm ? (
                    <div>
                      <div className="text-xs font-semibold text-sky-400 tabular-nums">{sm.win_probability_pct.toFixed(1)}% win · {sm.playoff_probability_pct.toFixed(1)}% PO</div>
                      <div className="text-[10px] text-[var(--text-muted)] tabular-nums">CI {sm.win_prob_ci_95[0]}–{sm.win_prob_ci_95[1]}%</div>
                    </div>
                  ) : (
                    <div className="text-[11px] text-[var(--text-muted)]">Excluded (strict mode)</div>
                  )}
                  <div className="text-xl font-bold tabular-nums text-emerald-500">{t.total_score.toFixed(2)}</div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Expandable Detailed Sections */}
      <Expandable title="Department-Wise Comparison" subtitle="All 10 fixed scoring categories summing to 100 points">
        <div className="overflow-x-auto pt-2">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
                <th className="py-2 pr-2">Team</th>
                <th className="py-2 px-1 text-right">Top</th>
                <th className="py-2 px-1 text-right">Mid</th>
                <th className="py-2 px-1 text-right">Fin</th>
                <th className="py-2 px-1 text-right">PP</th>
                <th className="py-2 px-1 text-right">MidB</th>
                <th className="py-2 px-1 text-right">Death</th>
                <th className="py-2 px-1 text-right">AR</th>
                <th className="py-2 px-1 text-right">Form</th>
                <th className="py-2 px-1 text-right">Bal</th>
                <th className="py-2 pl-1 pr-2 text-right">B/I</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {data.teams.map((t) => {
                const cs = t.category_scores;
                return (
                  <tr key={t.team_id}>
                    <td className="py-2 pr-2 font-semibold">{t.team_name}</td>
                    <td className="py-2 px-1 text-right tabular-nums">{cs.top_order_batting.score.toFixed(1)}</td>
                    <td className="py-2 px-1 text-right tabular-nums">{cs.middle_order_batting.score.toFixed(1)}</td>
                    <td className="py-2 px-1 text-right tabular-nums">{cs.finishing_ability.score.toFixed(1)}</td>
                    <td className="py-2 px-1 text-right tabular-nums">{cs.powerplay_bowling.score.toFixed(1)}</td>
                    <td className="py-2 px-1 text-right tabular-nums">{cs.middle_overs_bowling.score.toFixed(1)}</td>
                    <td className="py-2 px-1 text-right tabular-nums font-semibold">{cs.death_bowling.score.toFixed(1)}</td>
                    <td className="py-2 px-1 text-right tabular-nums">{cs.all_rounders.score.toFixed(1)}</td>
                    <td className="py-2 px-1 text-right tabular-nums">{cs.recent_t20_form.score.toFixed(1)}</td>
                    <td className="py-2 px-1 text-right tabular-nums">{cs.team_balance_flexibility.score.toFixed(1)}</td>
                    <td className="py-2 pl-1 pr-2 text-right tabular-nums">{cs.bench_impact_player.score.toFixed(1)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Expandable>

      <Expandable title="Best Playing XI for Each Team" subtitle="Optimized via Google OR-Tools under IPL overseas, keeper & bowling rules">
        <div className="space-y-4 pt-2">
          <div className="flex flex-wrap gap-2">
            {data.teams.map((t) => (
              <button
                key={t.team_code}
                onClick={() => setSelectedXiTeam(t.team_code)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
                  selectedXiTeam === t.team_code
                    ? "bg-emerald-600 text-white border-emerald-500"
                    : "border-[var(--border)] text-[var(--text-muted)]"
                }`}
              >
                {t.team_name}
              </button>
            ))}
          </div>
          {xiBal && xiBal.playing_xi.length > 0 ? (
            <div className="space-y-3">
              {!xiBal.is_legal && xiBal.violated_constraints.length > 0 && (
                <div className="p-3 rounded-xl border border-amber-500/35 bg-amber-500/10 text-xs text-amber-500">
                  <strong>Provisional XI — Strict IPL warnings:</strong> {xiBal.violated_constraints.join(" · ")}
                </div>
              )}
              <CricketField players={xiBal.playing_xi} captainId={xiBal.captain?.id} wkId={xiBal.wicketkeeper?.id} impactPlayer={xiBal.best_impact_player} />
              {xiTeam?.tactical_summary?.bowling_plan && (
                <div className="p-3.5 rounded-xl border border-[var(--border)] bg-[var(--surface-muted)]/30 space-y-2 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <strong>20-Over Bowling Plan ({xiTeam.tactical_summary.bowling_plan.total_overs_allocated}/20 overs)</strong>
                    <span className="text-[var(--text-muted)]">
                      PP {xiTeam.tactical_summary.bowling_plan.phase_effectiveness_10.powerplay.toFixed(1)} ·{" "}
                      Mid {xiTeam.tactical_summary.bowling_plan.phase_effectiveness_10.middle.toFixed(1)} ·{" "}
                      Death {xiTeam.tactical_summary.bowling_plan.phase_effectiveness_10.death.toFixed(1)}
                    </span>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-[11px]">
                      <thead className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
                        <tr>
                          <th className="py-1 pr-2">Bowler</th>
                          <th className="py-1 px-2 text-right">PP (1–6)</th>
                          <th className="py-1 px-2 text-right">Mid (7–15)</th>
                          <th className="py-1 px-2 text-right">Death (16–20)</th>
                          <th className="py-1 pl-2 text-right">Total</th>
                        </tr>
                      </thead>
                      <tbody>
                        {xiTeam.tactical_summary.bowling_plan.bowlers.map((b) => (
                          <tr key={b.player_id} className="border-b border-[var(--border)]/40 tabular-nums">
                            <td className="py-1 pr-2">{b.name}{b.is_impact_sub ? " (IMP)" : ""}</td>
                            <td className="py-1 px-2 text-right">{b.pp_overs}</td>
                            <td className="py-1 px-2 text-right">{b.mid_overs}</td>
                            <td className="py-1 px-2 text-right">{b.death_overs}</td>
                            <td className="py-1 pl-2 text-right font-semibold">{b.total_overs}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {xiTeam.tactical_summary.v1_score !== undefined && xiTeam.tactical_summary.v2_score !== undefined && (
                    <div className="text-[11px] text-[var(--text-muted)] pt-1">
                      Version Compare: V1 <strong>{xiTeam.tactical_summary.v1_score.toFixed(2)}</strong> vs V2 <strong>{xiTeam.tactical_summary.v2_score.toFixed(2)}</strong>{" "}
                      ({(xiTeam.tactical_summary.score_delta_v2_minus_v1 || 0) >= 0 ? "+" : ""}{(xiTeam.tactical_summary.score_delta_v2_minus_v1 || 0).toFixed(2)})
                      {xiTeam.tactical_summary.best_matchup && (
                        <> · Best Matchup: <strong className="text-emerald-500">{xiTeam.tactical_summary.best_matchup.opponent_name}</strong></>
                      )}
                      {xiTeam.tactical_summary.worst_matchup && (
                        <> · Toughest: <strong className="text-amber-500">{xiTeam.tactical_summary.worst_matchup.opponent_name}</strong></>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div className="p-4 rounded-xl border border-rose-500/30 bg-rose-500/10 text-xs text-rose-400">
              No XI available: {(xiBal?.violated_constraints || []).join(" ")}
            </div>
          )}
        </div>
      </Expandable>

      <Expandable title="Individual Player Ratings & Strengths / Weaknesses" subtitle="Click any player for full phase-wise evidence">
        <div className="space-y-5 pt-2">
          {data.teams.map((t) => (
            <div key={t.team_id} className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-semibold text-sm">{t.team_name}</div>
                <div className="text-[11px] text-[var(--text-muted)]">
                  <span className="text-emerald-500">Strength:</span> {t.tactical_summary.strengths[0]} ·{" "}
                  <span className="text-amber-500">Watch:</span> {t.tactical_summary.weaknesses[0]}
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 text-xs">
                {t.frozen_squad_players.map((p) => (
                  <Link key={p.id} href={`/players/${p.id}`} className="p-2.5 rounded-lg bg-[var(--surface-muted)]/60 border border-[var(--border)] flex justify-between items-center hover:border-emerald-500/40">
                    <span className="truncate pr-2">{p.official_name}{p.is_overseas ? " (OS)" : ""}</span>
                    <span className="font-bold tabular-nums text-emerald-500">{fmtNum(p.overall_rating, 2)}</span>
                  </Link>
                ))}
              </div>
            </div>
          ))}
        </div>
      </Expandable>

      <Expandable title="Pitch-Wise Performance (10 Conditions)" subtitle="Historical venue profiles & scenario ratings out of 10">
        <div className="space-y-3 pt-2">
          <select value={selectedPitch} onChange={(e) => setSelectedPitch(e.target.value)} className="px-3 py-2 rounded-lg text-xs bg-[var(--surface-muted)] border border-[var(--border)]">
            {pitchOptions.map((po) => <option key={po.code} value={po.code}>{po.name}</option>)}
          </select>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
            {pitchList.map((pr) => (
              <div key={pr.team_code} className="p-3 rounded-xl bg-[var(--surface-muted)] border border-[var(--border)]">
                <div className="flex justify-between font-semibold">
                  <span>#{pr.rank} {pr.team_name}</span>
                  <span className="text-emerald-500 tabular-nums">{pr.score_10.toFixed(2)}/10</span>
                </div>
                <div className="text-[10px] text-[var(--text-muted)] mt-1">{pr.advantages.join(", ")}</div>
              </div>
            ))}
          </div>
        </div>
      </Expandable>

      <Expandable title="Verified Statistical Sources & Methodology" subtitle={`${data.methodology_version} · Snapshot #${data.snapshot_id}`}>
        <div className="space-y-3 pt-2 text-xs text-[var(--text-muted)]">
          <div className="flex items-center gap-2 text-emerald-500 font-semibold">
            <ShieldCheck className="h-4 w-4" /> Independent verification: {data.verification_report.overall_status.toUpperCase()}
          </div>
          <p>
            Ball-by-ball statistics sourced from Cricsheet (ODC-By 1.0) covering 13 competitions including IPL 2008–2026, T20Is, SMAT, BBL, SA20, ILT20, PSL, CPL, MLC, T20 Blast, BPL, LPL, and The Hundred (kept separate as 100-ball). Unavailable metadata stays NULL and is never fabricated.
          </p>
          <p>
            Visit <Link href="/research" className="text-emerald-500 hover:underline">Sources & Accuracy</Link> for full SHA-256 checksums, factual extraction audit results, and chronological model backtests.
          </p>
        </div>
      </Expandable>
    </div>
  );
}
