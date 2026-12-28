"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Upload,
  UserPlus,
} from "lucide-react";
import { api } from "@/lib/api";
import type { AuctionSession, PlayerSummary } from "@/lib/types";
import { fmtNum, roleBadgeClass } from "@/lib/utils";

export default function AuctionPage() {
  const router = useRouter();
  const [sessions, setSessions] = useState<Array<{ id: number; name: string; status: string; is_sample_demo: boolean; team_count: number }>>([]);
  const [session, setSession] = useState<AuctionSession | null>(null);
  const [activeTeamId, setActiveTeamId] = useState<number | null>(null);
  const [statusMsg, setStatusMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  // Create session/team forms
  const [newSessName, setNewSessName] = useState("");
  const [newTeamName, setNewTeamName] = useState("");
  const [newTeamCode, setNewTeamCode] = useState("");
  const [newTeamColor, setNewTeamColor] = useState("#059669");

  // Player search & import
  const [searchQ, setSearchQ] = useState("");
  const [suggestions, setSuggestions] = useState<PlayerSummary[]>([]);
  const [priceInput, setPriceInput] = useState("");
  const [pasteText, setPasteText] = useState("");
  const [importRes, setImportRes] = useState<Awaited<ReturnType<typeof api.importSquad>> | null>(null);
  const [finalizing, setFinalizing] = useState(false);

  const loadSessions = async (selectId?: number) => {
    const res = await api.listSessions();
    setSessions(res.items);
    const idToLoad = selectId ?? res.items[0]?.id;
    if (idToLoad) {
      const s = await api.getSession(idToLoad);
      setSession(s);
      setActiveTeamId((prev) => (prev && s.teams.some((t) => t.id === prev) ? prev : s.teams[0]?.id ?? null));
    }
  };

  useEffect(() => {
    loadSessions().catch((e) => setStatusMsg({ type: "err", text: e.message }));
  }, []);

  useEffect(() => {
    if (!searchQ.trim()) {
      setSuggestions([]);
      return;
    }
    const timer = setTimeout(() => {
      api.autocompletePlayers(searchQ.trim()).then((r) => setSuggestions(r.items)).catch(() => {});
    }, 180);
    return () => clearTimeout(timer);
  }, [searchQ]);

  const activeTeam = session?.teams.find((t) => t.id === activeTeamId) || null;

  const handleCreateSession = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSessName.trim()) return;
    try {
      const created = await api.createSession({ name: newSessName.trim() });
      setNewSessName("");
      setStatusMsg({ type: "ok", text: `Created auction session "${created.name}"` });
      await loadSessions(created.id);
    } catch (err) {
      setStatusMsg({ type: "err", text: err instanceof Error ? err.message : "Failed" });
    }
  };

  const handleAddTeam = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session || !newTeamName.trim() || !newTeamCode.trim()) return;
    try {
      const updated = await api.addTeam(session.id, {
        name: newTeamName.trim(),
        short_code: newTeamCode.trim().toUpperCase(),
        primary_color: newTeamColor,
        secondary_color: "#f59e0b",
        purse_crore: 120,
      });
      setSession(updated);
      setActiveTeamId(updated.teams[updated.teams.length - 1]?.id || null);
      setNewTeamName("");
      setNewTeamCode("");
      setStatusMsg({ type: "ok", text: "Team added to auction workspace." });
    } catch (err) {
      setStatusMsg({ type: "err", text: err instanceof Error ? err.message : "Failed" });
    }
  };

  const handleAddPlayer = async (p: PlayerSummary) => {
    if (!session || !activeTeam) return;
    try {
      const price = priceInput.trim() ? Number(priceInput) : null;
      const updated = await api.addPlayer(session.id, activeTeam.id, { player_id: p.id, price_crore: price });
      setSession(updated);
      setSearchQ("");
      setSuggestions([]);
      setPriceInput("");
      setStatusMsg({ type: "ok", text: `Added ${p.official_name} to ${activeTeam.name}.` });
    } catch (err) {
      setStatusMsg({ type: "err", text: err instanceof Error ? err.message : "Could not add player" });
    }
  };

  const handleImport = async (file?: File) => {
    if (!session || !activeTeam) return;
    const fd = new FormData();
    if (file) fd.append("file", file);
    if (pasteText.trim() && !file) fd.append("raw_text", pasteText.trim());
    fd.append("commit_matches", "true");
    try {
      const res = await api.importSquad(session.id, activeTeam.id, fd);
      setImportRes(res);
      const updated = await api.getSession(session.id);
      setSession(updated);
      setPasteText("");
      setStatusMsg({ type: "ok", text: `Imported ${res.added_count} verified player(s).` });
    } catch (err) {
      setStatusMsg({ type: "err", text: err instanceof Error ? err.message : "Import failed" });
    }
  };

  const handleFinalize = async () => {
    if (!session) return;
    setFinalizing(true);
    setStatusMsg(null);
    try {
      await api.finalizeSession(session.id, 5000);
      router.push("/leaderboard");
    } catch (err) {
      setStatusMsg({ type: "err", text: err instanceof Error ? err.message : "Evaluation failed" });
      setFinalizing(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Mock Auction Workspace</h1>
          <p className="text-sm text-[var(--text-muted)]">
            Build or import squads, enforce overseas & role limits, and freeze a reproducible evaluation snapshot.
          </p>
        </div>
        {session && (
          <button
            onClick={handleFinalize}
            disabled={finalizing || session.teams.length === 0}
            className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-semibold shadow-sm disabled:opacity-50 transition-colors"
          >
            <Sparkles className="h-4 w-4" />
            {finalizing ? "Optimizing XIs & Simulating 5,000 Seasons…" : "Finalize All Squads & Analyse"}
          </button>
        )}
      </div>

      {statusMsg && (
        <div
          className={`px-4 py-3 rounded-xl text-sm flex items-center gap-2 border ${
            statusMsg.type === "ok"
              ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/25"
              : "bg-rose-500/10 text-rose-500 border-rose-500/25"
          }`}
        >
          {statusMsg.type === "ok" ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <AlertTriangle className="h-4 w-4 shrink-0" />}
          {statusMsg.text}
        </div>
      )}

      {/* Session Selector + Create */}
      <div className="card-surface p-4 flex flex-col lg:flex-row lg:items-center gap-3 justify-between">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-[var(--text-muted)] mr-1">Auction Session:</span>
          {sessions.map((s) => (
            <button
              key={s.id}
              onClick={() => loadSessions(s.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                session?.id === s.id
                  ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30"
                  : "border-[var(--border)] hover:bg-[var(--surface-muted)]"
              }`}
            >
              {s.name} ({s.team_count})
            </button>
          ))}
        </div>
        <form onSubmit={handleCreateSession} className="flex gap-2">
          <input
            value={newSessName}
            onChange={(e) => setNewSessName(e.target.value)}
            placeholder="New mock auction name…"
            className="px-3 py-1.5 rounded-lg text-xs bg-[var(--surface-muted)] border border-[var(--border)] focus:outline-none focus:border-emerald-500 w-52"
          />
          <button type="submit" className="px-3 py-1.5 rounded-lg bg-[var(--text)] text-[var(--bg)] text-xs font-medium inline-flex items-center gap-1">
            <Plus className="h-3.5 w-3.5" /> Create
          </button>
        </form>
      </div>

      {session && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
          {/* Team List */}
          <div className="xl:col-span-4 space-y-4">
            <div className="card-surface p-4 space-y-3">
              <h2 className="text-sm font-semibold">Teams ({session.teams.length})</h2>
              <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
                {session.teams.map((t) => (
                  <div
                    key={t.id}
                    onClick={() => setActiveTeamId(t.id)}
                    className={`p-3 rounded-xl border cursor-pointer transition-colors ${
                      activeTeamId === t.id
                        ? "border-emerald-500/50 bg-emerald-500/8"
                        : "border-[var(--border)] hover:bg-[var(--surface-muted)]"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2.5 min-w-0">
                        <span className="h-3 w-3 rounded-full shrink-0" style={{ backgroundColor: t.primary_color }} />
                        <span className="font-semibold text-sm truncate">{t.name}</span>
                        <span className="text-[11px] text-[var(--text-muted)]">{t.short_code}</span>
                      </div>
                      <span className="text-xs font-medium tabular-nums">{t.squad_count} players</span>
                    </div>
                    <div className="flex items-center gap-3 text-[11px] text-[var(--text-muted)] mt-1.5">
                      <span>OS: {t.overseas_count}/{String(session.rules.overseas_squad_limit || 8)}</span>
                      <span>WK: {t.wicketkeeper_count}</span>
                      <span>Spent: ₹{t.spent_crore.toFixed(1)} Cr</span>
                    </div>
                    {t.warnings.length > 0 && (
                      <div className="mt-1.5 text-[10px] text-amber-500 flex items-start gap-1">
                        <AlertTriangle className="h-3 w-3 shrink-0 mt-0.5" />
                        <span>{t.warnings[0]}</span>
                      </div>
                    )}
                  </div>
                ))}
              </div>

              <form onSubmit={handleAddTeam} className="pt-3 border-t border-[var(--border)] space-y-2">
                <div className="text-xs font-medium text-[var(--text-muted)]">Add Team</div>
                <div className="flex gap-2">
                  <input
                    value={newTeamName}
                    onChange={(e) => setNewTeamName(e.target.value)}
                    placeholder="Team name"
                    className="flex-1 px-2.5 py-1.5 rounded-lg text-xs bg-[var(--surface-muted)] border border-[var(--border)]"
                  />
                  <input
                    value={newTeamCode}
                    onChange={(e) => setNewTeamCode(e.target.value)}
                    placeholder="CODE"
                    maxLength={6}
                    className="w-16 px-2 py-1.5 rounded-lg text-xs uppercase bg-[var(--surface-muted)] border border-[var(--border)]"
                  />
                  <input type="color" value={newTeamColor} onChange={(e) => setNewTeamColor(e.target.value)} className="w-8 h-8 rounded border border-[var(--border)] bg-transparent cursor-pointer" />
                </div>
                <button type="submit" className="w-full py-1.5 rounded-lg border border-[var(--border)] hover:bg-[var(--surface-muted)] text-xs font-medium">
                  + Add Franchise
                </button>
              </form>
            </div>
          </div>

          {/* Active Squad Editor */}
          <div className="xl:col-span-8 space-y-4">
            {activeTeam ? (
              <>
                <div className="card-surface p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h2 className="text-lg font-bold">{activeTeam.name} ({activeTeam.short_code})</h2>
                      <p className="text-xs text-[var(--text-muted)]">
                        Purse remaining: ₹{activeTeam.remaining_crore.toFixed(1)} Cr · Overseas: {activeTeam.overseas_count} · Wicketkeepers: {activeTeam.wicketkeeper_count}
                      </p>
                    </div>
                  </div>

                  {/* Autocomplete Player Search */}
                  <div className="relative">
                    <div className="flex gap-2">
                      <div className="relative flex-1">
                        <Search className="h-4 w-4 absolute left-3 top-2.5 text-[var(--text-muted)]" />
                        <input
                          value={searchQ}
                          onChange={(e) => setSearchQ(e.target.value)}
                          placeholder="Search 4,100+ verified players to add (e.g., Bumrah, Rashid, Yashasvi)…"
                          className="w-full pl-9 pr-3 py-2 rounded-lg text-sm bg-[var(--surface-muted)] border border-[var(--border)] focus:outline-none focus:border-emerald-500"
                        />
                      </div>
                      <input
                        value={priceInput}
                        onChange={(e) => setPriceInput(e.target.value)}
                        placeholder="Price (Cr)"
                        type="number"
                        step="0.25"
                        className="w-24 px-2.5 py-2 rounded-lg text-sm bg-[var(--surface-muted)] border border-[var(--border)]"
                      />
                    </div>
                    {suggestions.length > 0 && (
                      <div className="absolute z-20 left-0 right-0 mt-1 card-surface shadow-xl max-h-64 overflow-y-auto divide-y divide-[var(--border)]">
                        {suggestions.map((p) => (
                          <button
                            key={p.id}
                            onClick={() => handleAddPlayer(p)}
                            className="w-full px-3 py-2.5 flex items-center justify-between text-left hover:bg-[var(--surface-muted)] transition-colors"
                          >
                            <div>
                              <div className="text-sm font-medium flex items-center gap-2">
                                {p.official_name}
                                {p.is_ambiguous_name && (
                                  <span className="text-[10px] px-1.5 rounded bg-amber-500/20 text-amber-500">
                                    Verify ID: {p.unique_name}
                                  </span>
                                )}
                                {p.is_overseas && <span className="text-[10px] px-1.5 rounded bg-rose-500/15 text-rose-500">OS</span>}
                              </div>
                              <div className="text-[11px] text-[var(--text-muted)]">
                                {p.primary_role} · {p.nationality || "Nationality NULL"} · {p.total_t20_matches} T20s · {p.total_ipl_matches} IPL
                              </div>
                            </div>
                            <div className="flex items-center gap-2">
                              <span className="text-sm font-bold tabular-nums text-emerald-500">{fmtNum(p.overall_rating, 2)}</span>
                              <UserPlus className="h-4 w-4 text-[var(--text-muted)]" />
                            </div>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Squad Roster Table */}
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border)]">
                          <th className="py-2 pr-2 font-medium">Player</th>
                          <th className="py-2 px-2 font-medium">Role</th>
                          <th className="py-2 px-2 font-medium">Status</th>
                          <th className="py-2 px-2 text-right font-medium">Rating</th>
                          <th className="py-2 px-2 text-right font-medium">Price (Cr)</th>
                          <th className="py-2 pl-2 text-right font-medium">Actions</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border)]">
                        {activeTeam.members.map((m) => (
                          <tr key={m.squad_member_id}>
                            <td className="py-2 pr-2 font-medium">
                              {m.official_name}
                              {m.is_captain && <span className="ml-1.5 text-[9px] px-1 rounded bg-amber-400 text-slate-950 font-bold">C</span>}
                              {m.is_wicketkeeper && <span className="ml-1 text-[9px] px-1 rounded bg-sky-500/20 text-sky-400 font-bold">WK</span>}
                              {m.is_cross_team_duplicate && (
                                <span className="ml-1 text-[9px] px-1 rounded bg-rose-500/20 text-rose-400">DUP</span>
                              )}
                            </td>
                            <td className="py-2 px-2">
                              <span className={`text-[10px] px-1.5 py-0.5 rounded-full border ${roleBadgeClass(m.primary_role)}`}>{m.primary_role}</span>
                            </td>
                            <td className="py-2 px-2 text-[var(--text-muted)]">{m.is_overseas ? "Overseas" : "Indian"}</td>
                            <td className="py-2 px-2 text-right font-semibold tabular-nums">{fmtNum(m.overall_rating, 2)}</td>
                            <td className="py-2 px-2 text-right tabular-nums text-[var(--text-muted)]">
                              {m.price_crore !== null ? `₹${m.price_crore.toFixed(2)}` : "—"}
                            </td>
                            <td className="py-2 pl-2 text-right">
                              <button
                                onClick={async () => {
                                  const up = await api.updateMember(session.id, activeTeam.id, m.squad_member_id, { is_captain: true });
                                  setSession(up);
                                }}
                                title="Set Captain"
                                className="px-1.5 py-0.5 mr-1 rounded border border-[var(--border)] text-[10px] hover:bg-[var(--surface-muted)]"
                              >
                                C
                              </button>
                              <button
                                onClick={async () => {
                                  const up = await api.removeMember(session.id, activeTeam.id, m.squad_member_id);
                                  setSession(up);
                                }}
                                title="Remove player"
                                className="p-1 rounded hover:bg-rose-500/15 text-rose-500"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Bulk Import Card */}
                <div className="card-surface p-5 space-y-3">
                  <div className="flex items-center gap-2">
                    <Upload className="h-4 w-4 text-emerald-500" />
                    <h3 className="text-sm font-semibold">Bulk Import Squad (CSV, Excel, JSON, or Pasted Names)</h3>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <textarea
                      value={pasteText}
                      onChange={(e) => setPasteText(e.target.value)}
                      rows={3}
                      placeholder={"Paste one player per line (optional price):\nJasprit Bumrah, 18\nSuryakumar Yadav, 16.35"}
                      className="p-2.5 rounded-lg text-xs bg-[var(--surface-muted)] border border-[var(--border)] focus:outline-none focus:border-emerald-500"
                    />
                    <div className="flex flex-col justify-between gap-2">
                      <label className="flex-1 flex items-center justify-center rounded-lg border border-dashed border-[var(--border)] hover:border-emerald-500/50 cursor-pointer text-xs text-[var(--text-muted)] p-3 text-center">
                        <input
                          type="file"
                          accept=".csv,.xlsx,.xls,.json,.txt"
                          className="hidden"
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (f) handleImport(f);
                          }}
                        />
                        Click to upload CSV / Excel / JSON file
                      </label>
                      <button
                        onClick={() => handleImport()}
                        disabled={!pasteText.trim()}
                        className="py-2 rounded-lg bg-[var(--text)] text-[var(--bg)] text-xs font-medium disabled:opacity-40"
                      >
                        Parse & Import Pasted Text
                      </button>
                    </div>
                  </div>
                  {importRes && (
                    <div className="text-xs p-3 rounded-lg bg-[var(--surface-muted)] border border-[var(--border)] space-y-1">
                      <div>Added: <strong>{importRes.added_count}</strong> · Duplicates skipped: <strong>{importRes.duplicates.length}</strong> · Unmatched: <strong>{importRes.unmatched.length}</strong> · Ambiguous (need confirmation): <strong>{importRes.ambiguous.length}</strong></div>
                      {importRes.ambiguous.map((a, idx) => (
                        <div key={idx} className="text-amber-500">
                          Ambiguous &ldquo;{a.input_name}&rdquo;: choose exact ID in autocomplete above ({a.candidates.map((c) => `${c.unique_name} [${c.total_t20_matches}m]`).join(", ")}).
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </>
            ) : (
              <div className="card-surface p-8 text-center text-sm text-[var(--text-muted)]">Select or add a team to manage its squad.</div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
