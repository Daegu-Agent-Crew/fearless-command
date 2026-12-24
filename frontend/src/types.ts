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
  practice_prompt?: string;
  post_review_summary?: string;
  featured_champ?: string;
  revisit_champion?: string;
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
  priority_score?: number;
  rank_group?: number;
  is_tied?: boolean;
  tier_size?: number;
  rank_label?: string;
  gap_vs_tier_anchor_pp?: number;
  sim_margin_95_pp?: number;
}

export interface CloseCallTierGroup {
  rank_group: number;
  champions: string[];
  is_tied: boolean;
}

export interface CloseCallSummary {
  is_top_close_call: boolean;
  tied_top_champions: string[];
  top_gap_pp: number;
  top_margin_95_pp: number;
  tier_groups: CloseCallTierGroup[];
  explanation: string;
}

export interface NextMyOption {
  champion: string;
  role: string;
  p_survive: number;
  p_lost: number;
  reason?: string;
}

export interface BranchOppPick {
  champion: string;
  role: string;
  player: string;
  taken_branch_a: boolean;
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
  next_my_option?: NextMyOption | null;
  branch_b_opp_take?: BranchOppPick | null;
}

export interface RevisitInfo {
  champion: string;
  role: string;
  p_survive: number;
  p_lost: number;
  urgency: string;
  delay_risk_ev: number;
  loss_if_lost_ev: number;
  est_bo5_ev: number;
  est_game_wr: number;
  my_player: string;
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
  revisit_info?: RevisitInfo | null;
  focus_candidate?: string | null;
  compare_candidate?: string | null;
  branches_runtime_ms?: number;
  close_call_summary?: CloseCallSummary | null;
  disclaimer: string;
}

export interface CustomDraftRequest {
  my_team_id: string;
  opp_team_id: string;
  seq: number;
  game_number: number;
  my_wins: number;
  opp_wins: number;
  my_is_blue: boolean;
  blue_has_first_pick: boolean;
  locked_prior: string[];
  bans_my: string[];
  bans_opp: string[];
  my_picks_map: Record<string, string>;
  opp_picks_map: Record<string, string>;
  forced_opp_response?: string[] | null;
  focus_candidate?: string | null;
  n_rollouts?: number;
}

export interface CustomDraftTeamInfo {
  id: string;
  name: string;
  abbr?: string;
  side?: string;
  roster_names?: Record<string, string>;
  elo?: number;
}

export interface CustomDraftResponse {
  mode: string;
  my_team: CustomDraftTeamInfo;
  opp_team: CustomDraftTeamInfo;
  game_number: number;
  my_wins: number;
  opp_wins: number;
  seq: number;
  blue_has_first_pick: boolean;
  locked_prior: string[];
  bans_my: string[];
  bans_opp: string[];
  my_picks_map: Record<string, string>;
  opp_picks_map: Record<string, string>;
  analysis: DraftAnalysis;
  scouting: ScoutingData;
}

export interface FamiliarPick {
  champion: string;
  games: number;
  recent_games?: number;
  wr: number;
  role?: string;
  flex_entropy?: number;
  status: 'AVAILABLE' | 'PICKED' | 'BANNED' | 'LOCKED';
}

export interface RosterRow {
  role: string;
  player_id: string;
  player_name: string;
  pool_depth_pct: number;
  comfort_count: number;
  available_comfort_count?: number;
  picked_comfort_count?: number;
  banned_comfort_count?: number;
  risk_level: 'CRITICAL' | 'NARROW' | 'HEALTHY';
  top_champions: { champion: string; games: number; recent_games: number; wr: number; role: string; flex_entropy: number; status?: string }[];
  familiar_picks?: FamiliarPick[];
  locked_familiar_picks?: FamiliarPick[];
  is_sup_risk_role: boolean;
}

export interface PinchSignal {
  champion: string;
  role: string;
  target_player: string;
  opp_games: number;
  opp_comfort_remaining_after: number;
  pinch_score: number;
  status?: string;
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
  banned_now?: string[];
  picked_now?: string[];
  roster_matrix: RosterRow[];
  sup_bot_pinch_signals: PinchSignal[];
  risk_signal_disclaimer: string;
}

export interface TurnTimelineItem {
  seq: number;
  seq_end?: number;
  slot_label: string;
  team_abbr: string;
  header: string;
  detail: string;
  champion: string | null;
  status: 'done' | 'active' | 'opp' | 'next';
  is_my_turn?: boolean;
}

export interface ReviewTurnItem {
  seq: number;
  slot_label: string;
  team_id: string;
  team_name: string;
  team_abbr: string;
  side: string;
  is_my_team: boolean;
  champion: string;
  role: string;
}

export interface RiskItem {
  champion: string;
  role: string;
  model_rank?: number | null;
  p_survive: number;
  p_lost: number;
  urgency: string;
  delay_risk_ev: number | null;
  loss_if_lost_ev: number | null;
  est_bo5_ev: number | null;
  est_game_wr: number | null;
  my_player?: string | null;
  opp_player?: string | null;
  opp_games?: number | null;
}

export interface ReviewSequence {
  post_review_summary: string;
  turns: ReviewTurnItem[];
  what_was_at_risk: {
    recommended_pick: RiskItem;
    model_top_pick?: RiskItem;
    actual_c9_pick: RiskItem;
    model_matches_recorded?: boolean;
    is_validation_case: boolean;
  };
}

export interface LockedGameEntry {
  game: number;
  champions: string[];
  c9_picks?: string[];
  opp_picks?: string[];
  winner_name?: string;
  winner_abbr?: string;
  winner_side?: string;
}

export interface PresetDetail {
  preset: PresetMeta;
  my_team: { id: string; name: string; abbr?: string; side: string; roster_names: Record<string, string>; elo: number };
  opp_team: { id: string; name: string; abbr?: string; side: string; roster_names: Record<string, string>; elo: number };
  blue_has_first_pick: boolean;
  locked_by_game: LockedGameEntry[];
  locked_prior: string[];
  bans_my: string[];
  bans_opp: string[];
  my_picks_map: Record<string, string>;
  opp_picks_map: Record<string, string>;
  turn_timeline?: TurnTimelineItem[];
  review_sequence?: ReviewSequence;
  actual_draft_remaining?: { seq: number; type: string; team_id: string; champion: string }[];
  analysis: DraftAnalysis;
  scouting: ScoutingData;
}

export interface AuditSummary {
  eval_meta?: {
    train_version: string;
    eval_date: string;
    research_vs_service_note: string;
  };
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
    deployed_service_model?: {
      name: string;
      oos_2026_auc: number;
      delta_auc: number;
      brier: number;
      logloss: number;
      train_split: string;
      eval_split: string;
      evaluated_at: string;
      note: string;
    };
    subgroups: { name: string; n: number; base_auc: number; ens_auc: number; delta: number }[];
    calibration_bins: { bin: string; pred: number; emp: number; n: number }[];
  };
  first_selection_2026: { y2025_red_fp_pct: number; y2026_red_fp_pct: number; y2026_blue_side_wr: number; y2026_first_pick_wr: number };
  scientific_caveats: string[];
}
