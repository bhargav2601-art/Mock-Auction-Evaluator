"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardPaste,
  Loader2,
  MessageSquareText,
  Search,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api, apiFetch } from "@/lib/api";
import type { PlayerSummary } from "@/lib/types";
import { fmtNum, roleBadgeClass } from "@/lib/utils";

interface Candidate {
  id: number;
  official_name: string;
  unique_name: string;
  primary_role: string;
  nationality: string | null;
  is_overseas: boolean;
  is_wicketkeeper: boolean;
  total_t20_matches: number;
  total_ipl_matches: number;
  overall_rating: number | null;
  match_score: number;
}

interface ParsedEntry {
  entry_id: string;
  raw_input: string;
  clean_input: string;
  batting_order: number | null;
  is_impact: boolean;
  impact_role: string | null;
  is_captain: boolean;
  is_wicketkeeper: boolean;
  is_duplicate_in_team: boolean;
  resolution_status: "matched" | "auto_corrected" | "ambiguous" | "unrecognized" | "confirmed";
  confidence: number;
  corrected_from: string | null;
  reason: string | null;
  matched_player: Candidate | null;
  candidates: Candidate[];
}

interface ParsedTeam {
  owner_name: string;
  team_name: string;
  short_code: string;
  warnings: string[];
  players: ParsedEntry[];
}

const SAMPLE_FIVE_TEAM_CHAT = `[28/12/26, 10:01:12 AM] Darshan: Team Darshan
1. Rohit Sharma
2. Yashasvi Jaiswal
3. SHREYAS JYER (C)
4. Suryakumar Yadav
5. Rishabh Pant (WK)
6. Hardik Pandya
7. Axar Patel
8. Mitchell Starc
9. Jasprit Bumrah
10. Kuldeep Yadav
11. Arshdeep Singh
Impact Players:
Bat Impact: Shivam Dube
Bowl Impact: Yuzvendra Chahal

28/12/2026, 10:04 - Akash: *Akash XI*
1. Virat Kohli (C)
2. Phil Salt (WK)
3. Rajat Patidar
4. GLENN PHILIPS
5. Tilak Varma
6. Rinku Singh
7. Ravindra Jadeja
8. WASHIGTON
9. Trent Boult
10. SIRAJ
11. Varun Chakravarthy
Impact: Sai Sudharsan (Bat)

[28/12/26, 10:08:45 AM] Bhargav: Bhargav's Squad
1. Shubman Gill (C)
2. Travis Head
3. Abhishek Sharma
4. Heinrich Klaasen (WK)
5. Nitish Kumar Reddy
6. ROMARJO SHEPHERD
7. Andre Russell
8. Rashid Khan
9. Pat Cummins
10. Bhuvneshwar Kumar
11. Ravi Bishnoi
IMP (BAT): Shashank Singh
IMP (BOWL): Harshit Rana

10:12 am - Afnaan: Afnaan's Playing XI
1. Sanju Samson (C) (WK)
2. Jos Buttler
3. Sai Sudharsan
4. KL Rahul
5. Riyan Parag
6. Shimron Hetmyer
7. Sunil Narine
8. Kagiso Rabada
9. Josh Hazlewood
10. Mohammed Shami
11. Avesh Khan
Impact Sub: Dhruv Jurel

Chinmay's Team:
1. Ruturaj Gaikwad (C)
2. Prabhsimran Singh
3. Dewald Brevis
4. JITESH SHARAM (WK)
5. Nicholas Pooran
6. David Miller
7. Marcus Stoinis
8. Noor Ahmad
9. Matheesha Pathirana
10. Khaleel Ahmed
11. Tushar Deshpande
Impact (Bat): Ramandeep Singh`;

export default function WhatsAppImportPage() {
  const router = useRouter();
  const [step, setStep] = useState<"paste" | "review" | "analysing">("paste");
  const [rawChat, setRawChat] = useState("");
  const [auctionName, setAuctionName] = useState("WhatsApp Group Mock Auction");
  const [teams, setTeams] = useState<ParsedTeam[]>([]);
  const [crossDups, setCrossDups] = useState<Array<{ player_name: string; teams: string[] }>>([]);
  const [parseSummary, setParseSummary] = useState<Record<string, number> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [evalMode, setEvalMode] = useState<"all_teams" | "strict_ipl">("all_teams");

  // Manual search overlay for unrecognized/editing players
  const [editingEntry, setEditingEntry] = useState<{ teamIdx: number; entryId: string } | null>(null);
  const [searchQ, setSearchQ] = useState("");
  const [searchHits, setSearchHits] = useState<PlayerSummary[]>([]);

  // Real progress polling state
  const [jobProgress, setJobProgress] = useState<{
    progress: number;
    message: string;
    result_summary: Record<string, number>;
  } | null>(null);

  const handleParse = async () => {
    if (!rawChat.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch(
        "/api/whatsapp/parse",
        {
          method: "POST",
          body: JSON.stringify({ raw_chat: rawChat }),
        },
        45000
      );
      if (!res.ok) throw new Error((await res.json())?.detail || "Parsing failed");
      const data = await res.json();
      if (!data.teams || data.teams.length === 0) {
        throw new Error("Could not detect any teams or players. Paste messages containing player names.");
      }
      setTeams(data.teams);
      setCrossDups(data.cross_team_duplicates || []);
      setParseSummary(data.summary);
      setStep("review");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to parse chat");
    } finally {
      setLoading(false);
    }
  };

  const confirmCandidate = (teamIdx: number, entryId: string, cand: Candidate) => {
    setTeams((prev) =>
      prev.map((t, ti) =>
        ti !== teamIdx
          ? t
          : {
              ...t,
              players: t.players.map((p) =>
                p.entry_id !== entryId
                  ? p
                  : {
                      ...p,
                      matched_player: cand,
                      resolution_status: "confirmed",
                      confidence: 100,
                      is_wicketkeeper: p.is_wicketkeeper || cand.is_wicketkeeper,
                    }
              ),
            }
      )
    );
    setEditingEntry(null);
    setSearchQ("");
    setSearchHits([]);
  };

  const toggleFlag = (teamIdx: number, entryId: string, field: "is_captain" | "is_wicketkeeper" | "is_impact") => {
    setTeams((prev) =>
      prev.map((t, ti) =>
        ti !== teamIdx
          ? t
          : {
              ...t,
              players: t.players.map((p) => {
                if (p.entry_id !== entryId) return field === "is_captain" ? { ...p, is_captain: false } : p;
                return { ...p, [field]: !p[field] };
              }),
            }
      )
    );
  };

  const removeEntry = (teamIdx: number, entryId: string) => {
    setTeams((prev) =>
      prev.map((t, ti) => (ti !== teamIdx ? t : { ...t, players: t.players.filter((p) => p.entry_id !== entryId) }))
    );
  };

  const doSearch = async (val: string) => {
    setSearchQ(val);
    if (!val.trim()) {
      setSearchHits([]);
      return;
    }
    const r = await api.autocompletePlayers(val.trim()).catch(() => ({ items: [] }));
    setSearchHits(r.items);
  };

  const handleAnalyseAll = async () => {
    setError(null);
    const unresolved = teams.reduce(
      (acc, t) => acc + t.players.filter((p) => !p.matched_player).length,
      0
    );
    if (unresolved > 0) {
      setError(`Please confirm or remove the ${unresolved} unresolved/ambiguous player(s) highlighted in amber/red before analysing.`);
      return;
    }

    setStep("analysing");
    setJobProgress({ progress: 2, message: "Submitting verified squads to evaluation engine…", result_summary: {} });

    try {
      const payload = {
        auction_name: auctionName.trim() || "WhatsApp Mock Auction",
        iterations: 5000,
        evaluation_mode: evalMode,
        teams: teams.map((t) => ({
          owner_name: t.owner_name,
          team_name: t.team_name,
          short_code: t.short_code,
          players: t.players
            .filter((p) => p.matched_player)
            .map((p) => ({
              player_id: p.matched_player!.id,
              batting_order: p.batting_order,
              is_impact: p.is_impact,
              impact_role: p.impact_role,
              is_captain: p.is_captain,
              is_wicketkeeper: p.is_wicketkeeper,
            })),
        })),
      };

      const startRes = await apiFetch(
        "/api/whatsapp/analyse",
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
        30000
      );
      if (!startRes.ok) throw new Error((await startRes.json())?.detail || "Failed to start analysis");
      const { job_id } = await startRes.json();

      // Poll genuine backend progress until completed
      const poll = async () => {
        try {
          const jr = await apiFetch(`/api/whatsapp/jobs/${job_id}`, undefined, 15000);
          if (!jr.ok) throw new Error(`Job status check returned HTTP ${jr.status}`);
          const jd = await jr.json();
          setJobProgress({
            progress: jd.progress || 0,
            message: jd.message || "Working…",
            result_summary: jd.result_summary || {},
          });
          if (jd.status === "completed" && jd.result_summary?.snapshot_id) {
            router.push(`/whatsapp-import/results/${jd.result_summary.snapshot_id}`);
            return;
          }
          if (jd.status === "failed") {
            setError(jd.error || "Analysis failed");
            setStep("review");
            return;
          }
          setTimeout(poll, 450);
        } catch (pollErr) {
          setError(pollErr instanceof Error ? pollErr.message : "Lost connection while polling analysis progress.");
          setStep("review");
        }
      };
      setTimeout(poll, 350);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to launch analysis");
      setStep("review");
    }
  };

  const pendingConfirmCount = teams.reduce(
    (sum, t) => sum + t.players.filter((p) => !p.matched_player).length,
    0
  );

  return (
    <div className="space-y-6">
      {/* Header + Stepper */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <MessageSquareText className="h-6 w-6 text-emerald-500" />
            WhatsApp Squad Import & Evaluation
          </h1>
          <p className="text-sm text-[var(--text-muted)]">
            Paste any WhatsApp group chat → verify ambiguous names → analyse all teams with real verified stats → share winner card.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          {[
            { k: "paste", l: "1. Paste Chat" },
            { k: "review", l: "2. Verify Squads" },
            { k: "analysing", l: "3. Analyse & Winner" },
          ].map((s) => (
            <span
              key={s.k}
              className={`px-3 py-1 rounded-full border font-medium ${
                step === s.k
                  ? "bg-emerald-500/15 text-emerald-500 border-emerald-500/30"
                  : "border-[var(--border)] text-[var(--text-muted)]"
              }`}
            >
              {s.l}
            </span>
          ))}
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-500 text-xs flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      {/* STEP 1: PASTE */}
      {step === "paste" && (
        <div className="card-surface p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-sm font-semibold">Paste Raw WhatsApp Conversation</div>
            <button
              onClick={() => {
                setRawChat(SAMPLE_FIVE_TEAM_CHAT);
                setAuctionName("5-Team Sample Test Fixture (Darshan, Akash, Bhargav, Afnaan, Chinmay)");
              }}
              className="px-3 py-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 text-xs font-medium hover:bg-emerald-500/20 inline-flex items-center gap-1.5"
            >
              <ClipboardPaste className="h-3.5 w-3.5" />
              Load 5-Team Test Fixture (62 entries)
            </button>
          </div>
          <p className="text-xs text-[var(--text-muted)]">
            Supports timestamps, multiple teams in one message, numbered/unnumbered lists, typos (e.g. <code>SHREYAS JYER</code>, <code>ROMARJO SHEPHERD</code>, <code>GLENN PHILIPS</code>), abbreviations (<code>SIRAJ</code>, <code>WASHIGTON</code>), <code>(C)</code>, <code>(WK)</code>, and batting/bowling Impact Players.
          </p>
          <input
            value={auctionName}
            onChange={(e) => setAuctionName(e.target.value)}
            placeholder="Auction name (e.g., Friends IPL 2026 Mock Auction)"
            className="w-full px-3 py-2 rounded-lg text-sm bg-[var(--surface-muted)] border border-[var(--border)] focus:outline-none focus:border-emerald-500"
          />
          <textarea
            value={rawChat}
            onChange={(e) => setRawChat(e.target.value)}
            rows={14}
            placeholder={"Paste your entire WhatsApp chat here...\n\n[28/12/26, 10:01 AM] Darshan: Team Darshan\n1. Rohit Sharma\n2. Virat Kohli (C)\n..."}
            className="w-full p-4 rounded-xl text-xs font-mono bg-[var(--surface-muted)] border border-[var(--border)] focus:outline-none focus:border-emerald-500 leading-relaxed"
          />
          <div className="flex justify-end">
            <button
              onClick={handleParse}
              disabled={loading || !rawChat.trim()}
              className="px-6 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-semibold inline-flex items-center gap-2 disabled:opacity-50"
            >
              {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              {loading ? "Extracting Squads…" : "Extract & Normalize Squads"}
            </button>
          </div>
        </div>
      )}

      {/* STEP 2: REVIEW & VERIFY */}
      {step === "review" && (
        <div className="space-y-5">
          {/* Summary Bar + Prominent CTA */}
          <div className="card-surface p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <span className="font-semibold text-[var(--text)]">{parseSummary?.teams_count} Teams Extracted</span>
              <span className="text-[var(--text-muted)]">{parseSummary?.total_entries} Player Entries</span>
              <span className="text-emerald-500 font-medium">✓ {parseSummary?.matched_exact} exact</span>
              <span className="text-sky-400 font-medium">↻ {parseSummary?.auto_corrected} typo-fixed</span>
              {pendingConfirmCount > 0 ? (
                <span className="text-amber-500 font-semibold">⚠ {pendingConfirmCount} need confirmation</span>
              ) : (
                <span className="text-emerald-500 font-semibold">✓ All players verified!</span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={evalMode}
                onChange={(e) => setEvalMode(e.target.value as "all_teams" | "strict_ipl")}
                aria-label="Evaluation mode"
                className="px-3 py-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] text-xs font-medium"
              >
                <option value="all_teams">All-Team Mode (Default)</option>
                <option value="strict_ipl">Strict IPL Rules Only</option>
              </select>
              <button onClick={() => setStep("paste")} className="px-3 py-2 rounded-lg border border-[var(--border)] text-xs font-medium hover:bg-[var(--surface-muted)]">
                ← Edit Raw Chat
              </button>
              <button
                onClick={handleAnalyseAll}
                className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-semibold inline-flex items-center gap-2 shadow-sm"
              >
                <Sparkles className="h-4 w-4" />
                Analyse All Teams
              </button>
            </div>
          </div>

          {crossDups.length > 0 && (
            <div className="card-surface p-3.5 border-amber-500/30 bg-amber-500/5 text-xs text-amber-500">
              <strong>Cross-team duplicates detected:</strong>{" "}
              {crossDups.map((d) => `${d.player_name} (${d.teams.join(", ")})`).join(" · ")}
            </div>
          )}

          {/* Editable Team Cards */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
            {teams.map((t, ti) => {
              const osCount = t.players.filter((p) => !p.is_impact && p.matched_player?.is_overseas).length;
              const xiCount = t.players.filter((p) => !p.is_impact).length;
              const wkCount = t.players.filter((p) => p.is_wicketkeeper).length;
              const capCount = t.players.filter((p) => p.is_captain).length;
              const unres = t.players.filter((p) => !p.matched_player).length;
              return (
                <div key={t.short_code} className="card-surface p-4 space-y-3">
                  <div className="flex items-start justify-between gap-2 border-b border-[var(--border)] pb-3">
                    <div>
                      <input
                        value={t.team_name}
                        onChange={(e) =>
                          setTeams((prev) => prev.map((x, idx) => (idx === ti ? { ...x, team_name: e.target.value } : x)))
                        }
                        className="font-bold text-base bg-transparent focus:outline-none focus:underline"
                      />
                      <div className="text-[11px] text-[var(--text-muted)]">
                        Owner: <strong>{t.owner_name}</strong> · XI: {xiCount} · OS: {osCount}/4 · C: {capCount} · WK: {wkCount}
                        {unres > 0 && <span className="ml-2 text-amber-500 font-semibold">· {unres} confirm</span>}
                      </div>
                    </div>
                  </div>

                  <div className="space-y-1.5 max-h-[520px] overflow-y-auto pr-1">
                    {t.players.map((p) => {
                      const needsConfirm = !p.matched_player;
                      const isEditing = editingEntry?.teamIdx === ti && editingEntry?.entryId === p.entry_id;
                      return (
                        <div
                          key={p.entry_id}
                          className={`p-2 rounded-lg border text-xs ${
                            needsConfirm
                              ? "border-amber-500/45 bg-amber-500/8"
                              : p.resolution_status === "auto_corrected"
                              ? "border-sky-500/25 bg-sky-500/5"
                              : "border-[var(--border)] bg-[var(--surface-muted)]/35"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <div className="min-w-0 flex items-center gap-2">
                              <span className="w-6 text-center text-[10px] font-bold text-[var(--text-muted)] shrink-0 tabular-nums">
                                {p.is_impact ? "IMP" : p.batting_order}
                              </span>
                              <div className="min-w-0">
                                <div className="font-medium flex flex-wrap items-center gap-1.5">
                                  <span>{p.matched_player ? p.matched_player.official_name : p.raw_input}</span>
                                  {p.matched_player?.is_overseas && (
                                    <span className="text-[9px] px-1 rounded bg-rose-500/20 text-rose-400 font-bold">OS</span>
                                  )}
                                  {p.is_impact && (
                                    <span className="text-[9px] px-1 rounded bg-amber-500/20 text-amber-500 font-semibold uppercase">
                                      {p.impact_role || "sub"}
                                    </span>
                                  )}
                                  {p.resolution_status === "auto_corrected" && (
                                    <span className="text-[9px] px-1 rounded bg-sky-500/20 text-sky-400">
                                      fixed from &ldquo;{p.clean_input}&rdquo;
                                    </span>
                                  )}
                                  {p.matched_player && (
                                    <span className={`text-[9px] px-1.5 rounded-full border ${roleBadgeClass(p.matched_player.primary_role)}`}>
                                      {p.matched_player.primary_role}
                                    </span>
                                  )}
                                </div>
                                {needsConfirm && p.reason && (
                                  <div className="text-[10px] text-amber-500 mt-0.5">{p.reason}</div>
                                )}
                              </div>
                            </div>

                            <div className="flex items-center gap-1 shrink-0">
                              {p.matched_player && (
                                <span className="text-[11px] font-bold tabular-nums text-emerald-500 mr-1">
                                  {fmtNum(p.matched_player.overall_rating, 1)}
                                </span>
                              )}
                              <button
                                onClick={() => toggleFlag(ti, p.entry_id, "is_captain")}
                                className={`px-1.5 py-0.5 rounded text-[9px] font-bold border ${
                                  p.is_captain ? "bg-amber-400 text-slate-950 border-amber-400" : "border-[var(--border)] text-[var(--text-muted)]"
                                }`}
                                title="Toggle Captain"
                              >
                                C
                              </button>
                              <button
                                onClick={() => toggleFlag(ti, p.entry_id, "is_wicketkeeper")}
                                className={`px-1.5 py-0.5 rounded text-[9px] font-bold border ${
                                  p.is_wicketkeeper ? "bg-sky-400 text-slate-950 border-sky-400" : "border-[var(--border)] text-[var(--text-muted)]"
                                }`}
                                title="Toggle Wicketkeeper"
                              >
                                WK
                              </button>
                              <button
                                onClick={() => setEditingEntry(isEditing ? null : { teamIdx: ti, entryId: p.entry_id })}
                                className="px-1.5 py-0.5 rounded text-[9px] border border-[var(--border)] hover:bg-[var(--surface)]"
                                title="Change Player"
                              >
                                Edit
                              </button>
                              <button
                                onClick={() => removeEntry(ti, p.entry_id)}
                                className="p-0.5 rounded hover:bg-rose-500/15 text-rose-500"
                                title="Remove"
                              >
                                <Trash2 className="h-3 w-3" />
                              </button>
                            </div>
                          </div>

                          {/* One-click Candidate Confirmation for ambiguous names! */}
                          {needsConfirm && p.candidates.length > 0 && !isEditing && (
                            <div className="mt-2 flex flex-wrap gap-1.5 pl-8">
                              {p.candidates.slice(0, 4).map((c) => (
                                <button
                                  key={c.id}
                                  onClick={() => confirmCandidate(ti, p.entry_id, c)}
                                  className="px-2 py-1 rounded-md bg-[var(--surface)] border border-emerald-500/35 hover:bg-emerald-500/15 text-[10px] font-medium inline-flex items-center gap-1"
                                >
                                  <CheckCircle2 className="h-3 w-3 text-emerald-500" />
                                  {c.official_name} ({c.total_t20_matches}m · {fmtNum(c.overall_rating, 1)})
                                </button>
                              ))}
                            </div>
                          )}

                          {/* Manual Search Picker */}
                          {isEditing && (
                            <div className="mt-2 pl-8 space-y-1.5">
                              <div className="relative">
                                <Search className="h-3.5 w-3.5 absolute left-2.5 top-2 text-[var(--text-muted)]" />
                                <input
                                  autoFocus
                                  value={searchQ}
                                  onChange={(e) => doSearch(e.target.value)}
                                  placeholder="Search verified player database…"
                                  className="w-full pl-8 pr-2 py-1.5 rounded-md bg-[var(--surface)] border border-[var(--border)] text-xs"
                                />
                              </div>
                              {searchHits.length > 0 && (
                                <div className="max-h-36 overflow-y-auto rounded-md border border-[var(--border)] bg-[var(--surface)] divide-y divide-[var(--border)]">
                                  {searchHits.map((sh) => (
                                    <button
                                      key={sh.id}
                                      onClick={() =>
                                        confirmCandidate(ti, p.entry_id, {
                                          id: sh.id,
                                          official_name: sh.official_name,
                                          unique_name: sh.unique_name,
                                          primary_role: sh.primary_role,
                                          nationality: sh.nationality,
                                          is_overseas: sh.is_overseas,
                                          is_wicketkeeper: sh.is_wicketkeeper,
                                          total_t20_matches: sh.total_t20_matches,
                                          total_ipl_matches: sh.total_ipl_matches,
                                          overall_rating: sh.overall_rating,
                                          match_score: 100,
                                        })
                                      }
                                      className="w-full text-left px-2.5 py-1.5 hover:bg-[var(--surface-muted)] text-[11px] flex justify-between"
                                    >
                                      <span>{sh.official_name} · {sh.primary_role}</span>
                                      <span className="text-emerald-500 font-semibold">{fmtNum(sh.overall_rating, 1)}</span>
                                    </button>
                                  ))}
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* STEP 3: REAL LIVE RESEARCH PROGRESS */}
      {step === "analysing" && jobProgress && (
        <div className="card-surface p-8 max-w-xl mx-auto space-y-5 text-center">
          <Loader2 className="h-10 w-10 text-emerald-500 animate-spin mx-auto" />
          <div className="space-y-1">
            <h2 className="text-lg font-bold">Running Verified Squad Analysis</h2>
            <p className="text-xs text-[var(--text-muted)]">{jobProgress.message}</p>
          </div>
          <div className="w-full h-2.5 rounded-full bg-[var(--surface-muted)] overflow-hidden">
            <div
              className="h-full bg-emerald-500 transition-all duration-300"
              style={{ width: `${Math.min(100, Math.max(4, jobProgress.progress))}%` }}
            />
          </div>
          <div className="grid grid-cols-3 gap-3 text-xs pt-2">
            <div className="p-3 rounded-lg bg-[var(--surface-muted)]">
              <div className="font-bold text-base tabular-nums">
                {jobProgress.result_summary.processed_players ?? 0}/{jobProgress.result_summary.total_unique_players ?? "—"}
              </div>
              <div className="text-[10px] text-[var(--text-muted)]">Players Verified</div>
            </div>
            <div className="p-3 rounded-lg bg-[var(--surface-muted)]">
              <div className="font-bold text-base tabular-nums">
                {jobProgress.result_summary.completed_source_checks ?? 0}
              </div>
              <div className="text-[10px] text-[var(--text-muted)]">Sources Checked</div>
            </div>
            <div className="p-3 rounded-lg bg-[var(--surface-muted)]">
              <div className="font-bold text-base tabular-nums">
                {jobProgress.result_summary.stat_windows_verified ?? 0}
              </div>
              <div className="text-[10px] text-[var(--text-muted)]">Stat Windows</div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
