"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { api } from "@/lib/api";
import type { PlayerSummary } from "@/lib/types";
import { fmtNum, ratingColorClass, roleBadgeClass } from "@/lib/utils";

export default function PlayersPage() {
  const [items, setItems] = useState<PlayerSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [role, setRole] = useState("all");
  const [overseas, setOverseas] = useState("all");
  const [sortBy, setSortBy] = useState("overall_rating");
  const [minMatches, setMinMatches] = useState(15);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api.listPlayers({
      q: q.trim() || undefined,
      role: role !== "all" ? role : undefined,
      overseas: overseas === "all" ? undefined : overseas === "true",
      sort_by: sortBy,
      min_matches: minMatches,
      page,
      page_size: 25,
    })
      .then((res) => {
        setItems(res.items);
        setTotal(res.total);
      })
      .finally(() => setLoading(false));
  }, [q, role, overseas, sortBy, minMatches, page]);

  const totalPages = Math.max(1, Math.ceil(total / 25));

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Player Intelligence Database</h1>
        <p className="text-sm text-[var(--text-muted)]">
          Fixed 35/25/20/10/10 T20 scoring with empirical Bayes shrinkage, proportional weight redistribution for uncapped players, and data confidence bands.
        </p>
      </div>

      {/* Filters */}
      <div className="card-surface p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <div className="relative lg:col-span-2">
          <Search className="h-4 w-4 absolute left-3 top-2.5 text-[var(--text-muted)]" />
          <input
            value={q}
            onChange={(e) => { setQ(e.target.value); setPage(1); }}
            placeholder="Search player name…"
            className="w-full pl-9 pr-3 py-2 rounded-lg text-sm bg-[var(--surface-muted)] border border-[var(--border)] focus:outline-none focus:border-emerald-500"
          />
        </div>
        <select value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }} className="px-3 py-2 rounded-lg text-sm bg-[var(--surface-muted)] border border-[var(--border)]">
          <option value="all">All Roles</option>
          <option value="Batter">Batter</option>
          <option value="Finisher">Finisher</option>
          <option value="Wicketkeeper-Batter">Wicketkeeper-Batter</option>
          <option value="All-Rounder">All-Rounder</option>
          <option value="Bowler">Bowler</option>
        </select>
        <select value={overseas} onChange={(e) => { setOverseas(e.target.value); setPage(1); }} className="px-3 py-2 rounded-lg text-sm bg-[var(--surface-muted)] border border-[var(--border)]">
          <option value="all">Indian & Overseas</option>
          <option value="false">Indian Only</option>
          <option value="true">Overseas Only</option>
        </select>
        <select value={sortBy} onChange={(e) => { setSortBy(e.target.value); setPage(1); }} className="px-3 py-2 rounded-lg text-sm bg-[var(--surface-muted)] border border-[var(--border)]">
          <option value="overall_rating">Sort: Overall Rating</option>
          <option value="batting_rating">Sort: Batting Rating</option>
          <option value="bowling_rating">Sort: Bowling Rating</option>
          <option value="recent_form_rating">Sort: Recent 12m Form</option>
          <option value="total_ipl_matches">Sort: IPL Matches</option>
          <option value="total_t20_matches">Sort: Total T20 Matches</option>
        </select>
      </div>

      <div className="flex items-center justify-between text-xs text-[var(--text-muted)] px-1">
        <span>Showing {items.length} of {total.toLocaleString()} players</span>
        <div className="flex items-center gap-2">
          <span>Min T20 matches:</span>
          {[0, 10, 15, 30, 60].map((m) => (
            <button
              key={m}
              onClick={() => { setMinMatches(m); setPage(1); }}
              className={`px-2 py-0.5 rounded border ${minMatches === m ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-500" : "border-[var(--border)]"}`}
            >
              {m}+
            </button>
          ))}
        </div>
      </div>

      {/* Table */}
      <div className="card-surface overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-[var(--text-muted)] border-b border-[var(--border)] bg-[var(--surface-muted)]/40">
                <th className="py-3 px-4 font-medium">Player</th>
                <th className="py-3 px-3 font-medium">Role</th>
                <th className="py-3 px-3 font-medium">Origin</th>
                <th className="py-3 px-3 text-right font-medium">T20 / IPL</th>
                <th className="py-3 px-3 text-right font-medium">Bat</th>
                <th className="py-3 px-3 text-right font-medium">Bowl</th>
                <th className="py-3 px-3 text-right font-medium">12m Form</th>
                <th className="py-3 px-3 text-right font-medium">Rating</th>
                <th className="py-3 px-4 text-right font-medium">Conf.</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {loading && (
                <tr><td colSpan={9} className="py-10 text-center text-xs text-[var(--text-muted)]">Loading player records…</td></tr>
              )}
              {!loading && items.map((p) => (
                <tr key={p.id} className="hover:bg-[var(--surface-muted)]/50 transition-colors">
                  <td className="py-3 px-4">
                    <Link href={`/players/${p.id}`} className="font-medium hover:text-emerald-500 transition-colors">
                      {p.official_name}
                    </Link>
                    {p.batting_band && <div className="text-[11px] text-[var(--text-muted)] capitalize">{p.batting_band.replace("_", " ")}</div>}
                  </td>
                  <td className="py-3 px-3">
                    <span className={`text-[11px] px-2 py-0.5 rounded-full border ${roleBadgeClass(p.primary_role)}`}>
                      {p.primary_role}
                    </span>
                  </td>
                  <td className="py-3 px-3 text-xs text-[var(--text-muted)]">
                    {p.is_overseas ? (p.nationality || "Overseas") : "India"}
                    {p.is_capped === false && <span className="ml-1.5 text-[10px] px-1 rounded bg-sky-500/15 text-sky-400">Uncapped</span>}
                  </td>
                  <td className="py-3 px-3 text-right tabular-nums text-xs text-[var(--text-muted)]">
                    {p.total_t20_matches} / {p.total_ipl_matches}
                  </td>
                  <td className="py-3 px-3 text-right tabular-nums text-xs">{fmtNum(p.batting_rating, 2)}</td>
                  <td className="py-3 px-3 text-right tabular-nums text-xs">{fmtNum(p.bowling_rating, 2)}</td>
                  <td className="py-3 px-3 text-right tabular-nums text-xs">{fmtNum(p.recent_form_rating, 2)}</td>
                  <td className={`py-3 px-3 text-right font-bold tabular-nums ${ratingColorClass(p.overall_rating)}`}>
                    {fmtNum(p.overall_rating, 2)}
                  </td>
                  <td className="py-3 px-4 text-right tabular-nums text-xs text-[var(--text-muted)]">
                    {(p.data_confidence * 100).toFixed(0)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="px-4 py-3 border-t border-[var(--border)] flex items-center justify-between text-xs">
          <span className="text-[var(--text-muted)]">Page {page} of {totalPages}</span>
          <div className="flex gap-2">
            <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="px-2.5 py-1 rounded border border-[var(--border)] disabled:opacity-40 inline-flex items-center gap-1">
              <ChevronLeft className="h-3.5 w-3.5" /> Prev
            </button>
            <button disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)} className="px-2.5 py-1 rounded border border-[var(--border)] disabled:opacity-40 inline-flex items-center gap-1">
              Next <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
