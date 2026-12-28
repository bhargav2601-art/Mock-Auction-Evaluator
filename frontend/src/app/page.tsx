"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ExternalLink,
  Link2,
  Loader2,
  Minus,
  Plus,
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
  data_confidence?: number;
  match_score: number;
}

interface VerifiedEntry {
  entry_id: string;
  raw_input: string;
  clean_input: string;
  batting_order: number | null;
  is_impact: boolean;
  impact_role: string | null;
  is_captain: boolean;
  is_wicketkeeper: boolean;
  resolution_status: "matched" | "auto_corrected" | "ambiguous" | "unrecognized" | "confirmed";
  confidence: number;
  reason: string | null;
  matched_player: Candidate | null;
  candidates: Candidate[];
}

interface VerifiedTeam {
  team_name: string;
  short_code: string;
  xi_count: number;
  overseas_xi_count: number;
  warnings: string[];
  players: VerifiedEntry[];
}

interface TeamDraft {
  team_name: string;
  players_text: string;
  impact_text: string;
}

const SAMPLE_DRAFT: TeamDraft[] = [
  {
    team_name: "Bhargav",
    players_text: `1. Abhishek Sharma
2. Finn Allen
3. Ishan Kishan (WK)
4. Devdutt Padikkal
5. Suryakumar Yadav (C)
6. Hardik Pandya
7. Axar Patel
8. Mitchell Starc
9. Jasprit Bumrah
10. Kuldeep Yadav
11. Arshdeep Singh`,
    impact_text: "Shivam Dube, Yuzvendra Chahal",
  },
  {
    team_name: "Chinmay",
    players_text: `1. Phil Salt (WK)
2. Virat Kohli (C)
3. Rajat Patidar
4. GLENN PHILIPS
5. Tilak Varma
6. Rinku Singh
7. Ravindra Jadeja
8. WASHIGTON
9. Trent Boult
10. SIRAJ
11. Varun Chakravarthy`,
    impact_text: "Sai Sudharsan",
  },
  {
    team_name: "Akash",
    players_text: `1. Rohit Sharma
2. Will Jacks
3. Naman Dhir
4. SHREYAS JYER (C)
5. Rishabh Pant (WK)
6. ROMARJO SHEPHERD
7. Rashid Khan
8. Pat Cummins
9. Bhuvneshwar Kumar
10. Ravi Bishnoi
11. Harshit Rana`,
    impact_text: "Shashank Singh",
  },
];

const PIPELINE_STAGES = [
  "Verifying player identities",
  "Collecting player statistics",
  "Analysing recent performances",
  "Evaluating batting and bowling",
  "Optimizing Playing XIs",
  "Calculating team scores",
  "Independently verifying results",
];

function makeEmptyTeams(n: number, existing: TeamDraft[] = []): TeamDraft[] {
  return Array.from({ length: n }, (_, i) => existing[i] || { team_name: `Team ${i + 1}`, players_text: "", impact_text: "" });
}

export default function SimpleAnalyserHomePage() {
  const router = useRouter();
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [teamCount, setTeamCount] = useState(3);
  const [drafts, setDrafts] = useState<TeamDraft[]>(() => makeEmptyTeams(3));
  const [verifiedTeams, setVerifiedTeams] = useState<VerifiedTeam[]>([]);
  const [crossDups, setCrossDups] = useState<Array<{ player_name: string; teams: string[] }>>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Per-entry edit/URL lookup state
  const [editing, setEditing] = useState<{ ti: number; eid: string } | null>(null);
  const [searchQ, setSearchQ] = useState("");
  const [searchHits, setSearchHits] = useState<PlayerSummary[]>([]);
  const [cbUrl, setCbUrl] = useState("");
  const [cbLoading, setCbLoading] = useState(false);
  const [cbNote, setCbNote] = useState<string | null>(null);
  const [evalMode, setEvalMode] = useState<"all_teams" | "strict_ipl">("all_teams");
  const [methodologyVersion, setMethodologyVersion] = useState<"IPL-SI-v2.0" | "IPL-SI-v1.0">("IPL-SI-v2.0");
  const [xiMode, setXiMode] = useState<"optimized" | "submitted">("optimized");

  // Real progress polling state
  const [jobState, setJobState] = useState<{ progress: number; message: string; summary: Record<string, number | string> } | null>(null);

  const changeCount = (next: number) => {
    const clamped = Math.max(2, Math.min(12, next));
    setTeamCount(clamped);
    setDrafts((prev) => makeEmptyTeams(clamped, prev));
  };

  const updateDraft = (idx: number, field: keyof TeamDraft, val: string) => {
    setDrafts((prev) => prev.map((d, i) => (i === idx ? { ...d, [field]: val } : d)));
  };

  const handleVerifyPlayers = async () => {
    setError(null);
    const nonEmpty = drafts.filter((d) => d.players_text.trim().length > 0);
    if (nonEmpty.length < 2) {
      setError("Please enter players for at least 2 teams to compare.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiFetch(
        "/api/simple/parse",
        {
          method: "POST",
          body: JSON.stringify({ teams: nonEmpty }),
        },
        45000
      );
      if (!res.ok) throw new Error((await res.json())?.detail || "Could not verify players");
      const data = await res.json();
      setVerifiedTeams(data.teams);
      setCrossDups(data.cross_team_duplicates || []);
      setStep(2);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed");
    } finally {
      setLoading(false);
    }
  };

  const confirmPlayer = (ti: number, eid: string, cand: Candidate) => {
    setVerifiedTeams((prev) =>
      prev.map((t, i) =>
        i !== ti
          ? t
          : {
              ...t,
              players: t.players.map((p) =>
                p.entry_id !== eid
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
    setEditing(null);
    setSearchQ("");
    setSearchHits([]);
    setCbUrl("");
    setCbNote(null);
  };

  const toggleFlag = (ti: number, eid: string, field: "is_captain" | "is_wicketkeeper") => {
    setVerifiedTeams((prev) =>
      prev.map((t, i) =>
        i !== ti
          ? t
          : {
              ...t,
              players: t.players.map((p) => {
                if (p.entry_id !== eid) return field === "is_captain" ? { ...p, is_captain: false } : p;
                return { ...p, [field]: !p[field] };
              }),
            }
      )
    );
  };

  const removeEntry = (ti: number, eid: string) => {
    setVerifiedTeams((prev) =>
      prev.map((t, i) => (i !== ti ? t : { ...t, players: t.players.filter((p) => p.entry_id !== eid) }))
    );
  };

  const runSearch = async (val: string) => {
    setSearchQ(val);
    if (!val.trim()) {
      setSearchHits([]);
      return;
    }
    const r = await api.autocompletePlayers(val.trim()).catch(() => ({ items: [] }));
    setSearchHits(r.items);
  };

  const lookupCricbuzz = async (ti: number, eid: string) => {
    if (!cbUrl.trim()) return;
    setCbLoading(true);
    setCbNote(null);
    setError(null);
    try {
      const res = await apiFetch(
        "/api/simple/cricbuzz-lookup",
        {
          method: "POST",
          body: JSON.stringify({ url: cbUrl.trim() }),
        },
        20000
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail || "Could not look up Cricbuzz profile URL");
      setCbNote(data.note);
      confirmPlayer(ti, eid, data.player);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cricbuzz URL lookup failed");
    } finally {
      setCbLoading(false);
    }
  };

  const handleAnalyse = async () => {
    setError(null);
    const unresolved = verifiedTeams.reduce((s, t) => s + t.players.filter((p) => !p.matched_player).length, 0);
    if (unresolved > 0) {
      setError(`Please confirm or remove the ${unresolved} unverified/ambiguous player(s) before running analysis.`);
      return;
    }
    setStep(3);
    setJobState({ progress: 4, message: "Verifying player identities…", summary: {} });
    try {
      const title = verifiedTeams.map((t) => t.team_name).slice(0, 4).join(" vs ") + (verifiedTeams.length > 4 ? ` +${verifiedTeams.length - 4}` : "");
      const start = await apiFetch(
        "/api/simple/analyse",
        {
          method: "POST",
          body: JSON.stringify({
            auction_name: title || "IPL Squad Comparison",
            iterations: 10000,
            evaluation_mode: evalMode,
            methodology_version: methodologyVersion,
            xi_mode: xiMode,
            teams: verifiedTeams.map((t) => ({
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
          }),
        },
        30000
      );
      if (!start.ok) throw new Error((await start.json())?.detail || "Failed to start analysis");
      const { job_id } = await start.json();

      const poll = async () => {
        try {
          const jr = await apiFetch(`/api/whatsapp/jobs/${job_id}`, undefined, 15000);
          if (!jr.ok) throw new Error(`Job status check returned HTTP ${jr.status}`);
          const jd = await jr.json();
          setJobState({ progress: jd.progress || 0, message: jd.message || "Analysing…", summary: jd.result_summary || {} });
          if (jd.status === "completed" && jd.result_summary?.snapshot_id) {
            router.push(`/results/${jd.result_summary.snapshot_id}`);
            return;
          }
          if (jd.status === "failed") {
            setError(jd.error || "Analysis failed");
            setStep(2);
            return;
          }
          setTimeout(poll, 450);
        } catch (pollErr) {
          setError(pollErr instanceof Error ? pollErr.message : "Lost connection while polling analysis progress.");
          setStep(2);
        }
      };
      setTimeout(poll, 300);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run analysis");
      setStep(2);
    }
  };

  const pendingCount = verifiedTeams.reduce((s, t) => s + t.players.filter((p) => !p.matched_player).length, 0);

  return (
    <div className="space-y-8">
      {/* Simple 4-Step Progress Indicator */}
      <div className="flex flex-col items-center text-center space-y-4">
        <div className="flex flex-wrap items-center justify-center gap-2 text-xs">
          {[
            { num: 1, label: "Enter Squads", active: step === 1 },
            { num: 2, label: "Verify Players", active: step === 2 },
            { num: 3, label: "Analyse", active: step === 3 },
            { num: 4, label: "View Results", active: false },
          ].map((s, i) => (
            <React.Fragment key={s.num}>
              <span
                className={`px-3 py-1 rounded-full font-medium border transition-colors ${
                  s.active
                    ? "bg-emerald-600 text-white border-emerald-500"
                    : "border-[var(--border)] text-[var(--text-muted)]"
                }`}
              >
                {s.num}. {s.label}
              </span>
              {i < 3 && <span className="text-[var(--text-muted)] opacity-50">→</span>}
            </React.Fragment>
          ))}
        </div>

        {step === 1 && (
          <div className="space-y-2 max-w-xl">
            <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">
              Which squad is actually strongest?
            </h1>
            <p className="text-sm sm:text-base text-[var(--text-muted)]">
              Enter your teams below. We automatically match players against <strong>19,000+ verified records</strong>, optimize legal Playing XIs, and rank every squad objectively.
            </p>
          </div>
        )}
      </div>

      {error && (
        <div className="p-3.5 rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-500 text-sm flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      {cbNote && (
        <div className="p-3.5 rounded-xl border border-sky-500/30 bg-sky-500/10 text-sky-400 text-xs">
          {cbNote}
        </div>
      )}

      {/* STEP 1: TEAM COUNT + CLEAN MULTILINE INPUTS */}
      {step === 1 && (
        <div className="space-y-6">
          <div className="card-surface p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <div className="text-sm font-semibold">How many teams do you want to analyse?</div>
              <div className="text-xs text-[var(--text-muted)]">Compare 2 to 12 squads side by side.</div>
            </div>
            <div className="flex items-center gap-3">
              <div className="inline-flex items-center rounded-xl border border-[var(--border)] bg-[var(--surface-muted)] p-1">
                <button
                  onClick={() => changeCount(teamCount - 1)}
                  disabled={teamCount <= 2}
                  aria-label="Decrease team count"
                  className="p-2 rounded-lg hover:bg-[var(--surface)] disabled:opacity-30"
                >
                  <Minus className="h-4 w-4" />
                </button>
                <span className="w-12 text-center text-lg font-bold tabular-nums">{teamCount}</span>
                <button
                  onClick={() => changeCount(teamCount + 1)}
                  disabled={teamCount >= 12}
                  aria-label="Increase team count"
                  className="p-2 rounded-lg hover:bg-[var(--surface)] disabled:opacity-30"
                >
                  <Plus className="h-4 w-4" />
                </button>
              </div>
              <button
                onClick={() => {
                  setTeamCount(3);
                  setDrafts(SAMPLE_DRAFT);
                }}
                className="px-3 py-2 rounded-lg border border-emerald-500/30 text-emerald-600 dark:text-emerald-400 text-xs font-medium hover:bg-emerald-500/10 whitespace-nowrap"
              >
                Load Example
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {drafts.map((d, idx) => (
              <div key={idx} className="card-surface p-5 space-y-4">
                <div>
                  <label className="block text-xs font-medium text-[var(--text-muted)] mb-1.5">
                    Team {idx + 1} name
                  </label>
                  <input
                    value={d.team_name}
                    onChange={(e) => updateDraft(idx, "team_name", e.target.value)}
                    placeholder={`e.g., Bhargav`}
                    className="w-full px-3.5 py-2.5 rounded-xl text-base font-semibold bg-[var(--surface-muted)] border border-[var(--border)] focus:outline-none focus:border-emerald-500"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-[var(--text-muted)] mb-1.5">
                    Players (numbered, comma-separated, or one per line)
                  </label>
                  <textarea
                    value={d.players_text}
                    onChange={(e) => updateDraft(idx, "players_text", e.target.value)}
                    rows={8}
                    placeholder={"1. Abhishek Sharma\n2. Finn Allen\n3. Ishan Kishan (WK)\n4. Devdutt Padikkal\n..."}
                    className="w-full p-3.5 rounded-xl text-sm leading-relaxed bg-[var(--surface-muted)] border border-[var(--border)] focus:outline-none focus:border-emerald-500"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-[var(--text-muted)] mb-1.5">
                    Impact Player(s) <span className="opacity-70">(optional)</span>
                  </label>
                  <input
                    value={d.impact_text}
                    onChange={(e) => updateDraft(idx, "impact_text", e.target.value)}
                    placeholder="e.g., Shivam Dube, Yuzvendra Chahal"
                    className="w-full px-3.5 py-2 rounded-xl text-sm bg-[var(--surface-muted)] border border-[var(--border)] focus:outline-none focus:border-emerald-500"
                  />
                </div>
              </div>
            ))}
          </div>

          <div className="flex flex-col sm:flex-row items-center justify-between gap-3 pt-2">
            <p className="text-xs text-[var(--text-muted)]">
              No need to enter nationality, role, bowling style, or stats — retrieved automatically. Optional tags: <code>(C)</code>, <code>(WK)</code>.
            </p>
            <button
              onClick={handleVerifyPlayers}
              disabled={loading}
              className="w-full sm:w-auto px-7 py-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-semibold inline-flex items-center justify-center gap-2 shadow-sm disabled:opacity-50"
            >
              {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowRight className="h-4 w-4" />}
              {loading ? "Matching Players…" : "Verify Players"}
            </button>
          </div>
        </div>
      )}

      {/* STEP 2: VERIFY PLAYERS + UNMATCHED CRICBUZZ RESOLUTION */}
      {step === 2 && (
        <div className="space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 className="text-2xl font-bold tracking-tight">Verify Players</h2>
              <p className="text-sm text-[var(--text-muted)]">
                {pendingCount > 0
                  ? `Confirm ${pendingCount} ambiguous or unmatched player(s) below before running analysis.`
                  : "Every player is verified! Click Analyse All Teams to compute rankings."}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={methodologyVersion}
                onChange={(e) => setMethodologyVersion(e.target.value as "IPL-SI-v2.0" | "IPL-SI-v1.0")}
                aria-label="Scoring methodology"
                className="px-3 py-2 rounded-xl border border-[var(--border)] bg-[var(--surface)] text-xs font-medium"
              >
                <option value="IPL-SI-v2.0">Engine V2 (20-ov plan + matchups)</option>
                <option value="IPL-SI-v1.0">Engine V1 (Original rubric)</option>
              </select>
              <select
                value={xiMode}
                onChange={(e) => setXiMode(e.target.value as "optimized" | "submitted")}
                aria-label="Playing XI mode"
                className="px-3 py-2 rounded-xl border border-[var(--border)] bg-[var(--surface)] text-xs font-medium"
              >
                <option value="optimized">Optimized Best XI</option>
                <option value="submitted">Exact Submitted XI</option>
              </select>
              <select
                value={evalMode}
                onChange={(e) => setEvalMode(e.target.value as "all_teams" | "strict_ipl")}
                aria-label="Evaluation mode"
                className="px-3 py-2 rounded-xl border border-[var(--border)] bg-[var(--surface)] text-xs font-medium"
              >
                <option value="all_teams">All-Team Mode (Default)</option>
                <option value="strict_ipl">Strict IPL Rules Only</option>
              </select>
              <button
                onClick={() => setStep(1)}
                className="px-3.5 py-2 rounded-xl border border-[var(--border)] text-xs font-medium hover:bg-[var(--surface-muted)]"
              >
                ← Back
              </button>
              <button
                onClick={handleAnalyse}
                className="px-6 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-semibold inline-flex items-center gap-2 shadow-sm"
              >
                <Sparkles className="h-4 w-4" />
                Analyse All Teams
              </button>
            </div>
          </div>

          {crossDups.length > 0 && (
            <div className="p-3.5 rounded-xl border border-amber-500/35 bg-amber-500/8 text-xs text-amber-500">
              <strong>Same player in multiple teams:</strong>{" "}
              {crossDups.map((d) => `${d.player_name} (${d.teams.join(", ")})`).join(" · ")}
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {verifiedTeams.map((t, ti) => (
              <div key={t.short_code} className="card-surface p-5 space-y-3">
                <div className="flex items-center justify-between border-b border-[var(--border)] pb-3">
                  <div>
                    <h3 className="font-bold text-lg">{t.team_name}</h3>
                    <div className="text-xs text-[var(--text-muted)]">
                      {t.players.filter((p) => !p.is_impact).length} starters ·{" "}
                      {t.players.filter((p) => p.is_impact).length} impact ·{" "}
                      {t.players.filter((p) => !p.is_impact && p.matched_player?.is_overseas).length}/4 OS
                    </div>
                  </div>
                </div>

                <div className="space-y-2">
                  {t.players.map((p) => {
                    const unresolved = !p.matched_player;
                    const noStats = p.matched_player && p.matched_player.overall_rating === null;
                    const isOpen = editing?.ti === ti && editing?.eid === p.entry_id;
                    const cbSearchUrl = `https://www.cricbuzz.com/search?q=${encodeURIComponent(p.clean_input)}`;
                    const espnSearchUrl = `https://www.espncricinfo.com/search?q=${encodeURIComponent(p.clean_input)}`;

                    return (
                      <div
                        key={p.entry_id}
                        className={`p-3 rounded-xl border text-xs space-y-2 ${
                          unresolved
                            ? "border-amber-500/45 bg-amber-500/8"
                            : noStats
                            ? "border-sky-500/30 bg-sky-500/5"
                            : "border-[var(--border)] bg-[var(--surface-muted)]/30"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="font-semibold text-sm flex flex-wrap items-center gap-1.5">
                              <span className="text-[11px] text-[var(--text-muted)] tabular-nums w-6">
                                {p.is_impact ? "IMP" : `${p.batting_order}.`}
                              </span>
                              <span>{p.matched_player ? p.matched_player.official_name : p.raw_input}</span>
                              {p.matched_player?.is_overseas && (
                                <span className="text-[9px] px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-400 font-bold">OS</span>
                              )}
                              {p.matched_player && (
                                <span className={`text-[10px] px-1.5 py-0.5 rounded-full border ${roleBadgeClass(p.matched_player.primary_role)}`}>
                                  {p.matched_player.primary_role}
                                </span>
                              )}
                              {p.resolution_status === "auto_corrected" && (
                                <span className="text-[10px] text-sky-400">from &ldquo;{p.clean_input}&rdquo;</span>
                              )}
                            </div>
                            {p.matched_player && (
                              <div className="text-[11px] text-[var(--text-muted)] pl-7 mt-0.5">
                                {p.matched_player.nationality || "Nationality N/A"} · {p.matched_player.total_t20_matches} T20s ·{" "}
                                {noStats ? (
                                  <span className="text-sky-400">Insufficient T20 stats (confidence 0%)</span>
                                ) : (
                                  <span className="text-emerald-500 font-semibold">Rating {fmtNum(p.matched_player.overall_rating, 2)}/10</span>
                                )}
                              </div>
                            )}
                            {unresolved && (
                              <div className="text-[11px] text-amber-500 pl-7 mt-0.5">
                                {p.reason || "Player not matched yet — choose a suggestion, search, or paste a Cricbuzz profile URL."}
                              </div>
                            )}
                          </div>

                          <div className="flex items-center gap-1 shrink-0">
                            <button
                              onClick={() => toggleFlag(ti, p.entry_id, "is_captain")}
                              className={`px-1.5 py-0.5 rounded text-[10px] font-bold border ${
                                p.is_captain ? "bg-amber-400 text-slate-950 border-amber-400" : "border-[var(--border)] text-[var(--text-muted)]"
                              }`}
                            >
                              C
                            </button>
                            <button
                              onClick={() => toggleFlag(ti, p.entry_id, "is_wicketkeeper")}
                              className={`px-1.5 py-0.5 rounded text-[10px] font-bold border ${
                                p.is_wicketkeeper ? "bg-sky-400 text-slate-950 border-sky-400" : "border-[var(--border)] text-[var(--text-muted)]"
                              }`}
                            >
                              WK
                            </button>
                            <button
                              onClick={() => {
                                setEditing(isOpen ? null : { ti, eid: p.entry_id });
                                setSearchQ("");
                                setSearchHits([]);
                                setCbUrl("");
                              }}
                              className="px-2 py-0.5 rounded text-[10px] border border-[var(--border)] hover:bg-[var(--surface)]"
                            >
                              {isOpen ? "Close" : "Resolve"}
                            </button>
                            <button onClick={() => removeEntry(ti, p.entry_id)} className="p-1 rounded hover:bg-rose-500/15 text-rose-500">
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>

                        {/* One-click suggested matches for ambiguous players */}
                        {unresolved && p.candidates.length > 0 && !isOpen && (
                          <div className="flex flex-wrap gap-1.5 pl-7">
                            {p.candidates.slice(0, 4).map((c) => (
                              <button
                                key={c.id}
                                onClick={() => confirmPlayer(ti, p.entry_id, c)}
                                className="px-2.5 py-1 rounded-lg bg-[var(--surface)] border border-emerald-500/40 hover:bg-emerald-500/15 text-[11px] font-medium inline-flex items-center gap-1"
                              >
                                <CheckCircle2 className="h-3 w-3 text-emerald-500" />
                                {c.official_name} ({c.total_t20_matches}m{c.overall_rating !== null ? ` · ${fmtNum(c.overall_rating, 1)}` : ""})
                              </button>
                            ))}
                          </div>
                        )}

                        {/* Full 5-option unmatched resolution drawer */}
                        {(isOpen || (unresolved && p.candidates.length === 0)) && (
                          <div className="pl-7 pt-2 border-t border-[var(--border)] space-y-2.5">
                            {/* Manual search / correction */}
                            <div className="relative">
                              <Search className="h-3.5 w-3.5 absolute left-2.5 top-2.5 text-[var(--text-muted)]" />
                              <input
                                value={searchQ}
                                onChange={(e) => runSearch(e.target.value)}
                                placeholder="Search 19,000+ verified players…"
                                className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-[var(--surface)] border border-[var(--border)] text-xs"
                              />
                            </div>
                            {searchHits.length > 0 && (
                              <div className="max-h-36 overflow-y-auto rounded-lg border border-[var(--border)] bg-[var(--surface)] divide-y divide-[var(--border)]">
                                {searchHits.map((sh) => (
                                  <button
                                    key={sh.id}
                                    onClick={() =>
                                      confirmPlayer(ti, p.entry_id, {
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
                                    className="w-full px-2.5 py-1.5 text-left hover:bg-[var(--surface-muted)] flex justify-between"
                                  >
                                    <span>{sh.official_name} · {sh.primary_role} ({sh.total_t20_matches}m)</span>
                                    <span className="font-semibold text-emerald-500">{sh.overall_rating !== null ? fmtNum(sh.overall_rating, 1) : "N/A"}</span>
                                  </button>
                                ))}
                              </div>
                            )}

                            {/* Cricbuzz Profile URL Lookup */}
                            <div className="flex gap-1.5">
                              <div className="relative flex-1">
                                <Link2 className="h-3.5 w-3.5 absolute left-2.5 top-2 text-[var(--text-muted)]" />
                                <input
                                  value={cbUrl}
                                  onChange={(e) => setCbUrl(e.target.value)}
                                  placeholder="Paste Cricbuzz profile URL (cricbuzz.com/profiles/…)"
                                  className="w-full pl-8 pr-2 py-1.5 rounded-lg bg-[var(--surface)] border border-[var(--border)] text-[11px]"
                                />
                              </div>
                              <button
                                onClick={() => lookupCricbuzz(ti, p.entry_id)}
                                disabled={cbLoading || !cbUrl.trim()}
                                className="px-2.5 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-[11px] font-medium disabled:opacity-40"
                              >
                                {cbLoading ? "…" : "Add URL"}
                              </button>
                            </div>

                            {/* External verified source search links */}
                            <div className="flex flex-wrap gap-3 text-[11px]">
                              <a href={cbSearchUrl} target="_blank" rel="noreferrer" className="text-emerald-500 hover:underline inline-flex items-center gap-1">
                                Search Cricbuzz <ExternalLink className="h-3 w-3" />
                              </a>
                              <a href={espnSearchUrl} target="_blank" rel="noreferrer" className="text-sky-400 hover:underline inline-flex items-center gap-1">
                                Search ESPNcricinfo <ExternalLink className="h-3 w-3" />
                              </a>
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* STEP 3: REAL 7-STAGE PROGRESS */}
      {step === 3 && jobState && (
        <div className="card-surface p-8 max-w-lg mx-auto space-y-6">
          <div className="text-center space-y-1.5">
            <Loader2 className="h-9 w-9 text-emerald-500 animate-spin mx-auto" />
            <h2 className="text-xl font-bold">Analysing All Teams</h2>
            <p className="text-xs text-[var(--text-muted)]">{jobState.message}</p>
          </div>
          <div className="w-full h-2.5 rounded-full bg-[var(--surface-muted)] overflow-hidden">
            <div className="h-full bg-emerald-500 transition-all duration-300" style={{ width: `${Math.min(100, Math.max(4, jobState.progress))}%` }} />
          </div>
          <div className="space-y-2 text-xs">
            {PIPELINE_STAGES.map((lbl, i) => {
              const threshold = ((i + 1) / PIPELINE_STAGES.length) * 100;
              const done = jobState.progress >= threshold - 5;
              return (
                <div key={lbl} className="flex items-center gap-2.5">
                  <CheckCircle2 className={`h-4 w-4 shrink-0 ${done ? "text-emerald-500" : "text-[var(--border)]"}`} />
                  <span className={done ? "text-[var(--text)] font-medium" : "text-[var(--text-muted)]"}>{lbl}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
