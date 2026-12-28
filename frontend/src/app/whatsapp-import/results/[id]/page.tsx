"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  Award,
  Check,
  Copy,
  Download,
  Image as ImageIcon,
  Share2,
  ShieldCheck,
  Trophy,
} from "lucide-react";
import { API_BASE, apiFetch } from "@/lib/api";
import type { EvaluationSnapshot } from "@/lib/types";
import { fmtNum, TEAM_COLOR_MAP } from "@/lib/utils";

interface AwardItem {
  team_name: string;
  team_code: string;
  label: string;
  score: number;
  max_score: number;
}

interface ComprehensiveResults {
  snapshot_id: number;
  session_name: string;
  methodology_version: string;
  statistical_cutoff_date: string | null;
  frozen_squad_hash: string;
  winner: { team_id: number; team_name: string; team_code: string; total_score: number; confidence_score: number };
  awards: Record<string, AwardItem>;
  team_mvps: Array<{ team_code: string; team_name: string; player_id: number; player_name: string; role: string; rating: number }>;
  most_underrated_player: { player_id: number; player_name: string; team_name: string; team_code: string; role: string; rating: number; ipl_matches: number; t20_matches: number; reason: string } | null;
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

export default function WhatsAppResultsPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<ComprehensiveResults | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [copiedWa, setCopiedWa] = useState(false);
  const [copiedLink, setCopiedLink] = useState(false);
  const [pitchKey, setPitchKey] = useState("neutral_ipl");

  useEffect(() => {
    if (!params?.id) return;
    apiFetch(`/api/whatsapp/results/${params.id}`, undefined, 30000)
      .then(async (r) => {
        if (!r.ok) throw new Error((await r.json())?.detail || "Results not found");
        return r.json();
      })
      .then(setData)
      .catch((e) => setErr(e.message));
  }, [params?.id]);

  const copyText = async (txt: string, which: "wa" | "link") => {
    await navigator.clipboard.writeText(txt);
    if (which === "wa") {
      setCopiedWa(true);
      setTimeout(() => setCopiedWa(false), 2000);
    } else {
      setCopiedLink(true);
      setTimeout(() => setCopiedLink(false), 2000);
    }
  };

  // Generate crisp, shareable PNG leaderboard image right in browser (zero external dependencies)
  const downloadLeaderboardImage = () => {
    if (!data) return;
    const width = 1080;
    const height = 280 + data.teams.length * 76 + 150;
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    // Background
    ctx.fillStyle = "#070b14";
    ctx.fillRect(0, 0, width, height);

    // Top accent strip
    ctx.fillStyle = "#10b981";
    ctx.fillRect(0, 0, width, 8);

    // Header
    ctx.fillStyle = "#10b981";
    ctx.font = "bold 20px system-ui, sans-serif";
    ctx.fillText("IPL SQUAD INTELLIGENCE  ·  OFFICIAL EVALUATION", 56, 62);
    ctx.fillStyle = "#f8fafc";
    ctx.font = "bold 40px system-ui, sans-serif";
    ctx.fillText(data.session_name.slice(0, 42), 56, 118);
    ctx.fillStyle = "#94a3b8";
    ctx.font = "20px system-ui, sans-serif";
    ctx.fillText(`Winner: ${data.winner.team_name} (${data.winner.total_score.toFixed(2)}/100)  ·  Cutoff: ${data.statistical_cutoff_date || "Latest"}`, 56, 158);

    // Standings rows
    let y = 215;
    data.teams.forEach((t, idx) => {
      const sim = data.simulation_results?.teams.find((s) => s.team_id === t.team_id);
      ctx.fillStyle = idx === 0 ? "#064e3b" : "#0f172a";
      ctx.beginPath();
      ctx.roundRect(56, y, width - 112, 62, 12);
      ctx.fill();
      ctx.strokeStyle = idx === 0 ? "#10b981" : "#1e293b";
      ctx.lineWidth = idx === 0 ? 2 : 1;
      ctx.stroke();

      ctx.fillStyle = idx === 0 ? "#34d399" : "#94a3b8";
      ctx.font = "bold 24px system-ui, sans-serif";
      ctx.fillText(`#${t.rank}`, 82, y + 39);

      ctx.fillStyle = "#f8fafc";
      ctx.font = "bold 24px system-ui, sans-serif";
      ctx.fillText(t.team_name, 145, y + 39);

      if (sim) {
        ctx.fillStyle = "#38bdf8";
        ctx.font = "600 18px system-ui, sans-serif";
        ctx.fillText(`Win ${sim.win_probability_pct.toFixed(1)}%`, width - 340, y + 38);
      }
      ctx.fillStyle = idx === 0 ? "#34d399" : "#f8fafc";
      ctx.font = "bold 26px system-ui, sans-serif";
      ctx.textAlign = "right";
      ctx.fillText(`${t.total_score.toFixed(2)}/100`, width - 82, y + 40);
      ctx.textAlign = "left";
      y += 76;
    });

    // Footer
    ctx.fillStyle = "#64748b";
    ctx.font = "16px system-ui, sans-serif";
    ctx.fillText(`Methodology ${data.methodology_version}  ·  Data: Cricsheet ODC-By 1.0  ·  Verified: ${data.verification_report.overall_status.toUpperCase()}`, 56, height - 48);

    const link = document.createElement("a");
    link.download = `ipl-leaderboard-${data.snapshot_id}.png`;
    link.href = canvas.toDataURL("image/png");
    link.click();
  };

  if (err) return <div className="card-surface p-6 text-rose-500 text-sm">{err}</div>;
  if (!data) return <div className="h-96 rounded-2xl bg-[var(--surface-muted)] animate-pulse" />;

  const pitchList = data.pitch_rankings?.[pitchKey] || [];
  const pitchOptions = Object.values(data.teams[0]?.pitch_ratings || {});

  return (
    <div className="space-y-6">
      {/* Shareable Action Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-emerald-500">
            Snapshot #{data.snapshot_id} · Cutoff {data.statistical_cutoff_date || "Latest"}
          </div>
          <h1 className="text-2xl font-bold tracking-tight">{data.session_name}</h1>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => copyText(data.whatsapp_share_text, "wa")}
            className="px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold inline-flex items-center gap-1.5"
          >
            {copiedWa ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            {copiedWa ? "Copied WhatsApp Text!" : "Copy WhatsApp Result"}
          </button>
          <button
            onClick={downloadLeaderboardImage}
            className="px-3 py-2 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs font-medium inline-flex items-center gap-1.5"
          >
            <ImageIcon className="h-3.5 w-3.5" /> PNG Image
          </button>
          <a
            href={`${API_BASE}/api/evaluations/${data.snapshot_id}/export/pdf`}
            className="px-3 py-2 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs font-medium inline-flex items-center gap-1.5"
          >
            <Download className="h-3.5 w-3.5" /> PDF
          </a>
          <a
            href={`${API_BASE}/api/whatsapp/results/${data.snapshot_id}/export/xlsx`}
            className="px-3 py-2 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs font-medium inline-flex items-center gap-1.5"
          >
            <Download className="h-3.5 w-3.5" /> Excel
          </a>
          <a
            href={`${API_BASE}/api/evaluations/${data.snapshot_id}/export/csv`}
            className="px-3 py-2 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs font-medium inline-flex items-center gap-1.5"
          >
            <Download className="h-3.5 w-3.5" /> CSV
          </a>
          <button
            onClick={() => copyText(window.location.href, "link")}
            className="px-3 py-2 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs font-medium inline-flex items-center gap-1.5"
          >
            {copiedLink ? <Check className="h-3.5 w-3.5" /> : <Share2 className="h-3.5 w-3.5" />}
            {copiedLink ? "Link Copied!" : "Share Link"}
          </button>
        </div>
      </div>

      {/* 1. Winner Hero + 19. Final Verdict */}
      <div className="card-surface p-6 border-emerald-500/35 bg-emerald-500/5 space-y-3">
        <div className="flex items-center gap-2 text-emerald-500 text-xs font-semibold uppercase tracking-wider">
          <Trophy className="h-4 w-4" /> Overall Winning Team
        </div>
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="text-3xl font-bold tracking-tight">{data.winner.team_name}</div>
            <div className="text-xs text-[var(--text-muted)] mt-1">
              Verification: <strong className="text-emerald-500 uppercase">{data.verification_report.overall_status}</strong> · Confidence: {(data.winner.confidence_score * 100).toFixed(0)}%
            </div>
          </div>
          <div className="text-4xl font-bold tabular-nums text-emerald-500">
            {data.winner.total_score.toFixed(2)}<span className="text-base text-[var(--text-muted)]">/100</span>
          </div>
        </div>
        {data.ai_summary && <p className="text-sm text-[var(--text-muted)] leading-relaxed pt-1">{data.ai_summary.narrative}</p>}
      </div>

      {/* 8–13. Department Awards Grid */}
      <div className="grid grid-cols-2 lg:grid-cols-3 gap-3">
        {Object.values(data.awards).map((a) => (
          <div key={a.label} className="card-surface p-4">
            <div className="text-[11px] text-[var(--text-muted)] flex items-center gap-1.5">
              <Award className="h-3.5 w-3.5 text-amber-400" /> {a.label}
            </div>
            <div className="text-base font-bold mt-1">{a.team_name}</div>
            <div className="text-xs text-emerald-500 font-semibold tabular-nums">{a.score.toFixed(2)} / {a.max_score.toFixed(0)}</div>
          </div>
        ))}
      </div>

      {/* 2–4 & 17. Complete Standings + 10 Dept Scores + Win Probabilities */}
      <div className="card-surface p-5 overflow-x-auto space-y-3">
        <h2 className="text-base font-semibold">Full Rankings, Department Breakdown (/100) & Title Odds</h2>
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
              <th className="py-2 pr-2">#</th>
              <th className="py-2 px-2">Team</th>
              <th className="py-2 px-2 text-right">Score</th>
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
              <th className="py-2 pl-2 text-right">Win% (95% CI)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {data.teams.map((t) => {
              const cs = t.category_scores;
              const sm = data.simulation_results?.teams.find((s) => s.team_id === t.team_id);
              return (
                <tr key={t.team_id}>
                  <td className="py-2.5 pr-2 font-bold tabular-nums">{t.rank}</td>
                  <td className="py-2.5 px-2 font-semibold whitespace-nowrap">
                    <span className="inline-block h-2 w-2 rounded-full mr-1.5" style={{ backgroundColor: TEAM_COLOR_MAP[t.team_code] || "#10b981" }} />
                    {t.team_name}
                    {!t.is_legal_xi && (
                      <span className="ml-1.5 text-[9px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-500 font-bold">PROV</span>
                    )}
                  </td>
                  <td className="py-2.5 px-2 text-right font-bold tabular-nums text-emerald-500">{t.total_score.toFixed(2)}</td>
                  <td className="py-2.5 px-1 text-right tabular-nums">{cs.top_order_batting.score.toFixed(1)}</td>
                  <td className="py-2.5 px-1 text-right tabular-nums">{cs.middle_order_batting.score.toFixed(1)}</td>
                  <td className="py-2.5 px-1 text-right tabular-nums">{cs.finishing_ability.score.toFixed(1)}</td>
                  <td className="py-2.5 px-1 text-right tabular-nums">{cs.powerplay_bowling.score.toFixed(1)}</td>
                  <td className="py-2.5 px-1 text-right tabular-nums">{cs.middle_overs_bowling.score.toFixed(1)}</td>
                  <td className="py-2.5 px-1 text-right tabular-nums">{cs.death_bowling.score.toFixed(1)}</td>
                  <td className="py-2.5 px-1 text-right tabular-nums">{cs.all_rounders.score.toFixed(1)}</td>
                  <td className="py-2.5 px-1 text-right tabular-nums">{cs.recent_t20_form.score.toFixed(1)}</td>
                  <td className="py-2.5 px-1 text-right tabular-nums">{cs.team_balance_flexibility.score.toFixed(1)}</td>
                  <td className="py-2.5 px-1 text-right tabular-nums">{cs.bench_impact_player.score.toFixed(1)}</td>
                  <td className="py-2.5 pl-2 text-right tabular-nums whitespace-nowrap">
                    {sm ? `${sm.win_probability_pct.toFixed(1)}% · PO ${sm.playoff_probability_pct.toFixed(1)}%` : "Excluded"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* 14 & 15. Team MVPs + Most Underrated Player */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card-surface p-5 space-y-3">
          <h2 className="text-base font-semibold">Most Valuable Player per Squad</h2>
          <div className="divide-y divide-[var(--border)] text-xs">
            {data.team_mvps.map((m) => (
              <div key={m.team_code} className="py-2 flex items-center justify-between">
                <div>
                  <span className="font-semibold text-[var(--text-muted)] mr-2">{m.team_code}</span>
                  <Link href={`/players/${m.player_id}`} className="font-medium hover:text-emerald-500">{m.player_name}</Link>
                  <span className="text-[var(--text-muted)] ml-1.5">· {m.role}</span>
                </div>
                <span className="font-bold tabular-nums text-emerald-500">{m.rating.toFixed(2)}/10</span>
              </div>
            ))}
          </div>
        </div>

        <div className="card-surface p-5 space-y-3">
          <h2 className="text-base font-semibold">Most Underrated Player</h2>
          {data.most_underrated_player ? (
            <div className="p-4 rounded-xl bg-sky-500/8 border border-sky-500/25 space-y-1.5">
              <div className="flex justify-between items-center">
                <Link href={`/players/${data.most_underrated_player.player_id}`} className="text-lg font-bold hover:text-emerald-500">
                  {data.most_underrated_player.player_name}
                </Link>
                <span className="text-xl font-bold tabular-nums text-sky-400">{data.most_underrated_player.rating.toFixed(2)}/10</span>
              </div>
              <div className="text-xs text-[var(--text-muted)]">
                {data.most_underrated_player.team_name} · {data.most_underrated_player.role}
              </div>
              <p className="text-xs pt-1">{data.most_underrated_player.reason}</p>
            </div>
          ) : (
            <p className="text-xs text-[var(--text-muted)]">All standout performers have substantial IPL exposure (≥35 matches).</p>
          )}
        </div>
      </div>

      {/* 18. Detailed Top-2 Comparison */}
      {data.top2_comparison && (
        <div className="card-surface p-5 space-y-3 overflow-x-auto">
          <h2 className="text-base font-semibold">
            Top-2 Head-to-Head: {data.top2_comparison.team1_name} vs {data.top2_comparison.team2_name} (Margin: +{data.top2_comparison.margin.toFixed(2)})
          </h2>
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
                <th className="py-2 pr-2">Department</th>
                <th className="py-2 px-2 text-right">{data.top2_comparison.team1_code}</th>
                <th className="py-2 px-2 text-right">{data.top2_comparison.team2_code}</th>
                <th className="py-2 pl-2 text-right">Edge</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {data.top2_comparison.categories.map((c) => (
                <tr key={c.key}>
                  <td className="py-2 pr-2 font-medium">{c.label} (/{c.max_score.toFixed(0)})</td>
                  <td className="py-2 px-2 text-right tabular-nums">{c.team1_score.toFixed(2)}</td>
                  <td className="py-2 px-2 text-right tabular-nums">{c.team2_score.toFixed(2)}</td>
                  <td className={`py-2 pl-2 text-right font-bold tabular-nums ${c.delta > 0.01 ? "text-emerald-500" : c.delta < -0.01 ? "text-amber-500" : "text-[var(--text-muted)]"}`}>
                    {c.edge === "EVEN" ? "EVEN" : `${c.edge} +${Math.abs(c.delta).toFixed(2)}`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* 16. Pitch-Wise Rankings */}
      <div className="card-surface p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold">Pitch-Wise Team Rankings</h2>
          <select value={pitchKey} onChange={(e) => setPitchKey(e.target.value)} className="px-3 py-1.5 rounded-lg text-xs bg-[var(--surface-muted)] border border-[var(--border)]">
            {pitchOptions.map((po) => <option key={po.code} value={po.code}>{po.name}</option>)}
          </select>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5 text-xs">
          {pitchList.map((pr) => (
            <div key={pr.team_code} className="p-3 rounded-xl bg-[var(--surface-muted)] border border-[var(--border)]">
              <div className="flex justify-between font-semibold">
                <span>#{pr.rank} {pr.team_code}</span>
                <span className="text-emerald-500 tabular-nums">{pr.score_10.toFixed(2)}</span>
              </div>
              <div className="text-[10px] text-[var(--text-muted)] truncate mt-1">{pr.advantages.join(", ")}</div>
            </div>
          ))}
        </div>
      </div>

      {/* 5–7. Individual Team Breakdowns, Strengths/Weaknesses & Player-by-Player Ratings */}
      <div className="space-y-4">
        <h2 className="text-lg font-bold">Squad-by-Squad Legal XIs & Player Ratings (/10)</h2>
        {data.teams.map((t) => {
          const bal = t.playing_xis.balanced;
          return (
            <div key={t.team_id} className="card-surface p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-bold text-base">#{t.rank} {t.team_name} ({t.total_score.toFixed(2)}/100)</div>
                <div className="text-xs text-[var(--text-muted)]">
                  Best: {t.tactical_summary.strengths.join(", ")} · Risk: {t.tactical_summary.weaknesses.join(", ")}
                </div>
              </div>
              <div className="text-xs text-[var(--text-muted)]">
                <strong>Legal XI:</strong> {bal.playing_xi.map((p, i) => `${i + 1}. ${p.official_name}${p.is_overseas ? " (OS)" : ""}`).join(", ")}
                {bal.best_impact_player && <span className="text-amber-500 font-medium"> · Impact: {bal.best_impact_player.official_name}</span>}
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-2 text-xs">
                {t.frozen_squad_players.map((p) => (
                  <Link key={p.id} href={`/players/${p.id}`} className="p-2 rounded-lg bg-[var(--surface-muted)]/60 border border-[var(--border)] flex justify-between items-center hover:border-emerald-500/40">
                    <span className="truncate pr-2">{p.official_name}{p.is_overseas ? " *" : ""}</span>
                    <span className="font-bold tabular-nums text-emerald-500 shrink-0">{fmtNum(p.overall_rating, 2)}</span>
                  </Link>
                ))}
              </div>
            </div>
          );
        })}
      </div>

      {/* 20. Evidence & Sources */}
      <div className="card-surface p-5 space-y-2 text-xs">
        <div className="flex items-center gap-2 font-semibold text-sm">
          <ShieldCheck className="h-4 w-4 text-emerald-500" />
          Statistical Evidence, Verification & WhatsApp Share Preview
        </div>
        <pre className="p-3.5 rounded-xl bg-[var(--surface-muted)] border border-[var(--border)] whitespace-pre-wrap text-[11px] font-mono leading-relaxed">
          {data.whatsapp_share_text}
        </pre>
        <div className="text-[11px] text-[var(--text-muted)] pt-1">
          Sources: {data.sources.map((s) => s.name.replace("Cricsheet — ", "")).join(" · ")} (ODC-By 1.0) · Hash: <code>{data.frozen_squad_hash}</code>
        </div>
      </div>
    </div>
  );
}
