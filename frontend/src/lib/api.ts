import type { AuctionSession, EvaluationSnapshot, PlayerDetail, PlayerSummary, SimulationResults } from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let msg = `API error ${res.status}`;
    try {
      const data = await res.json();
      if (data?.detail) msg = String(data.detail);
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  overview: () => req<{
    stats: {
      players_total: number;
      players_rated: number;
      ipl_players: number;
      matches_ingested: number;
      venues_count: number;
      sources_count: number;
      statistical_cutoff_date: string | null;
    };
    recent_sessions: Array<{
      id: number;
      name: string;
      season_label: string;
      status: string;
      is_sample_demo: boolean;
      team_count: number;
      winner_name: string | null;
      winner_score: number | null;
      snapshot_id: number | null;
    }>;
    top_players: PlayerSummary[];
    sources_freshness: Array<{
      code: string;
      name: string;
      format_type: string;
      matches_ingested: number;
      cutoff_date: string | null;
      license: string;
      verification_status: string;
    }>;
  }>("/api/overview"),

  listPlayers: (params: Record<string, string | number | boolean | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== "all") sp.set(k, String(v));
    });
    return req<{ total: number; page: number; page_size: number; items: PlayerSummary[] }>(`/api/players?${sp.toString()}`);
  },
  autocompletePlayers: (q: string) => req<{ items: PlayerSummary[] }>(`/api/players/autocomplete?q=${encodeURIComponent(q)}&limit=12`),
  getPlayer: (id: number) => req<PlayerDetail>(`/api/players/${id}`),

  listSessions: () => req<{ items: Array<{ id: number; name: string; season_label: string; status: string; is_sample_demo: boolean; team_count: number; latest_snapshot_id: number | null }> }>("/api/auctions"),
  getSession: (id: number) => req<AuctionSession>(`/api/auctions/${id}`),
  createSession: (body: { name: string; description?: string; season_label?: string; rules?: Record<string, number | boolean> }) =>
    req<AuctionSession>("/api/auctions", { method: "POST", body: JSON.stringify(body) }),
  addTeam: (sessionId: number, body: { name: string; short_code: string; primary_color: string; secondary_color: string; purse_crore: number }) =>
    req<AuctionSession>(`/api/auctions/${sessionId}/teams`, { method: "POST", body: JSON.stringify(body) }),
  deleteTeam: (sessionId: number, teamId: number) =>
    req<{ deleted: boolean }>(`/api/auctions/${sessionId}/teams/${teamId}`, { method: "DELETE" }),
  addPlayer: (sessionId: number, teamId: number, body: { player_id: number; price_crore?: number | null; acquisition_type?: string }) =>
    req<AuctionSession>(`/api/auctions/${sessionId}/teams/${teamId}/players`, { method: "POST", body: JSON.stringify(body) }),
  updateMember: (sessionId: number, teamId: number, smId: number, body: Record<string, unknown>) =>
    req<AuctionSession>(`/api/auctions/${sessionId}/teams/${teamId}/players/${smId}`, { method: "PATCH", body: JSON.stringify(body) }),
  removeMember: (sessionId: number, teamId: number, smId: number) =>
    req<AuctionSession>(`/api/auctions/${sessionId}/teams/${teamId}/players/${smId}`, { method: "DELETE" }),
  importSquad: (sessionId: number, teamId: number, formData: FormData) =>
    req<{
      total_rows: number;
      added_count: number;
      matched: Array<{ input_name: string; player_id: number; official_name: string; confidence: number }>;
      ambiguous: Array<{ input_name: string; reason: string; candidates: Array<{ id: number; official_name: string; unique_name: string; total_t20_matches: number; overall_rating: number | null }> }>;
      unmatched: Array<{ input_name: string }>;
      duplicates: Array<{ input_name: string; official_name: string }>;
    }>(`/api/auctions/${sessionId}/teams/${teamId}/import`, { method: "POST", body: formData }),
  finalizeSession: (sessionId: number, iterations = 5000) =>
    req<{ snapshot_id: number; verification_status: string }>(`/api/auctions/${sessionId}/finalize`, {
      method: "POST",
      body: JSON.stringify({ iterations }),
    }),

  latestEvaluation: () => req<EvaluationSnapshot>("/api/evaluations/latest"),
  getEvaluation: (id: number) => req<EvaluationSnapshot>(`/api/evaluations/${id}`),
  resimulate: (snapshotId: number, body: { iterations: number; matches_per_pair: number; rating_spread: number; match_variance: number; toss_advantage: number; seed: number }) =>
    req<SimulationResults>(`/api/evaluations/${snapshotId}/simulate`, { method: "POST", body: JSON.stringify(body) }),

  sources: () => req<{
    sources: Array<{
      code: string; name: string; source_url: string; competition: string; season_range: string | null;
      format_type: string; statistical_cutoff_date: string | null; reliability_score: number;
      license: string; verification_status: string; matches_ingested: number; missing_data_notes: string | null; checksum_sha256: string | null;
    }>;
    competitions: Array<{ code: string; name: string; format_type: string; region: string; strength_multiplier: number; is_non_standard_format: boolean }>;
  }>("/api/research/sources"),
  coverage: () => req<Record<string, number>>("/api/research/coverage"),
  conflicts: () => req<{ items: Array<{ id: number; entity_type: string; entity_ref: string; conflict_type: string; description: string; status: string }> }>("/api/research/conflicts"),
  methodology: () => req<{
    version: string;
    player_weights: Record<string, number>;
    overlap_disclosure: string;
    team_categories: Array<{ key: string; label: string; max_points: number }>;
    tie_breakers: Array<{ order: number; key: string; label: string }>;
    source_policy: string;
  }>("/api/research/methodology"),
  validation: () => req<{ factual_validation: Record<string, unknown> | null; model_backtest: Record<string, unknown> | null }>("/api/research/validation"),
  venues: () => req<{ items: Array<{ id: number; name: string; city: string | null; matches_count: number; avg_first_innings_score: number | null; chase_win_pct: number | null; pp_run_rate: number | null; mid_run_rate: number | null; death_run_rate: number | null; profile_tag: string | null }> }>("/api/research/venues"),

  aiQuery: (query: string, session_id?: number) =>
    req<{ answer: string; citations: Array<{ type: string; id: number; label: string; source: string }>; mode: string }>("/api/ai/query", {
      method: "POST",
      body: JSON.stringify({ query, session_id }),
    }),
};
