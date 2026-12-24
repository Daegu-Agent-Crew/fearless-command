"""
FEARLESS COMMAND — FastAPI Backend Server
Serves:
  - /api/health
  - /api/teams                    (teams list with Elo, W/L, latest roster)
  - /api/scouting                 (Pre-Match Scouting Board + SUP/BOT Risk Signals + PICKED status)
  - /api/presets                  (3 Verified Cloud9 Kia Bo5 Time-Machine Presets)
  - /api/preset/{preset_id}       (Exact pre-series strictly causal draft state + Delay Risk + CRN Branching!)
  - /api/draft/analyze            (Live interactive turn analysis: Survival + Delay Risk + CRN Branching + Coach Override!)
  - /api/draft/custom             (Live Custom Draft Sandbox: any 2 teams, Fearless locks, bans, picks & 2026 First Selection!)
  - /api/audit                    (Verified Stage 0 / Exp 1 / Exp 2 / Exp 3 Scientific Audit Lab tables)
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from engine import (
    DRAFT_TEMPLATE_20,
    ROLES,
    TIME_MACHINE_PRESETS,
    FearlessCommandEngine,
)

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
LOCAL_BACKEND_CACHE = BACKEND_DIR / "cache" / "lol_745_extracted.json"
LEGACY_PARENT_CACHE = REPO_ROOT.parent / "data" / "lol_745_extracted.json"
DEMO_SNAPSHOT_PATH = REPO_ROOT / "frontend" / "src" / "data" / "demoSnapshot.json"

app = FastAPI(
    title="FEARLESS COMMAND API",
    description="Cloud9 x JetBrains Sky's The Limit Hackathon 2026 — Category 2 (LoL Fearless Draft Intelligence)",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def resolve_local_cache_path() -> Path | None:
    """Resolve local GRID JSON cache in priority order: FC_LOCAL_CACHE -> backend/cache -> ../../data."""
    env_override = os.environ.get("FC_LOCAL_CACHE", "").strip()
    if env_override:
        p = Path(env_override)
        return p if p.exists() else None
    for cand in (LOCAL_BACKEND_CACHE, LEGACY_PARENT_CACHE):
        if cand.exists():
            return cand
    return None


@lru_cache(maxsize=1)
def _load_demo_snapshot() -> dict[str, Any] | None:
    if DEMO_SNAPSHOT_PATH.exists():
        return json.loads(DEMO_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    return None


@lru_cache(maxsize=2)
def _get_full_engine_cached(cache_path_str: str) -> FearlessCommandEngine:
    eng = FearlessCommandEngine()
    eng.fit_from_cache(Path(cache_path_str), cutoff_date=None)
    return eng


def get_full_engine() -> FearlessCommandEngine:
    cache_path = resolve_local_cache_path()
    if cache_path is None:
        raise RuntimeError(
            "Local GRID cache not found. Run: python backend/build_cache.py --data-dir /path/to/stl-hackathon-2026-grid-starter"
        )
    return _get_full_engine_cached(str(cache_path.resolve()))


@lru_cache(maxsize=8)
def _get_cutoff_engine_cached(cache_path_str: str, cutoff_date: str) -> FearlessCommandEngine:
    eng = FearlessCommandEngine()
    eng.fit_from_cache(Path(cache_path_str), cutoff_date=cutoff_date)
    return eng


def get_cutoff_engine(cutoff_date: str) -> FearlessCommandEngine:
    """Strictly causal engine fitted ONLY on games strictly BEFORE cutoff_date (zero future leakage for Time Machine!)."""
    cache_path = resolve_local_cache_path()
    if cache_path is None:
        raise RuntimeError(
            "Local GRID cache not found. Run: python backend/build_cache.py --data-dir /path/to/stl-hackathon-2026-grid-starter"
        )
    return _get_cutoff_engine_cached(str(cache_path.resolve()), cutoff_date)


# Verified Empirical Audit Metrics from Stage 0, Exp 1, Exp 2, Exp 3 (2025 Train -> 2026 OOS)
AUDIT_SUMMARY: dict[str, Any] = {
    "eval_meta": {
        "train_version": "2025-causal-v1.1 (80-game warm-up excluded)",
        "eval_date": "2026-12-23",
        "research_vs_service_note": "Offline audit tables report the 58-feature LR+LightGBM calibrated ensemble from exp1_pick_survival.py (2026 OOS AUC 0.7661, +0.1892 vs baseline); the live FastAPI service deploys the lightweight 18-feature LogisticRegression(C=0.05) model (2026 OOS AUC 0.7163, +0.1392 vs baseline, ECE 0.0113) for <1ms turn scoring.",
        "train_split": "2025 pro LoL series (strict chronological causal priors, 80-game warm-up excluded)",
        "eval_split": "2026 OOS holdout (440 games / 202 series / 30,488 pick-survival candidate rows)",
        "evaluated_at": "2026-12-23",
        "research_benchmark_model": "58-feature LR + LightGBM Calibrated Ensemble (2026 OOS AUC 0.7661, +0.1892 vs Global PB)",
        "deployed_service_model": "18-feature LogisticRegression C=0.05 (2026 OOS AUC 0.7163, +0.1392 vs Global PB, ECE 0.0113)",
        "note": "Offline audit tables report the 58-feature research LR+LGBM ensemble from exp1_pick_survival.py; live API scoring deploys the fast 18-feature LogisticRegression(C=0.05) service model for <1ms turn latency and tight calibration.",
    },
    "data_reconciliation": [
        {"stage": "Official README Raw LoL Dataset", "series": 745, "games_total": 1741, "games_2025": None, "games_2026": None, "note": "LCK, LEC, LTA, LCS (2025-2026)"},
        {"stage": "Excluded during .zst extraction", "series": 0, "games_total": -2, "games_2025": None, "games_2026": None, "note": "Unfinished / multi-session fragment (2885343)"},
        {"stage": "Excluded GRID valid: false series", "series": -17, "games_total": -42, "games_2025": -32, "games_2026": -10, "note": "Invalidated GRID feed sessions"},
        {"stage": "Excluded non-5v5 anomalies", "series": 0, "games_total": -15, "games_2025": -11, "games_2026": -4, "note": "[5,6] duplicate/sub player slot rows"},
        {"stage": "Excluded 2025 early warm-up", "series": 0, "games_total": -80, "games_2025": -80, "games_2026": 0, "note": "Used strictly to warm causal priors"},
        {"stage": "Final Modeled Dataset (Zero Leakage)", "series": 728, "games_total": 1602, "games_2025": 1162, "games_2026": 440, "note": "G3-G5 Deep Fearless test = 104 games"},
    ],
    "win_prob_ablation": [
        {"model": "Elo Only (Baseline)", "auc": 0.6668, "delta_auc": 0.0, "ci95": [0.0, 0.0], "acc": 63.64, "hits": "280/440", "logloss": 0.6624, "brier": 0.2312, "g35_auc": 0.6077, "g35_delta": 0.0, "g35_ci95": [0.0, 0.0], "sig_all": False, "sig_g35": False},
        {"model": "Elo + Naive Draft (WR+Syn+Lane)", "auc": 0.6618, "delta_auc": -0.0051, "ci95": [-0.0093, -0.0014], "acc": 64.09, "hits": "282/440", "logloss": 0.6674, "brier": 0.2334, "g35_auc": 0.5959, "g35_delta": -0.0119, "g35_ci95": [-0.0261, 0.0], "sig_all": False, "sig_g35": False},
        {"model": "Elo + Player-Aware", "auc": 0.6768, "delta_auc": 0.0100, "ci95": [0.0021, 0.0182], "acc": 65.45, "hits": "288/440", "logloss": 0.6541, "brier": 0.2278, "g35_auc": 0.6115, "g35_delta": 0.0038, "g35_ci95": [-0.0133, 0.0209], "sig_all": True, "sig_g35": False},
        {"model": "Elo + .zst Macro (Patch 15.9 Norm)", "auc": 0.6735, "delta_auc": 0.0067, "ci95": [-0.0055, 0.0197], "acc": 65.68, "hits": "289/440", "logloss": 0.6560, "brier": 0.2283, "g35_auc": 0.6523, "g35_delta": 0.0446, "g35_ci95": [0.0071, 0.0892], "sig_all": False, "sig_g35": True},
        {"model": "Pruned Combined (LR C=0.1)", "auc": 0.6787, "delta_auc": 0.0119, "ci95": [-0.0046, 0.0293], "acc": 66.14, "hits": "291/440", "logloss": 0.6495, "brier": 0.2257, "g35_auc": 0.6580, "g35_delta": 0.0503, "g35_ci95": [0.0094, 0.0998], "sig_all": False, "sig_g35": True},
        {"model": "Pruned Combined (50/50 LR+LGBM Ens)", "auc": 0.6782, "delta_auc": 0.0114, "ci95": [-0.0028, 0.0270], "acc": 65.91, "hits": "290/440", "logloss": 0.6431, "brier": 0.2249, "g35_auc": 0.6519, "g35_delta": 0.0442, "g35_ci95": [0.0101, 0.0832], "sig_all": True, "sig_g35": True},
        {"model": "Full (Unpruned incl. Naive Draft & 8D)", "auc": 0.6724, "delta_auc": 0.0056, "ci95": [-0.0102, 0.0221], "acc": 65.23, "hits": "287/440", "logloss": 0.6580, "brier": 0.2291, "g35_auc": 0.6367, "g35_delta": 0.0290, "g35_ci95": [-0.0142, 0.0769], "sig_all": False, "sig_g35": False},
    ],
    "series_timepoints": [
        {"point": "[T0a] Pre-Series (Elo Only)", "acc": 72.39, "hits": "97/134", "auc": 0.7920, "logloss": 0.5716, "brier": 0.1931},
        {"point": "[T0b] Pre-Series (Elo + .zst Macro)", "acc": 74.63, "hits": "100/134", "auc": 0.8093, "logloss": 0.5575, "brier": 0.1853},
        {"point": "[T1] Post-G1 Draft (Pruned LR + T0b)", "acc": 76.87, "hits": "103/134", "auc": 0.8134, "logloss": 0.5438, "brier": 0.1794},
        {"point": "[T2] Live Post-G1 Result", "acc": 80.60, "hits": "108/134", "auc": 0.8950, "logloss": 0.4340, "brier": 0.1345},
    ],
    "pick_survival": {
        "n_test_rows": 30488,
        "n_test_series": 202,
        "baseline_auc": 0.5771,
        "ensemble_auc": 0.7661,
        "delta_auc": 0.1892,
        "delta_auc_ci95": [0.1784, 0.2004],
        "brier": 0.0835,
        "logloss": 0.2824,
        "ece_10bin": 0.0179,
        "ece_note": "Mean calibration error across all 30,488 predictions (not a per-prediction error bound).",
        "deployed_service_model": {
            "name": "Deployed Service Logistic Regression (18 features, L2 C=0.05)",
            "oos_2026_auc": 0.7163,
            "delta_auc": 0.1392,
            "brier": 0.0849,
            "logloss": 0.2960,
            "ece_10bin": 0.0113,
            "train_split": "2025 pro games (strict chronological causal priors, 80-game warm-up excluded)",
            "eval_split": "2026 OOS (n=30,488 uncensored candidate turns across 202 series)",
            "evaluated_at": "2026-12-23",
            "note": "Fast 18-feature LogisticRegression(C=0.05) deployed in the live FastAPI service (<1ms scoring, ECE 0.0113). Offline 58-feature LR+LightGBM research ensemble achieves 0.7661 AUC (+0.1892 vs Global PB baseline) and 58-feature L2 LR achieves 0.7623 AUC.",
        },
        "subgroups": [
            {"name": "All 2026 OOS Turns", "n": 30488, "base_auc": 0.5771, "ens_auc": 0.7661, "delta": 0.1892},
            {"name": "Round 1 (seq 7, 9)", "n": 12474, "base_auc": 0.5983, "ens_auc": 0.7485, "delta": 0.1505},
            {"name": "Cross-Phase (seq 11, 12)", "n": 11687, "base_auc": 0.5580, "ens_auc": 0.7410, "delta": 0.1830},
            {"name": "Round 2 (seq 17)", "n": 6327, "base_auc": 0.5803, "ens_auc": 0.8280, "delta": 0.2477},
            {"name": "Deep Fearless (Games 3-5)", "n": 7235, "base_auc": 0.5814, "ens_auc": 0.7661, "delta": 0.1843},
        ],
        "calibration_bins": [
            {"bin": "0.2-0.3", "pred": 0.288, "emp": 0.333, "n": 3},
            {"bin": "0.3-0.4", "pred": 0.357, "emp": 0.650, "n": 20},
            {"bin": "0.4-0.5", "pred": 0.462, "emp": 0.714, "n": 189},
            {"bin": "0.5-0.6", "pred": 0.558, "emp": 0.698, "n": 629},
            {"bin": "0.6-0.7", "pred": 0.658, "emp": 0.753, "n": 1839},
            {"bin": "0.7-0.8", "pred": 0.755, "emp": 0.811, "n": 3616},
            {"bin": "0.8-0.9", "pred": 0.855, "emp": 0.852, "n": 6835},
            {"bin": "0.9-1.0", "pred": 0.966, "emp": 0.965, "n": 17357},
        ],
    },
    "first_selection_2026": {
        "y2025_red_fp_pct": 0.0,
        "y2026_red_fp_pct": 53.4,
        "y2026_blue_side_wr": 55.2,
        "y2026_first_pick_wr": 50.9,
    },
    "scientific_caveats": [
        "Pre-game causal role inference achieved 4,400/4,400 (100.00%) accuracy on 2026 games with zero post-game stat or champion leakage.",
        "2026 OOS metrics reflect iterative feature pruning; 2025-only 5-fold series-grouped CV (AUC 0.7009, LogLoss 0.6279) was used for all hyperparameter selection.",
        "Offline research Pick Survival benchmark uses a 58-feature LR+LightGBM calibrated ensemble (2026 OOS AUC 0.7661); the live FastAPI service runs a lightweight 18-feature LogisticRegression(C=0.05) model (2026 OOS AUC 0.7163, ECE 0.0113).",
        "CRN 95% CIs reflect Monte Carlo simulation precision under model assumptions, not total real-world strategic uncertainty.",
        "Single-champion macro disruption failed multiple-testing control (0/1,148 BH-FDR q<0.10, split-half r~0) and is intentionally excluded; only Support (SUP) within-team comfort-cliff risk signals (-1,440G overall p=0.0025; -1,848G G3-5 p=0.034) are shown as correlational risk indicators.",
    ],
}


class DraftAnalyzeRequest(BaseModel):
    my_team_id: str
    opp_team_id: str
    seq: int = Field(default=9, ge=1, le=20)
    game_number: int = Field(default=4, ge=1, le=5)
    my_wins: int = Field(default=2, ge=0, le=2)
    opp_wins: int = Field(default=1, ge=0, le=2)
    my_is_blue: bool = False
    blue_has_first_pick: bool = True
    locked_prior: list[str] = Field(default_factory=list)
    bans_now: list[str] = Field(default_factory=list)
    my_picks_map: dict[str, str] = Field(default_factory=dict)
    opp_picks_map: dict[str, str] = Field(default_factory=dict)
    forced_opp_response: list[str] | None = None
    revisit_champion: str | None = None
    focus_candidate: str | None = None
    cutoff_date: str | None = None
    n_rollouts: int = Field(default=4000, ge=500, le=10000)


class CustomDraftRequest(BaseModel):
    my_team_id: str
    opp_team_id: str
    seq: int = Field(default=9, ge=7, le=20)
    game_number: int = Field(default=1, ge=1, le=5)
    my_wins: int = Field(default=0, ge=0, le=2)
    opp_wins: int = Field(default=0, ge=0, le=2)
    my_is_blue: bool = True
    blue_has_first_pick: bool = True
    locked_prior: list[str] = Field(default_factory=list)
    bans_my: list[str] = Field(default_factory=list)
    bans_opp: list[str] = Field(default_factory=list)
    my_picks_map: dict[str, str] = Field(default_factory=dict)
    opp_picks_map: dict[str, str] = Field(default_factory=dict)
    forced_opp_response: list[str] | None = None
    focus_candidate: str | None = None
    n_rollouts: int = Field(default=5000, ge=1000, le=10000)


def _team_abbr(name: str) -> str:
    low = name.lower()
    if "cloud9" in low:
        return "C9"
    if "flyquest" in low:
        return "FLY"
    if "100 thieves" in low:
        return "100T"
    if "team liquid" in low:
        return "TL"
    if "shopify" in low:
        return "SR"
    if "dignitas" in low:
        return "DIG"
    words = [w for w in name.replace("-", " ").split() if w]
    if len(words) >= 2:
        return "".join(w[0].upper() for w in words[:3])
    return name[:3].upper()


def _build_pick_slot_labels(blue_has_fp: bool) -> dict[int, str]:
    """Map pick sequence number (7..20) -> exact side-aware pick slot label (B1, R1, R2, B2, ...)."""
    p_side = "B" if blue_has_fp else "R"
    s_side = "R" if blue_has_fp else "B"
    counts = {"B": 0, "R": 0}
    labels: dict[int, str] = {}
    for seq_n, act_type, actor in DRAFT_TEMPLATE_20:
        if act_type != "pick":
            continue
        side_char = p_side if actor == "P" else s_side
        counts[side_char] += 1
        labels[seq_n] = f"{side_char}{counts[side_char]}"
    return labels


def build_preset_payload(
    eng: FearlessCommandEngine,
    series: dict[str, Any],
    preset: dict[str, Any],
    n_rollouts: int = 5000,
) -> dict[str, Any]:
    """
    Strictly causal turn-seq preset builder.
    Pre-decision stage (roles, picks maps, analysis, scouting, turn_timeline) NEVER inspects
    draft actions with seq >= decision_seq or any post-game player['champion'] field.
    Post-decision review_sequence is computed strictly AFTER analyze_decision_turn returns.
    """
    games = sorted(series["games"], key=lambda x: x["game_number"])
    target_g = next(g for g in games if g["game_number"] == preset["game_number"])
    c9_t = next(t for t in target_g["teams"] if "cloud9" in t["name"].lower())
    opp_t = next(t for t in target_g["teams"] if "cloud9" not in t["name"].lower())

    # === STAGE 1: STRICTLY CAUSAL PRE-DECISION STATE (ZERO FUTURE LEAKAGE) ===
    # Strip post-game 'champion' field before pre-game role inference!
    c9_players_pregame = [{"player_id": p["player_id"], "name": p["name"], "champion": ""} for p in c9_t["players"]]
    opp_players_pregame = [{"player_id": p["player_id"], "name": p["name"], "champion": ""} for p in opp_t["players"]]
    c9_roles = eng.infer_roles_pregame(c9_players_pregame)
    opp_roles = eng.infer_roles_pregame(opp_players_pregame)
    c9_roster = {r: p["player_id"] for p, r in zip(c9_players_pregame, c9_roles)}
    opp_roster = {r: p["player_id"] for p, r in zip(opp_players_pregame, opp_roles)}
    c9_names = {r: p["name"].strip() for p, r in zip(c9_players_pregame, c9_roles)}
    opp_names = {r: p["name"].strip() for p, r in zip(opp_players_pregame, opp_roles)}

    # Collect Fearless locked champions from earlier games strictly BEFORE game_number
    locked_by_game = []
    locked_prior: set[str] = set()
    for g in games:
        if g["game_number"] < preset["game_number"]:
            picks = [p["champion"] for t in g["teams"] for p in t["players"]]
            g_c9 = next((t for t in g["teams"] if "cloud9" in t["name"].lower()), g["teams"][0])
            g_opp = next((t for t in g["teams"] if t["team_id"] != g_c9["team_id"]), g["teams"][1])
            winner_t = g_c9 if g_c9.get("won") else g_opp
            locked_by_game.append({
                "game": g["game_number"],
                "champions": picks,
                "c9_picks": [p["champion"] for p in g_c9["players"]],
                "opp_picks": [p["champion"] for p in g_opp["players"]],
                "winner_name": winner_t["name"],
                "winner_abbr": _team_abbr(winner_t["name"]),
                "winner_side": winner_t.get("side"),
            })
            locked_prior.update(picks)

    # Reconstruct exact draft state strictly BEFORE decision_seq
    draft = sorted(target_g.get("draft", []), key=lambda x: x["seq"])
    dec_seq = preset["decision_seq"]
    draft_before_dec = [a for a in draft if a["seq"] < dec_seq]
    bans_c9: list[str] = []
    bans_opp: list[str] = []
    my_picks_pre: list[str] = []
    opp_picks_pre: list[str] = []
    for a in draft_before_dec:
        if a["type"] == "ban":
            if a["team_id"] == c9_t["team_id"]:
                bans_c9.append(a["champion"])
            else:
                bans_opp.append(a["champion"])
        elif a["type"] == "pick":
            if a["team_id"] == c9_t["team_id"]:
                my_picks_pre.append(a["champion"])
            else:
                opp_picks_pre.append(a["champion"])

    # Assign pre-decision picks to open roles using ONLY causal priors (NEVER post-game mappings!)
    my_picks_map = eng.assign_picks_to_roles_causal(c9_roster, my_picks_pre)
    opp_picks_map = eng.assign_picks_to_roles_causal(opp_roster, opp_picks_pre)

    blue_t = next(t for t in target_g["teams"] if t["side"] == "blue")
    seq7_act = next((a for a in draft_before_dec if a["seq"] == 7), None)
    fp_tid = seq7_act["team_id"] if seq7_act else blue_t["team_id"]
    blue_has_fp = fp_tid == blue_t["team_id"]
    my_is_blue = c9_t["side"] == "blue"
    banned_now_set = set(bans_c9) | set(bans_opp)
    picked_now_set = set(my_picks_map.values()) | set(opp_picks_map.values())

    # Strictly causal decision turn analysis: NEVER pass actual_c9_pick, recommended_pick, or revisit_champion!
    analysis = eng.analyze_decision_turn(
        my_tid=c9_t["team_id"],
        opp_tid=opp_t["team_id"],
        my_roster=c9_roster,
        opp_roster=opp_roster,
        seq=dec_seq,
        game_number=preset["game_number"],
        my_wins=preset["c9_wins"],
        opp_wins=preset["opp_wins"],
        my_is_blue=my_is_blue,
        blue_has_first_pick=blue_has_fp,
        locked_prior=locked_prior,
        bans_now=banned_now_set,
        my_picks_map=my_picks_map,
        opp_picks_map=opp_picks_map,
        n_rollouts=n_rollouts,
        revisit_champion=None,
        extra_champions=None,
    )

    scouting_data = eng.get_team_scouting(
        c9_t["team_id"],
        opp_t["team_id"],
        locked_prior,
        banned_now=banned_now_set,
        picked_now=picked_now_set,
        my_roster_override=c9_roster,
        opp_roster_override=opp_roster,
    )

    # Build 5-step zero-spoiler turn_timeline around dec_seq using ONLY draft_before_dec
    slot_labels = _build_pick_slot_labels(blue_has_fp)
    c9_abbr = _team_abbr(c9_t["name"])
    opp_abbr = _team_abbr(opp_t["name"])
    draft_before_by_seq = {a["seq"]: a for a in draft_before_dec}

    def _abbr_for_tid(tid: str) -> str:
        return c9_abbr if tid == c9_t["team_id"] else opp_abbr

    turn_timeline = []
    for s_prev in (dec_seq - 2, dec_seq - 1):
        act_prev = draft_before_by_seq.get(s_prev)
        if act_prev and act_prev["type"] == "pick":
            t_abbr = _abbr_for_tid(act_prev["team_id"])
            s_lbl = slot_labels.get(s_prev, f"P{s_prev}")
            turn_timeline.append({
                "seq": s_prev,
                "slot_label": s_lbl,
                "team_abbr": t_abbr,
                "header": f"{t_abbr}/{s_lbl}",
                "detail": act_prev["champion"],
                "champion": act_prev["champion"],
                "status": "completed",
                "is_my_turn": act_prev["team_id"] == c9_t["team_id"],
            })
    cur_slot = slot_labels.get(dec_seq, f"P{dec_seq}")
    turn_timeline.append({
        "seq": dec_seq,
        "slot_label": cur_slot,
        "team_abbr": c9_abbr,
        "header": f"{c9_abbr}/{cur_slot}",
        "detail": "PREVIEW",
        "champion": None,
        "status": "current",
        "is_my_turn": True,
    })
    opp_slot_a = slot_labels.get(dec_seq + 1, "B2")
    opp_slot_b = slot_labels.get(dec_seq + 2, "B3")
    turn_timeline.append({
        "seq": dec_seq + 1,
        "seq_end": dec_seq + 2,
        "slot_label": f"{opp_slot_a}+{opp_slot_b}",
        "team_abbr": opp_abbr,
        "header": f"{opp_abbr}/{opp_slot_a}+{opp_slot_b}",
        "detail": "Two picks",
        "champion": None,
        "status": "upcoming_opp",
        "is_my_turn": False,
    })
    next_my_seq = dec_seq + 3
    next_slot = slot_labels.get(next_my_seq, "R3")
    turn_timeline.append({
        "seq": next_my_seq,
        "slot_label": next_slot,
        "team_abbr": c9_abbr,
        "header": f"{c9_abbr}/{next_slot}",
        "detail": "Next turn",
        "champion": None,
        "status": "next_my_turn",
        "is_my_turn": True,
    })

    # === STAGE 2: POST-DECISION REVIEW (STRICTLY AFTER analyze_decision_turn RETURNS) ===
    top_rec = analysis["recommendations"][0] if analysis["recommendations"] else None
    preset_out = dict(preset)
    if top_rec is not None:
        preset_out["recommended_pick"] = top_rec["champion"]
        preset_out["featured_champ"] = top_rec["champion"]
    if analysis.get("revisit_info"):
        preset_out["revisit_champion"] = analysis["revisit_info"]["champion"]

    actual_c9_role_by_champ = {p["champion"]: r for p, r in zip(c9_t["players"], c9_roles)}
    actual_opp_role_by_champ = {p["champion"]: r for p, r in zip(opp_t["players"], opp_roles)}

    review_turns = []
    for a in draft:
        if dec_seq <= a["seq"] <= dec_seq + 3 and a["type"] == "pick":
            is_my = a["team_id"] == c9_t["team_id"]
            role_map = actual_c9_role_by_champ if is_my else actual_opp_role_by_champ
            review_turns.append({
                "seq": a["seq"],
                "slot_label": slot_labels.get(a["seq"], f"P{a['seq']}"),
                "team_id": a["team_id"],
                "team_name": c9_t["name"] if is_my else opp_t["name"],
                "team_abbr": c9_abbr if is_my else opp_abbr,
                "side": c9_t["side"] if is_my else opp_t["side"],
                "is_my_team": is_my,
                "champion": a["champion"],
                "role": role_map.get(a["champion"], eng.get_champ_primary_role(a["champion"])),
            })

    rec_by_champ = {r["champion"]: r for r in analysis["recommendations"]}
    rec_rank_by_champ = {r["champion"]: idx for idx, r in enumerate(analysis["recommendations"], 1)}

    def _risk_snapshot(ch_name: str) -> dict[str, Any] | None:
        entry = rec_by_champ.get(ch_name)
        if entry:
            return {
                "champion": entry["champion"],
                "role": entry["role"],
                "model_rank": rec_rank_by_champ[ch_name],
                "p_survive": entry["p_survive"],
                "p_lost": entry["p_lost"],
                "urgency": entry["urgency"],
                "delay_risk_ev": entry["delay_risk_ev"],
                "loss_if_lost_ev": entry["loss_if_lost_ev"],
                "est_bo5_ev": entry["est_bo5_ev"],
                "est_game_wr": entry["est_game_wr"],
                "my_player": entry["my_player"],
                "opp_player": entry["opp_player"],
                "opp_games": entry["opp_games"],
            }
        # Fallback using exact same survival model if recorded pick was outside top-12 candidates
        sf = eng.extract_survival_features(
            ch_name, dec_seq, c9_t["team_id"], opp_t["team_id"], c9_roster, opp_roster,
            list(my_picks_map.values()), list(opp_picks_map.values()),
            locked_prior | banned_now_set | picked_now_set,
            preset["game_number"], int(blue_has_fp),
        )
        ps = eng.predict_survival_prob(sf)
        ps_pct = round(100.0 * ps, 1)
        return {
            "champion": ch_name,
            "role": eng.get_champ_primary_role(ch_name),
            "model_rank": None,
            "p_survive": ps_pct,
            "p_lost": round(100.0 - ps_pct, 1),
            "urgency": "LOCK NOW" if ps < 0.82 else ("CONTESTED" if ps < 0.92 else "DELAYABLE"),
            "delay_risk_ev": None,
            "loss_if_lost_ev": None,
            "est_bo5_ev": None,
            "est_game_wr": None,
            "my_player": None,
            "opp_player": None,
            "opp_games": None,
        }

    model_top_champ = top_rec["champion"] if top_rec else preset_out["recommended_pick"]
    model_top_pick = _risk_snapshot(model_top_champ)
    actual_c9_pick_item = _risk_snapshot(preset_out["actual_c9_pick"])
    model_matches_recorded = model_top_champ == preset_out["actual_c9_pick"]

    dynamic_post_review_summaries = {
        "c9_fly_playoffs_2796218_g5_s9": (
            f"Recorded draft · Cloud9 locked Sejuani at R2 (highest steal risk in pool) "
            f"and FlyQuest answered with Ziggs + Tristana, while the model's top priority pick was {model_top_champ}."
        ),
        "c9_fly_finals_2796222_g4_s9": (
            f"Recorded draft · Cloud9 took Aurora at R2 and FlyQuest answered with Corki + Nautilus, "
            f"while the model's top priority pick was {model_top_champ}."
        ),
        "c9_100t_playoffs_2825047_g5_s9": (
            f"Recorded draft · Cloud9 took Leona at R2 and 100 Thieves answered with Yone + Gwen, "
            f"while the model's top priority pick was {model_top_champ}."
        ),
    }
    if preset_out["id"] in dynamic_post_review_summaries:
        preset_out["post_review_summary"] = dynamic_post_review_summaries[preset_out["id"]]

    review_sequence = {
        "post_review_summary": preset_out["post_review_summary"],
        "turns": review_turns,
        "what_was_at_risk": {
            "recommended_pick": model_top_pick,
            "model_top_pick": model_top_pick,
            "actual_c9_pick": actual_c9_pick_item,
            "model_matches_recorded": model_matches_recorded,
            "is_validation_case": model_matches_recorded,
        },
    }

    return {
        "preset": preset_out,
        "my_team": {"id": c9_t["team_id"], "name": c9_t["name"], "abbr": c9_abbr, "side": c9_t["side"], "roster_names": c9_names, "elo": round(eng.team_elo[c9_t["team_id"]], 1)},
        "opp_team": {"id": opp_t["team_id"], "name": opp_t["name"], "abbr": opp_abbr, "side": opp_t["side"], "roster_names": opp_names, "elo": round(eng.team_elo[opp_t["team_id"]], 1)},
        "blue_has_first_pick": blue_has_fp,
        "locked_by_game": locked_by_game,
        "locked_prior": sorted(locked_prior),
        "bans_my": bans_c9,
        "bans_opp": bans_opp,
        "my_picks_map": my_picks_map,
        "opp_picks_map": opp_picks_map,
        "turn_timeline": turn_timeline,
        "review_sequence": review_sequence,
        "analysis": analysis,
        "scouting": scouting_data,
    }


@app.get("/api/health")
def health():
    if resolve_local_cache_path() is None:
        snap = _load_demo_snapshot()
        if snap is not None:
            return {
                "status": "ok",
                "mode": "snapshot_fallback",
                "valid_series": 728,
                "teams_indexed": len(snap.get("teams", [])),
                "champions_indexed": len(snap.get("champions", [])),
                "note": "Run python backend/build_cache.py with STL_DATA_DIR for full live GRID mode.",
            }
        raise HTTPException(
            status_code=503,
            detail="No local GRID cache or demo snapshot found. Run python backend/build_cache.py with STL_DATA_DIR.",
        )
    eng = get_full_engine()
    return {
        "status": "ok",
        "mode": "local_full_grid",
        "valid_series": len(eng.all_valid_series),
        "teams_indexed": len(eng.team_name),
        "champions_indexed": len(eng.champ_games),
    }


@app.get("/api/teams")
def list_teams():
    if resolve_local_cache_path() is None:
        snap = _load_demo_snapshot()
        if snap is not None:
            return {"teams": snap.get("teams", []), "champions": snap.get("champions", [])}
        raise HTTPException(
            status_code=503,
            detail="Local GRID cache not found. Run python backend/build_cache.py with STL_DATA_DIR.",
        )
    eng = get_full_engine()
    teams = []
    for tid, name in eng.team_name.items():
        w, l = eng.team_series_wl[tid]
        if w + l < 5:
            continue
        roster = eng.team_latest_roster.get(tid, {})
        teams.append({
            "id": tid,
            "name": name,
            "elo": round(eng.team_elo[tid], 1),
            "series_wins": w,
            "series_losses": l,
            "roster": {r: eng.player_name.get(roster[r], r) for r in ROLES if r in roster},
        })
    teams.sort(key=lambda x: (-int("cloud9" in x["name"].lower()), -x["elo"]))
    return {"teams": teams, "champions": [c for c, _ in eng.champ_games.most_common()]}


@app.get("/api/scouting")
def scouting(my_team_id: str, opp_team_id: str, locked: str = "", banned: str = "", picked: str = ""):
    if resolve_local_cache_path() is None:
        raise HTTPException(
            status_code=503,
            detail="Live scouting requires local GRID cache. Run: python backend/build_cache.py --data-dir /path/to/stl-hackathon-2026-grid-starter",
        )
    eng = get_full_engine()
    if my_team_id not in eng.team_name or opp_team_id not in eng.team_name:
        raise HTTPException(status_code=404, detail="Unknown team ID")
    locked_set = {x.strip() for x in locked.split(",") if x.strip()}
    banned_set = {x.strip() for x in banned.split(",") if x.strip()}
    picked_set = {x.strip() for x in picked.split(",") if x.strip()}
    return eng.get_team_scouting(
        my_team_id,
        opp_team_id,
        locked_set,
        banned_now=banned_set,
        picked_now=picked_set,
    )


@app.get("/api/presets")
def list_presets():
    if resolve_local_cache_path() is None:
        snap = _load_demo_snapshot()
        if snap is not None:
            return {"presets": snap.get("presets", TIME_MACHINE_PRESETS)}
    return {"presets": TIME_MACHINE_PRESETS}


@app.get("/api/preset/{preset_id}")
def load_preset(preset_id: str, n_rollouts: int = 5000):
    if resolve_local_cache_path() is None:
        snap = _load_demo_snapshot()
        if snap is not None:
            detail = snap.get("preset_details", {}).get(preset_id)
            if detail is not None:
                return detail
            raise HTTPException(status_code=404, detail="Preset not found in demo snapshot")
        raise HTTPException(
            status_code=503,
            detail="Local GRID cache not found. Run python backend/build_cache.py with STL_DATA_DIR.",
        )

    preset = next((p for p in TIME_MACHINE_PRESETS if p["id"] == preset_id), None)
    if not preset:
        raise HTTPException(status_code=404, detail="Preset not found")

    # Strictly causal cutoff engine trained ONLY before series date!
    eng = get_cutoff_engine(preset["date"])
    full_eng = get_full_engine()
    series = full_eng.series_by_id.get(preset["series_id"])
    if not series:
        raise HTTPException(status_code=404, detail="Series not found in local cache")

    return build_preset_payload(eng, series, preset, n_rollouts=n_rollouts)


@app.post("/api/draft/analyze")
def analyze_draft(req: DraftAnalyzeRequest):
    if resolve_local_cache_path() is None:
        raise HTTPException(
            status_code=503,
            detail="Live draft simulation requires the local GRID cache. Run: python backend/build_cache.py --data-dir /path/to/stl-hackathon-2026-grid-starter (or set STL_DATA_DIR).",
        )
    eng = get_cutoff_engine(req.cutoff_date) if req.cutoff_date else get_full_engine()
    if req.my_team_id not in eng.team_latest_roster or req.opp_team_id not in eng.team_latest_roster:
        raise HTTPException(status_code=404, detail="Roster not found for team ID")
    return eng.analyze_decision_turn(
        my_tid=req.my_team_id,
        opp_tid=req.opp_team_id,
        my_roster=eng.team_latest_roster[req.my_team_id],
        opp_roster=eng.team_latest_roster[req.opp_team_id],
        seq=req.seq,
        game_number=req.game_number,
        my_wins=req.my_wins,
        opp_wins=req.opp_wins,
        my_is_blue=req.my_is_blue,
        blue_has_first_pick=req.blue_has_first_pick,
        locked_prior=set(req.locked_prior),
        bans_now=set(req.bans_now),
        my_picks_map=req.my_picks_map,
        opp_picks_map=req.opp_picks_map,
        forced_opp_response=req.forced_opp_response,
        n_rollouts=req.n_rollouts,
        revisit_champion=req.revisit_champion,
        focus_candidate=req.focus_candidate,
    )


@app.post("/api/draft/custom")
def custom_draft(req: CustomDraftRequest):
    if resolve_local_cache_path() is None:
        raise HTTPException(
            status_code=503,
            detail="Custom live draft analysis requires local GRID cache. Run python backend/build_cache.py with STL_DATA_DIR.",
        )

    eng = get_full_engine()
    my_tid = req.my_team_id.strip()
    opp_tid = req.opp_team_id.strip()

    if my_tid == opp_tid:
        raise HTTPException(status_code=422, detail="my_team_id and opp_team_id must be different teams.")
    if my_tid not in eng.team_latest_roster:
        raise HTTPException(status_code=422, detail=f"Unknown or rosterless my_team_id: {my_tid!r}")
    if opp_tid not in eng.team_latest_roster:
        raise HTTPException(status_code=422, detail=f"Unknown or rosterless opp_team_id: {opp_tid!r}")

    my_roster = eng.team_latest_roster[my_tid]
    opp_roster = eng.team_latest_roster[opp_tid]
    if not all(r in my_roster for r in ROLES) or not all(r in opp_roster for r in ROLES):
        raise HTTPException(status_code=422, detail="Both teams must have complete 5-role rosters in local cache.")

    if req.my_wins + req.opp_wins > req.game_number - 1 or req.my_wins + req.opp_wins >= 5:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid Bo5 score {req.my_wins}-{req.opp_wins} for game_number={req.game_number}.",
        )

    valid_roles = set(ROLES)
    bad_my_roles = [r for r in req.my_picks_map if r not in valid_roles]
    bad_opp_roles = [r for r in req.opp_picks_map if r not in valid_roles]
    if bad_my_roles or bad_opp_roles:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid role keys in picks map (must be subset of {ROLES}): my={bad_my_roles}, opp={bad_opp_roles}.",
        )
    if len(req.my_picks_map) >= 5:
        raise HTTPException(
            status_code=422,
            detail="my_picks_map already has 5 picks; at least 1 open role is required for a recommendation.",
        )

    locked_clean = [c.strip() for c in req.locked_prior]
    bans_my_clean = [c.strip() for c in req.bans_my]
    bans_opp_clean = [c.strip() for c in req.bans_opp]
    my_picks_clean = {r: c.strip() for r, c in req.my_picks_map.items()}
    opp_picks_clean = {r: c.strip() for r, c in req.opp_picks_map.items()}

    seen_champs: dict[str, str] = {}
    for bucket_name, champs in (
        ("locked_prior", locked_clean),
        ("bans_my", bans_my_clean),
        ("bans_opp", bans_opp_clean),
        ("my_picks_map", list(my_picks_clean.values())),
        ("opp_picks_map", list(opp_picks_clean.values())),
    ):
        for ch in champs:
            if not ch:
                raise HTTPException(status_code=422, detail=f"Empty champion name provided in {bucket_name}.")
            if ch in seen_champs:
                raise HTTPException(
                    status_code=422,
                    detail=f"Duplicate champion '{ch}' in {seen_champs[ch]} and {bucket_name}.",
                )
            seen_champs[ch] = bucket_name

    locked_set = set(locked_clean)
    bans_now = set(bans_my_clean) | set(bans_opp_clean)
    picked_now = set(my_picks_clean.values()) | set(opp_picks_clean.values())

    analysis = eng.analyze_decision_turn(
        my_tid=my_tid,
        opp_tid=opp_tid,
        my_roster=my_roster,
        opp_roster=opp_roster,
        seq=req.seq,
        game_number=req.game_number,
        my_wins=req.my_wins,
        opp_wins=req.opp_wins,
        my_is_blue=req.my_is_blue,
        blue_has_first_pick=req.blue_has_first_pick,
        locked_prior=locked_set,
        bans_now=bans_now,
        my_picks_map=my_picks_clean,
        opp_picks_map=opp_picks_clean,
        forced_opp_response=req.forced_opp_response,
        n_rollouts=req.n_rollouts,
        revisit_champion=None,
        focus_candidate=req.focus_candidate,
    )

    scouting_data = eng.get_team_scouting(
        my_tid,
        opp_tid,
        locked_set,
        banned_now=bans_now,
        picked_now=picked_now,
        my_roster_override=my_roster,
        opp_roster_override=opp_roster,
    )

    my_name = eng.team_name.get(my_tid, my_tid)
    opp_name = eng.team_name.get(opp_tid, opp_tid)
    my_roster_names = {r: eng.player_name.get(my_roster[r], r) for r in ROLES if r in my_roster}
    opp_roster_names = {r: eng.player_name.get(opp_roster[r], r) for r in ROLES if r in opp_roster}

    return {
        "mode": "custom_live",
        "my_team": {
            "id": my_tid,
            "name": my_name,
            "abbr": _team_abbr(my_name),
            "side": "blue" if req.my_is_blue else "red",
            "elo": round(eng.team_elo[my_tid], 1),
            "roster_names": my_roster_names,
        },
        "opp_team": {
            "id": opp_tid,
            "name": opp_name,
            "abbr": _team_abbr(opp_name),
            "side": "red" if req.my_is_blue else "blue",
            "elo": round(eng.team_elo[opp_tid], 1),
            "roster_names": opp_roster_names,
        },
        "game_number": req.game_number,
        "my_wins": req.my_wins,
        "opp_wins": req.opp_wins,
        "seq": req.seq,
        "blue_has_first_pick": req.blue_has_first_pick,
        "locked_prior": sorted(locked_set),
        "bans_my": bans_my_clean,
        "bans_opp": bans_opp_clean,
        "my_picks_map": my_picks_clean,
        "opp_picks_map": opp_picks_clean,
        "analysis": analysis,
        "scouting": scouting_data,
    }


@app.get("/api/audit")
def audit():
    if resolve_local_cache_path() is None:
        snap = _load_demo_snapshot()
        if snap is not None and snap.get("audit"):
            return snap["audit"]
    return AUDIT_SUMMARY


# Mount built React frontend (if present) so single server serves both live API + UI
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
else:
    @app.get("/")
    def root_status():
        return {
            "service": "FEARLESS COMMAND API",
            "status": "ok",
            "frontend_built": False,
            "mode": "local_full_grid" if resolve_local_cache_path() is not None else "snapshot_fallback",
            "note": "Frontend bundle not built yet. Run: cd frontend && npm ci && npm run build (or start Vite dev server with npm run dev).",
            "endpoints": [
                "/api/health",
                "/api/teams",
                "/api/presets",
                "/api/preset/{preset_id}",
                "/api/scouting",
                "/api/draft/analyze",
                "/api/draft/custom",
                "/api/audit",
            ],
        }
