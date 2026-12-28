"use client";

import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";
import type { EvaluationSnapshot } from "@/lib/types";
import { TEAM_COLOR_MAP } from "@/lib/utils";

export default function ComparePage() {
  const [evalData, setEvalData] = useState<EvaluationSnapshot | null>(null);
  const [codeA, setCodeA] = useState("");
  const [codeB, setCodeB] = useState("");

  useEffect(() => {
    api.latestEvaluation().then((d) => {
      setEvalData(d);
      setCodeA(d.teams[0]?.team_code || "");
      setCodeB(d.teams[1]?.team_code || d.teams[0]?.team_code || "");
    }).catch(() => {});
  }, []);

  if (!evalData) return <div className="h-96 rounded-2xl bg-[var(--surface-muted)] animate-pulse" />;

  const tA = evalData.teams.find((t) => t.team_code === codeA) || evalData.teams[0];
  const tB = evalData.teams.find((t) => t.team_code === codeB) || evalData.teams[1] || tA;
  const cA = TEAM_COLOR_MAP[tA.team_code] || "#10b981";
  const cB = TEAM_COLOR_MAP[tB.team_code] || "#f59e0b";

  const keys = Object.keys(tA.category_scores);
  const radarData = keys.map((k) => ({
    cat: tA.category_scores[k].label.replace(" and ", " & ").replace(" bowling", " Bowl").replace(" batting", " Bat"),
    [tA.team_code]: tA.category_scores[k].pct,
    [tB.team_code]: tB.category_scores[k].pct,
  }));

  const barData = keys.map((k) => ({
    cat: tA.category_scores[k].label.split(" ").slice(0, 2).join(" "),
    [tA.team_code]: Number(tA.category_scores[k].score.toFixed(2)),
    [tB.team_code]: Number(tB.category_scores[k].score.toFixed(2)),
    max: tA.category_scores[k].max_score,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Squad Comparison</h1>
          <p className="text-sm text-[var(--text-muted)]">
            Head-to-head tactical radar, category deltas, and department edges across the fixed 100-point rubric.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select value={codeA} onChange={(e) => setCodeA(e.target.value)} className="px-3 py-2 rounded-lg text-sm bg-[var(--surface)] border border-[var(--border)] font-medium">
            {evalData.teams.map((t) => <option key={t.team_code} value={t.team_code}>{t.team_code} — {t.total_score.toFixed(2)}</option>)}
          </select>
          <span className="text-xs font-semibold text-[var(--text-muted)]">vs</span>
          <select value={codeB} onChange={(e) => setCodeB(e.target.value)} className="px-3 py-2 rounded-lg text-sm bg-[var(--surface)] border border-[var(--border)] font-medium">
            {evalData.teams.map((t) => <option key={t.team_code} value={t.team_code}>{t.team_code} — {t.total_score.toFixed(2)}</option>)}
          </select>
        </div>
      </div>

      {/* Summary Banner */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="card-surface p-4 border-l-4" style={{ borderLeftColor: cA }}>
          <div className="text-xs text-[var(--text-muted)]">#{tA.rank} {tA.team_name}</div>
          <div className="text-3xl font-bold tabular-nums mt-1">{tA.total_score.toFixed(2)}<span className="text-sm text-[var(--text-muted)]">/100</span></div>
        </div>
        <div className="card-surface p-4 flex flex-col justify-center items-center text-center">
          <div className="text-xs text-[var(--text-muted)]">Overall Margin</div>
          <div className="text-2xl font-bold tabular-nums text-emerald-500 mt-1">
            {tA.total_score >= tB.total_score ? tA.team_code : tB.team_code} +{Math.abs(tA.total_score - tB.total_score).toFixed(2)}
          </div>
          {Math.abs(tA.total_score - tB.total_score) < 3 && (
            <div className="text-[10px] text-amber-500 font-medium mt-0.5">Tight margin (&lt; 3 pts)</div>
          )}
        </div>
        <div className="card-surface p-4 border-l-4" style={{ borderLeftColor: cB }}>
          <div className="text-xs text-[var(--text-muted)]">#{tB.rank} {tB.team_name}</div>
          <div className="text-3xl font-bold tabular-nums mt-1">{tB.total_score.toFixed(2)}<span className="text-sm text-[var(--text-muted)]">/100</span></div>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <div className="card-surface p-5">
          <h2 className="text-sm font-semibold mb-3">Department Profile (% of Maximum)</h2>
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <RadarChart data={radarData}>
                <PolarGrid stroke="rgba(148,163,184,0.28)" />
                <PolarAngleAxis dataKey="cat" tick={{ fontSize: 10, fill: "var(--text-muted)" }} />
                <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                <Radar name={tA.team_code} dataKey={tA.team_code} stroke={cA} fill={cA} fillOpacity={0.25} strokeWidth={2} />
                <Radar name={tB.team_code} dataKey={tB.team_code} stroke={cB} fill={cB} fillOpacity={0.2} strokeWidth={2} />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                <Tooltip contentStyle={{ backgroundColor: "var(--surface)", border: "1px solid var(--border)", borderRadius: "8px", fontSize: "12px" }} />
              </RadarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card-surface p-5">
          <h2 className="text-sm font-semibold mb-3">Category Points Comparison</h2>
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={barData} margin={{ left: -16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
                <XAxis dataKey="cat" tick={{ fontSize: 10, fill: "var(--text-muted)" }} angle={-20} textAnchor="end" height={52} />
                <YAxis tick={{ fontSize: 11, fill: "var(--text-muted)" }} />
                <Tooltip contentStyle={{ backgroundColor: "var(--surface)", border: "1px solid var(--border)", borderRadius: "8px", fontSize: "12px" }} />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                <Bar dataKey={tA.team_code} fill={cA} radius={[4, 4, 0, 0]} />
                <Bar dataKey={tB.team_code} fill={cB} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Category Delta Table */}
      <div className="card-surface p-5 overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
              <th className="py-2 pr-2 font-medium">Category</th>
              <th className="py-2 px-2 text-right font-medium">Max</th>
              <th className="py-2 px-2 text-right font-medium">{tA.team_code}</th>
              <th className="py-2 px-2 text-right font-medium">{tB.team_code}</th>
              <th className="py-2 pl-2 text-right font-medium">Edge</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {keys.map((k) => {
              const a = tA.category_scores[k];
              const b = tB.category_scores[k];
              const diff = a.score - b.score;
              return (
                <tr key={k}>
                  <td className="py-2.5 pr-2 font-medium">{a.label}</td>
                  <td className="py-2.5 px-2 text-right tabular-nums text-[var(--text-muted)]">{a.max_score.toFixed(0)}</td>
                  <td className="py-2.5 px-2 text-right tabular-nums font-semibold">{a.score.toFixed(2)}</td>
                  <td className="py-2.5 px-2 text-right tabular-nums font-semibold">{b.score.toFixed(2)}</td>
                  <td className={`py-2.5 pl-2 text-right tabular-nums font-bold ${diff > 0.01 ? "text-emerald-500" : diff < -0.01 ? "text-amber-500" : "text-[var(--text-muted)]"}`}>
                    {Math.abs(diff) < 0.01 ? "EVEN" : `${diff > 0 ? tA.team_code : tB.team_code} +${Math.abs(diff).toFixed(2)}`}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
