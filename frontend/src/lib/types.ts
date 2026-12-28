export interface PlayerSummary {
  id: number;
  cricsheet_id: string | null;
  espn_id: string | null;
  official_name: string;
  unique_name: string;
  nationality: string | null;
  is_indian: boolean;
  is_overseas: boolean;
  is_capped: boolean | null;
  primary_role: string;
  secondary_role: string | null;
  batting_band: string | null;
  typical_batting_position: number | null;
  is_wicketkeeper: boolean;
  is_active_recent: boolean;
  overall_rating: number | null;
  proven_rating: number | null;
  potential_rating: number | null;
  batting_rating: number | null;
  bowling_rating: number | null;
  recent_form_rating: number | null;
  rating_uncertainty: number | null;
  data_confidence: number;
  total_t20_matches: number;
  total_ipl_matches: number;
  total_t20i_matches: number;
  last_match_date: string | null;
  is_ambiguous_name?: boolean;
}

export interface PhaseStat {
  runs: number;
  balls: number;
  sr?: number | null;
  outs?: number;
  wkts?: number;
  econ?: number | null;
}

export interface PlayerWindowStat {
  window_type: string;
  competition_code: string;
  format_type: string;
  matches: number;
  bat_innings: number;
  runs: number;
  balls_faced: number;
  highest_score: number | null;
  fifties: number;
  hundreds: number;
  fours: number;
  sixes: number;
  bat_avg: number | null;
  bat_sr: number | null;
  boundary_pct: number | null;
  six_pct: number | null;
  bat_dot_pct: number | null;
  expected_runs_above_bench: number | null;
  batting_consistency: number | null;
  batting_impact: number | null;
  finishing_index: number | null;
  phases_bat: { powerplay: PhaseStat; middle: PhaseStat; death: PhaseStat };
  situational_bat: { chases: PhaseStat; india: PhaseStat; knockouts: PhaseStat };
  bowl_innings: number;
  balls_bowled: number;
  runs_conceded: number;
  wickets: number;
  bowl_avg: number | null;
  bowl_econ: number | null;
  bowl_sr: number | null;
  bowl_dot_pct: number | null;
  bowl_boundary_pct: number | null;
  runs_prevented: number | null;
  wicket_consistency: number | null;
  bowling_impact: number | null;
  phases_bowl: { powerplay: PhaseStat; middle: PhaseStat; death: PhaseStat };
  situational_bowl: { india: PhaseStat; knockouts: PhaseStat };
  source_code: string;
}

export interface PlayerDetail extends PlayerSummary {
  date_of_birth: string | null;
  batting_hand: string | null;
  bowling_style: string | null;
  availability_status: string;
  capped_status_source: string | null;
  rating_breakdown: {
    methodology_version: string;
    formula: string;
    overlap_disclosure: string;
    components: Record<string, {
      base_weight: number;
      effective_weight: number;
      score_10: number | null;
      bat_score_10?: number | null;
      bowl_score_10?: number | null;
      matches: number;
      runs?: number;
      wickets?: number;
      competition_strength: number;
      reliability_factor?: number;
      status: string;
    }>;
    uncertainty_95_ci: [number | null, number | null];
    hundred_format_note: string | null;
    strengths: string[];
    weaknesses: string[];
  } | null;
  missing_fields: string[];
  source_references: string[];
  aliases: string[];
  windows: Record<string, PlayerWindowStat>;
  competitions: PlayerWindowStat[];
  season_timeline: Array<{
    competition_code: string;
    season: string;
    matches: number;
    runs: number;
    bat_sr: number | null;
    bat_avg: number | null;
    wickets: number;
    bowl_econ: number | null;
  }>;
  recent_matches: Array<{
    match_date: string | null;
    competition_code: string;
    team: string | null;
    runs: number;
    balls: number;
    fours: number;
    sixes: number;
    dismissed: boolean;
    balls_bowled: number;
    runs_conceded: number;
    wickets: number;
  }>;
  matchups_as_batter: Array<{ opponent: string; balls: number; runs: number; dismissals: number; sr: number | null }>;
  matchups_as_bowler: Array<{ opponent: string; balls: number; runs: number; dismissals: number; econ: number | null }>;
}

export interface XIPlayer {
  id: number;
  official_name: string;
  primary_role: string;
  secondary_role?: string | null;
  batting_band?: string | null;
  batting_order?: number;
  is_overseas: boolean;
  is_wicketkeeper: boolean;
  is_captain?: boolean;
  overall_rating: number;
  batting_rating?: number | null;
  bowling_rating?: number | null;
  recent_form_rating?: number;
  data_confidence?: number;
  career_bat_sr?: number | null;
  career_bowl_econ?: number | null;
  career_runs?: number;
  career_wickets?: number;
  impact_use_case?: string;
  eligible_reason?: string;
  exclusion_reason?: string;
}

export interface PlayingXIResult {
  mode: string;
  is_legal: boolean;
  compliance_status?: string;
  violated_constraints: string[];
  eligibility_warnings?: string[];
  playing_xi: XIPlayer[];
  impact_player_options: XIPlayer[];
  best_impact_player: XIPlayer | null;
  bench: XIPlayer[];
  unavailable: XIPlayer[];
  strong_excluded_players: XIPlayer[];
  overseas_count: number;
  overseas_limit?: number;
  bowling_options_count: number;
  bowling_distribution?: Array<{ player_id: number; name: string; role: string; overs: number; bowling_rating: number }>;
  captain: { id: number; name: string } | null;
  wicketkeeper: { id: number; name: string } | null;
  xi_avg_rating?: number;
  solver_status: string;
  impact_rule_note?: string;
}

export interface CategoryScore {
  label: string;
  score: number;
  max_score: number;
  pct: number;
  players: Array<{ id: number; name: string; rating: number }>;
  supporting_stats: Record<string, string | number | null>;
  strengths: string[];
  limitations: string[];
  confidence: number;
  explanation: string;
}

export interface PitchRating {
  code: string;
  name: string;
  score_10: number;
  evidence_type: string;
  description: string;
  recommended_xi_mode: string;
  recommended_xi_avg_rating?: number;
  advantages: string[];
  disadvantages: string[];
}

export interface TeamEval {
  team_id: number;
  team_name: string;
  team_code: string;
  rank: number;
  total_score: number;
  confidence_score: number;
  is_legal_xi: boolean;
  category_scores: Record<string, CategoryScore>;
  playing_xis: Record<string, PlayingXIResult>;
  pitch_ratings: Record<string, PitchRating>;
  tactical_summary: {
    compliance_status?: string;
    eligibility_warnings?: string[];
    v1_score?: number;
    v2_score?: number;
    score_delta_v2_minus_v1?: number;
    xi_mode?: string;
    bowling_plan?: {
      is_valid_plan: boolean;
      total_overs_allocated: number;
      shortfall_overs: number;
      phase_totals: { powerplay: number; middle: number; death: number };
      phase_effectiveness_10: { powerplay: number; middle: number; death: number };
      impact_bowler_included?: string | null;
      warnings: string[];
      bowlers: Array<{
        player_id: number;
        name: string;
        role: string;
        is_impact_sub?: boolean;
        pp_overs: number;
        mid_overs: number;
        death_overs: number;
        total_overs: number;
      }>;
    };
    best_matchup?: { opponent_name: string; opponent_code: string; edge: number } | null;
    worst_matchup?: { opponent_name: string; opponent_code: string; edge: number } | null;
    strengths: string[];
    weaknesses: string[];
    verdict_note: string;
  };
  frozen_squad_players: XIPlayer[];
}

export interface SimTeam {
  team_id: number;
  team_name: string;
  team_code: string;
  is_legal_xi?: boolean;
  compliance_status?: string;
  rating_100: number;
  win_probability_pct: number;
  win_prob_ci_95: [number, number];
  final_probability_pct: number;
  playoff_probability_pct: number;
  top2_probability_pct: number;
  expected_rank: number;
  expected_wins: number;
  wins_p10_p90: [number, number];
  rank_distribution_pct: number[];
}

export interface SimulationResults {
  status: string;
  iterations: number;
  matches_per_pair: number;
  format: string;
  assumptions: { rating_spread: number; match_variance: number; toss_advantage: number; seed: number };
  probability_sum_check: number;
  disclaimer: string;
  teams: SimTeam[];
  sensitivity: Record<string, { top_team: string; avg_win_prob_vs_field: number }>;
}

export interface EvaluationSnapshot {
  id: number;
  session_id: number;
  session_name: string | null;
  is_sample_demo: boolean;
  methodology_version: string;
  data_version: string;
  model_version: string;
  statistical_cutoff_date: string | null;
  frozen_rules: Record<string, number | boolean>;
  frozen_squad_hash: string;
  winner_team_id: number | null;
  runner_up_team_id: number | null;
  close_margin_triggered: boolean;
  tie_breaker_used: string | null;
  verification_report: {
    overall_status: string;
    checks: Array<{ check: string; status: string; detail: string }>;
    critical_issues: string[];
    warnings: string[];
    close_margin_triggered: boolean;
    top2_margin: number | null;
    tie_breaker_used: string | null;
    tie_breaker_comparison: Array<{
      criterion: string;
      top1_code: string;
      top1_value: number;
      top2_code: string;
      top2_value: number;
      edge: string;
    }>;
  };
  simulation_results: SimulationResults | null;
  pitch_rankings: Record<string, Array<{
    rank: number;
    team_id: number;
    team_name: string;
    team_code: string;
    score_10: number;
    recommended_xi_mode: string;
    advantages: string[];
    disadvantages: string[];
  }>> | null;
  ai_summary: {
    headline: string;
    narrative: string;
    key_drivers: string[];
    risk_factors: string[];
    citations: string[];
    mode: string;
  } | null;
  created_at: string | null;
  teams: TeamEval[];
}

export interface SquadMemberItem {
  squad_member_id: number;
  player_id: number;
  official_name: string;
  primary_role: string;
  batting_band: string | null;
  nationality: string | null;
  is_overseas: boolean;
  is_capped: boolean | null;
  is_wicketkeeper: boolean;
  is_captain: boolean;
  is_available: boolean;
  price_crore: number | null;
  acquisition_type: string;
  overall_rating: number | null;
  data_confidence: number;
  is_cross_team_duplicate: boolean;
}

export interface AuctionTeam {
  id: number;
  name: string;
  short_code: string;
  primary_color: string;
  secondary_color: string;
  logo_emoji: string | null;
  purse_crore: number;
  spent_crore: number;
  remaining_crore: number;
  is_submitted: boolean;
  squad_count: number;
  overseas_count: number;
  wicketkeeper_count: number;
  warnings: string[];
  members: SquadMemberItem[];
}

export interface AuctionSession {
  id: number;
  name: string;
  description: string | null;
  season_label: string;
  status: string;
  is_sample_demo: boolean;
  rules: Record<string, number | boolean>;
  methodology_version: string;
  statistical_cutoff_date: string | null;
  finalized_at: string | null;
  latest_snapshot_id: number | null;
  teams: AuctionTeam[];
}
