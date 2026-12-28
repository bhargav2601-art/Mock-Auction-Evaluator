"use client";

import React, { useEffect, useState } from "react";
import { Play, Info } from "lucide-react";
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
import { api } from "@/lib/api";
import type { EvaluationSnapshot, SimulationResults } from "@/lib/types";
import { TEAM_COLOR_MAP } from "@/lib/utils";

export default function SimulatorPage() {
  const [evalData, setEvalData] = useState<EvaluationSnapshot | null>(null);
  const [sim, setSim] = useState<SimulationResults | null>(null);
  const [iterations, setIterations] = useState(5000);
  const [variance, setVariance] = useState(1.0);
  const [tossAdv, setTossAdv] = useState(0.02);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    api.latestEvaluation().then((d) => {
      setEvalData(d);
      setSim(d.simulation_results);
    }).catch(() => {});
  }, []);

  const runCustomSim = async () => {
    if (!evalData) return;
    setRunning(true);
    try {
      const res = await api.resimulate(evalData.id, {
        iterations,
        matches_per_pair: 2,
        rating_spread: 11.5,
        match_variance: variance,
        toss_advantage: tossAdv,
        seed: 42,
      });
      setSim(res);
    } finally {
      setRunning(false);
    }
  };

  if (!evalData || !sim) return <div className="h-96 rounded-2xl bg-[var(--surface-muted)] animate-pulse" />;

  const chartData = sim.teams.map((t) => ({
    code: t.team_code,
    win: t.win_probability_pct,
    playoff: t.playoff_probability_pct,
    color: TEAM_COLOR_MAP[t.team_code] || "#10b981",
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Monte Carlo Tournament Simulator</h1>
          <p className="text-sm text-[var(--text-muted)]">
            {sim.format} · {sim.iterations.toLocaleString()} simulated tournaments · Probability sum check: <strong>{sim.probability_sum_check.toFixed(1)}%</strong>
          </p>
        </div>
      </div>

      {/* Controls */}
      <div className="card-surface p-4 flex flex-wrap items-end gap-4">
        <div>
          <label className="block text-[11px] text-[var(--text-muted)] mb-1">Iterations</label>
          <select value={iterations} onChange={(e) => setIterations(Number(e.target.value))} className="px-3 py-1.5 rounded-lg text-xs bg-[var(--surface-muted)] border border-[var(--border)]">
            <option value={1000}>1,000 seasons</option>
            <option value={5000}>5,000 seasons</option>
            <option value={10000}>10,000 seasons</option>
            <option value={20000}>20,000 seasons</option>
          </select>
        </div>
        <div>
          <label className="block text-[11px] text-[var(--text-muted)] mb-1">T20 Match Variance ({variance.toFixed(2)}×)</label>
          <input type="range" min="0.5" max="2.0" step="0.1" value={variance} onChange={(e) => setVariance(Number(e.target.value))} className="w-36 accent-emerald-500" />
        </div>
        <div>
          <label className="block text-[11px] text-[var(--text-muted)] mb-1">Toss Advantage (±{(tossAdv * 100).toFixed(0)}%)</label>
          <input type="range" min="0" max="0.08" step="0.01" value={tossAdv} onChange={(e) => setTossAdv(Number(e.target.value))} className="w-36 accent-emerald-500" />
        </div>
        <button
          onClick={runCustomSim}
          disabled={running}
          className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold inline-flex items-center gap-1.5 disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          {running ? "Simulating…" : "Re-run Simulation"}
        </button>
      </div>

      {/* Win Probability Chart */}
      <div className="card-surface p-5">
        <h2 className="text-sm font-semibold mb-3">Title-Winning Probabilities (Exact Sum = {sim.probability_sum_check.toFixed(1)}%)</h2>
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ left: -12 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" vertical={false} />
              <XAxis dataKey="code" tick={{ fontSize: 12, fill: "var(--text-muted)" }} />
              <YAxis unit="%" tick={{ fontSize: 11, fill: "var(--text-muted)" }} />
              <Tooltip
                contentStyle={{ backgroundColor: "var(--surface)", border: "1px solid var(--border)", borderRadius: "8px", fontSize: "12px" }}
                formatter={(v: unknown) => [`${Number(v).toFixed(1)}%`, "Win Probability"]}
              />
              <Bar dataKey="win" radius={[6, 6, 0, 0]} maxBarSize={48}>
                {chartData.map((d) => <Cell key={d.code} fill={d.color} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Predicted Standings Table */}
      <div className="card-surface p-5 overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
              <th className="py-2 pr-2 font-medium">Team</th>
              <th className="py-2 px-2 text-right font-medium">Rating</th>
              <th className="py-2 px-2 text-right font-medium">Win %</th>
              <th className="py-2 px-2 text-right font-medium">95% CI</th>
              <th className="py-2 px-2 text-right font-medium">Final %</th>
              <th className="py-2 px-2 text-right font-medium">Playoff %</th>
              <th className="py-2 px-2 text-right font-medium">Exp. Rank</th>
              <th className="py-2 pl-2 text-right font-medium">Exp. Wins (P10–P90)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {sim.teams.map((t) => (
              <tr key={t.team_code}>
                <td className="py-2.5 pr-2 font-semibold">
                  {t.team_name} ({t.team_code})
                  {t.is_legal_xi === false && (
                    <span className="ml-1.5 text-[9px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-500 font-bold">PROVISIONAL</span>
                  )}
                </td>
                <td className="py-2.5 px-2 text-right tabular-nums">{t.rating_100.toFixed(2)}</td>
                <td className="py-2.5 px-2 text-right tabular-nums font-bold text-emerald-500">{t.win_probability_pct.toFixed(1)}%</td>
                <td className="py-2.5 px-2 text-right tabular-nums text-[var(--text-muted)]">{t.win_prob_ci_95[0].toFixed(1)}–{t.win_prob_ci_95[1].toFixed(1)}%</td>
                <td className="py-2.5 px-2 text-right tabular-nums">{t.final_probability_pct.toFixed(1)}%</td>
                <td className="py-2.5 px-2 text-right tabular-nums font-medium">{t.playoff_probability_pct.toFixed(1)}%</td>
                <td className="py-2.5 px-2 text-right tabular-nums">#{t.expected_rank.toFixed(2)}</td>
                <td className="py-2.5 pl-2 text-right tabular-nums text-[var(--text-muted)]">{t.expected_wins.toFixed(1)} ({t.wins_p10_p90[0]}–{t.wins_p10_p90[1]})</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="text-xs text-[var(--text-muted)] bg-[var(--surface)] border border-[var(--border)] p-4 rounded-xl flex gap-2.5">
        <Info className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
        <span>{sim.disclaimer}</span>
      </div>
    </div>
  );
}
