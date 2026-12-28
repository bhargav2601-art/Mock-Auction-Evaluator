import type { AuctionSession, EvaluationSnapshot, PlayerDetail, PlayerSummary, SimulationResults } from "./types";

const rawEnvUrl = (process.env.NEXT_PUBLIC_API_URL || "").trim().replace(/\/+$/, "");

// Keep localhost fallback ONLY during local browser/SSR development.
// In production builds without NEXT_PUBLIC_API_URL, keep empty string so we can
// surface a clear configuration error instead of silently hitting the visitor's localhost!
export const API_BASE =
  rawEnvUrl || (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "");

export function getApiConfigError(): string | null {
  if (typeof window === "undefined") return null;
  const pageHost = window.location.hostname;
  const pageIsLocal = pageHost === "localhost" || pageHost === "127.0.0.1";
  const pageIsHttps = window.location.protocol === "https:";

  if (!API_BASE) {
    if (pageIsLocal) return null; // allow relative rewrite fallback if configured
    return (
      "Backend API URL is not configured for this deployment. " +
      "Deploy the FastAPI backend (e.g. Render/Railway), set NEXT_PUBLIC_API_URL " +
      "to its public HTTPS URL in your frontend host (Cloudflare/Vercel) environment variables, and redeploy."
    );
  }
  if (!pageIsLocal && /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(API_BASE)) {
    return (
      `NEXT_PUBLIC_API_URL is set to "${API_BASE}", which points to the visitor's own device instead of a public backend. ` +
      "Set NEXT_PUBLIC_API_URL in Vercel to your publicly deployed HTTPS FastAPI URL and redeploy."
    );
  }
  if (pageIsHttps && API_BASE.startsWith("http://")) {
    return (
      `Mixed-content blocked: this HTTPS site cannot call the insecure HTTP backend "${API_BASE}". ` +
      "Use an HTTPS backend URL in NEXT_PUBLIC_API_URL and redeploy."
    );
  }
  return null;
}

export interface ApiHealthResponse {
  status: string;
  db_ok?: boolean;
  data_ready?: boolean;
  players_count?: number;
  matches_count?: number;
  db_error?: string | null;
  service?: string;
  version?: string;
  environment?: string;
}

export async function apiFetch(
  path: string,
  init?: RequestInit,
  timeoutMs = 30000
): Promise<Response> {
  const cfgErr = getApiConfigError();
  if (cfgErr) {
    throw new Error(cfgErr);
  }

  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${API_BASE}${normalizedPath}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const res = await fetch(url, {
      ...init,
      cache: "no-store",
      signal: init?.signal ?? controller.signal,
      headers: {
        ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        ...(init?.headers || {}),
      },
    });
    return res;
  } catch (err: unknown) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new Error(
        `Request timed out after ${Math.round(timeoutMs / 1000)}s while contacting ${API_BASE || "the backend API"}. ` +
        "If the backend is on a free tier (e.g. Render), it may be waking up from sleep — wait 30 seconds and retry."
      );
    }
    const target = API_BASE || window.location.origin;
    throw new Error(
      `Could not reach the backend API at ${target} (${normalizedPath}). ` +
      "Verify that the FastAPI backend is running publicly over HTTPS, its CORS settings allow this domain, and check /api/health."
    );
  } finally {
    clearTimeout(timer);
  }
}

async function req<T>(path: string, init?: RequestInit, timeoutMs = 30000): Promise<T> {
  const res = await apiFetch(path, init, timeoutMs);
  if (!res.ok) {
    let msg = `Backend returned HTTP ${res.status} for ${path}`;
    try {
      const data = await res.json();
      if (data?.detail) msg = String(data.detail);
    } catch {
      // non-JSON error body
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => req<ApiHealthResponse>("/api/health", undefined, 10000),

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
    }>(`/api/auctions/${sessionId}/teams/${teamId}/import`, { method: "POST", body: formData }, 45000),
  finalizeSession: (sessionId: number, iterations = 5000) =>
    req<{ snapshot_id: number; verification_status: string }>(`/api/auctions/${sessionId}/finalize`, {
      method: "POST",
      body: JSON.stringify({ iterations }),
    }, 60000),

  latestEvaluation: () => req<EvaluationSnapshot>("/api/evaluations/latest"),
  getEvaluation: (id: number) => req<EvaluationSnapshot>(`/api/evaluations/${id}`),
  resimulate: (snapshotId: number, body: { iterations: number; matches_per_pair: number; rating_spread: number; match_variance: number; toss_advantage: number; seed: number }) =>
    req<SimulationResults>(`/api/evaluations/${snapshotId}/simulate`, { method: "POST", body: JSON.stringify(body) }, 45000),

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
