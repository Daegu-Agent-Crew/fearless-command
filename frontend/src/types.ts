export interface TeamSummary {
  id: string;
  name: string;
  elo: number;
  series_wins: number;
  series_losses: number;
  roster: Record<string, string>;
}

export interface PresetMeta {
  id: string;
  series_id: string;
  title: string;
  date: string;
  game_number: number;
  decision_seq: number;
  c9_wins: number;
  opp_wins: number;
  headline: string;
  actual_c9_pick: string;
  recommended_pick: string;
  comparison_note: string;
}

export interface Recommendation {
  champion: string;
  role: string;
  p_survive: number;
  p_lost: number;
  loss_if_lost_ev: number;
  delay_risk_ev: number;
  urgency: 'LOCK NOW' | 'CONTESTED' | 'DELAYABLE';
  est_game_wr: number;
  est_bo5_ev: number;
  crn_ci95: [number, number];
  crn_paired_se: number;
  runtime_ms: number;
  my_player: string;
  my_games: number;
  my_bayesian_wr: number;
  opp_player: string;
  opp_games: number;
  opp_comfort_left_after: number;
  flex_entropy: number;
  sup_bot_risk_signal: boolean;
}

export interface ResponseBranch {
  id: string;
  label: string;
  opp_response: string[];
  branch_a_pick: string;
  branch_b_pick: string;
  branch_a_bo5_ev: number;
  branch_b_bo5_ev: number;
  delta_bo5_ev: number;
  ci95: [number, number];
  crn_paired_se: number;
  vrf: number;
  runtime_ms: number;
}

export interface DraftAnalysis {
  seq: number;
  game_number: number;
  my_is_blue: boolean;
  blue_has_first_pick: boolean;
  intervening_opp_picks: number;
  intervening_opp_bans: number;
  recommendations: Recommendation[];
  response_branches: ResponseBranch[];
  disclaimer: string;
}

export interface RosterRow {
  role: string;
  player_id: string;
  player_name: string;
  pool_depth_pct: number;
  comfort_count: number;
  risk_level: 'CRITICAL' | 'NARROW' | 'HEALTHY';
  top_champions: { champion: string; games: number; recent_games: number; wr: number; role: string; flex_entropy: number }[];
  is_sup_risk_role: boolean;
}

export interface PinchSignal {
  champion: string;
  role: string;
  target_player: string;
  opp_games: number;
  opp_comfort_remaining_after: number;
  pinch_score: number;
  note: string;
}

export interface MacroStats {
  gd_k: number;
  fb: number;
  ft: number;
  grubs3: number;
  scut: number;
  wr20: number;
  n: number;
}

export interface ScoutingData {
  my_team: { id: string; name: string; elo: number; macro: MacroStats };
  opp_team: { id: string; name: string; elo: number; series_wins: number; series_losses: number; series_wr: number; macro: MacroStats };
  roster_matrix: RosterRow[];
  sup_bot_pinch_signals: PinchSignal[];
  risk_signal_disclaimer: string;
}

export interface PresetDetail {
  preset: PresetMeta;
  my_team: { id: string; name: string; side: string; roster_names: Record<string, string>; elo: number };
  opp_team: { id: string; name: string; side: string; roster_names: Record<string, string>; elo: number };
  blue_has_first_pick: boolean;
  locked_by_game: { game: number; champions: string[] }[];
  locked_prior: string[];
  bans_my: string[];
  bans_opp: string[];
  my_picks_map: Record<string, string>;
  opp_picks_map: Record<string, string>;
  actual_draft_remaining: { seq: number; type: string; team_id: string; champion: string }[];
  analysis: DraftAnalysis;
  scouting: ScoutingData;
}

export interface AuditSummary {
  data_reconciliation: { stage: string; series: number; games_total: number; games_2025: number | null; games_2026: number | null; note: string }[];
  win_prob_ablation: {
    model: string; auc: number; delta_auc: number; ci95: [number, number]; acc: number; hits: string;
    logloss: number; brier: number; g35_auc: number; g35_delta: number; g35_ci95: [number, number];
    sig_all: boolean; sig_g35: boolean;
  }[];
  series_timepoints: { point: string; acc: number; hits: string; auc: number; logloss: number; brier: number }[];
  pick_survival: {
    n_test_rows: number; n_test_series: number; baseline_auc: number; ensemble_auc: number;
    delta_auc: number; delta_auc_ci95: [number, number]; brier: number; ece_10bin: number; ece_note: string;
    subgroups: { name: string; n: number; base_auc: number; ens_auc: number; delta: number }[];
    calibration_bins: { bin: string; pred: number; emp: number; n: number }[];
  };
  first_selection_2026: { y2025_red_fp_pct: number; y2026_red_fp_pct: number; y2026_blue_side_wr: number; y2026_first_pick_wr: number };
  scientific_caveats: string[];
}
