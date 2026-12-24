"""
Stage 0 Quantitative Audit — FEARLESS COMMAND Reproducible Evaluation Suite
Strictly zero-leakage, read-only against local lol_745_extracted.json.

Reproduces:
  1. Exact Data Reconciliation Table (1,741 official README games -> 1,602 modeled games)
  2. Strict Pre-Game Causal Role Inference Accuracy (2026 OOS: 4,400/4,400 = 100.00%)
     & 2026 Riot First Selection Rule Shift (Red First Pick: 0.0% -> 53.4%)
  3. Zero-Leakage 2026 OOS Win-Probability Ablation (n=440, 104 G3-5 Deep Fearless):
     Elo Only, Elo+Naive Draft, Elo+Player-Aware, Elo+.zst Macro,
     Pruned Combined (LR C=0.1/0.2/0.5, LightGBM, 50/50 LR+LGBM Ens), Full (All Blocks)
  4. Time-Point Separated 2026 Multi-Game Series Winner Prediction (n=134 Bo3/Bo5):
     [T0a] Pre-Series Elo Only -> [T0b] Pre-Series Elo+.zst Macro ->
     [T1] Post-G1 Draft -> [T2] Live Post-G1 Result
"""

from __future__ import annotations

import argparse
import json
import sys
import warnings
from collections import Counter, defaultdict
from math import comb
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

EVAL_DIR = Path(__file__).resolve().parent
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

from _common import StrictCausalEngine, resolve_cache_path, series_bootstrap_diff, write_optional_json

warnings.filterwarnings("ignore", category=UserWarning)

OFFICIAL_README_GAMES = 1741
WARMUP_DROP_2025 = 80
BOOT_SEED = 42


def bo_win_prob(p_single: float, need_a: int, need_b: int) -> float:
    """Exact series win probability given remaining wins needed and single-game win prob p."""
    if need_a <= 0:
        return 1.0
    if need_b <= 0:
        return 0.0
    total = 0.0
    for k in range(need_b):
        total += comb(need_a - 1 + k, k) * (p_single ** need_a) * ((1.0 - p_single) ** k)
    return float(total)


def reconcile_dataset(all_series: list[dict[str, Any]]) -> dict[str, Any]:
    """Account for every single series and game from official README (1,741) down to modeled (1,602)."""
    total_series = len(all_series)
    total_extracted_games = sum(len(s["games"]) for s in all_series)
    unfinished_before_cache = OFFICIAL_README_GAMES - total_extracted_games

    valid_series = [s for s in all_series if s["valid"] and s["games"]]
    valid_empty_series = [s for s in all_series if s["valid"] and not s["games"]]
    invalid_series = [s for s in all_series if not s["valid"]]

    multi_session_series = [s for s in all_series if s.get("session_count", 1) > 1]

    inv_s_by_yr = Counter(s["scheduled_start"][:4] for s in invalid_series)
    inv_g_by_yr = Counter()
    for s in invalid_series:
        inv_g_by_yr[s["scheduled_start"][:4]] += len(s["games"])

    val_s_by_yr = Counter(s["scheduled_start"][:4] for s in valid_series)
    val_g_by_yr = Counter()
    excl_teams_by_yr = Counter()
    excl_players_by_yr = Counter()
    excl_details = []
    good_g_by_yr = Counter()
    good_s_by_yr = defaultdict(set)
    test_gnum_counts = Counter()

    for s in valid_series:
        yr = s["scheduled_start"][:4]
        for g in s["games"]:
            val_g_by_yr[yr] += 1
            bad_teams = len(g["teams"]) != 2
            bad_players = (not bad_teams) and any(len(t["players"]) != 5 for t in g["teams"])
            if bad_teams:
                excl_teams_by_yr[yr] += 1
                excl_details.append((s["series_id"], yr, g["game_number"], f"teams={len(g['teams'])}"))
            elif bad_players:
                excl_players_by_yr[yr] += 1
                pc = [len(t["players"]) for t in g["teams"]]
                excl_details.append((s["series_id"], yr, g["game_number"], f"players={pc}"))
            else:
                good_g_by_yr[yr] += 1
                good_s_by_yr[yr].add(s["series_id"])
                if yr == "2026":
                    test_gnum_counts[g["game_number"]] += 1

    train_final = good_g_by_yr["2025"] - WARMUP_DROP_2025
    test_final = good_g_by_yr["2026"]
    total_final = train_final + test_final
    deep_2026 = sum(cnt for gn, cnt in test_gnum_counts.items() if gn >= 3)

    return {
        "official_readme_games": OFFICIAL_README_GAMES,
        "unfinished_or_alt_session": unfinished_before_cache,
        "total_series": total_series,
        "total_extracted_games": total_extracted_games,
        "multi_session_series": [(s["series_id"], s["scheduled_start"][:4], s["session_count"]) for s in multi_session_series],
        "invalid_series_total": len(invalid_series),
        "invalid_series_by_yr": dict(inv_s_by_yr),
        "invalid_games_total": sum(inv_g_by_yr.values()),
        "invalid_games_by_yr": dict(inv_g_by_yr),
        "valid_empty_series": len(valid_empty_series),
        "valid_series_total": len(valid_series),
        "valid_series_by_yr": dict(val_s_by_yr),
        "valid_games_total": sum(val_g_by_yr.values()),
        "valid_games_by_yr": dict(val_g_by_yr),
        "excl_teams_by_yr": dict(excl_teams_by_yr),
        "excl_players_by_yr": dict(excl_players_by_yr),
        "excl_total": sum(excl_teams_by_yr.values()) + sum(excl_players_by_yr.values()),
        "excl_details": excl_details,
        "complete_valid_by_yr": dict(good_g_by_yr),
        "complete_valid_total": sum(good_g_by_yr.values()),
        "complete_valid_series_by_yr": {k: len(v) for k, v in good_s_by_yr.items()},
        "warmup_drop_2025": WARMUP_DROP_2025,
        "train_final": train_final,
        "test_final": test_final,
        "total_final": total_final,
        "test_gnum_counts": dict(sorted(test_gnum_counts.items())),
        "deep_2026": deep_2026,
    }


def build_causal_records(
    all_series: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Run exact StrictCausalEngine pass chronologically over all valid series."""
    valid = [s for s in all_series if s["valid"] and s["games"]]
    valid.sort(key=lambda s: s["scheduled_start"])

    eng = StrictCausalEngine()
    train_recs, test_recs = [], []
    first_pick_stats: dict[str, Counter] = defaultdict(Counter)
    first_pick_wr: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    pregame_role_correct = 0
    pregame_role_total = 0

    for s in valid:
        yr = s["scheduled_start"][:4]
        locked: set[str] = set()
        for g in sorted(s["games"], key=lambda x: x["game_number"]):
            if len(g["teams"]) != 2 or any(len(t["players"]) != 5 for t in g["teams"]):
                continue
            blue = next((t for t in g["teams"] if t["side"] == "blue"), g["teams"][0])
            red = next((t for t in g["teams"] if t["side"] == "red"), g["teams"][1])

            picks = [da for da in g["draft"] if da["type"] == "pick"]
            if picks:
                fp_tid = picks[0]["team_id"]
                blue_fp = 1 if fp_tid == blue["team_id"] else 0
                first_pick_stats[yr]["blue_first_pick" if blue_fp else "red_first_pick"] += 1
                fp_won = 1 if ((blue_fp == 1 and blue["won"]) or (blue_fp == 0 and red["won"])) else 0
                first_pick_wr[f"{yr}_first_pick"][0] += fp_won
                first_pick_wr[f"{yr}_first_pick"][1] += 1
                first_pick_wr[f"{yr}_blue_side"][0] += 1 if blue["won"] else 0
                first_pick_wr[f"{yr}_blue_side"][1] += 1
            else:
                blue_fp = 1

            # 1. Strictly pre-game role inference & feature extraction
            b_pre = eng.infer_roles_pregame(blue["players"])
            r_pre = eng.infer_roles_pregame(red["players"])
            blocks = eng.extract_blocks_pregame(blue, red, b_pre, r_pre, g["game_number"], locked, blue_fp)

            rec = {
                "series_id": s["series_id"],
                "format": s["format"],
                "game_number": g["game_number"],
                "year": yr,
                "y": 1 if blue["won"] else 0,
                "blue_team": blue["team_id"],
                "red_team": red["team_id"],
                "blue_elo": eng.team_elo[blue["team_id"]],
                "red_elo": eng.team_elo[red["team_id"]],
                "blocks": blocks,
            }
            if yr == "2025":
                train_recs.append(rec)
            elif yr == "2026":
                test_recs.append(rec)

            # 2. Strictly post-game role recovery & state update
            b_post = eng.recover_roles_postgame(blue["players"])
            r_post = eng.recover_roles_postgame(red["players"])
            if yr == "2026":
                pregame_role_correct += sum(a == b for a, b in zip(b_pre, b_post)) + sum(
                    a == b for a, b in zip(r_pre, r_post)
                )
                pregame_role_total += 10

            eng.update_after_game(blue, red, b_post, r_post, g["duration_sec"])
            for t in (blue, red):
                for p in t["players"]:
                    locked.add(p["champion"])

    aux = {
        "pregame_role_correct_2026": pregame_role_correct,
        "pregame_role_total_2026": pregame_role_total,
        "first_pick_stats": {k: dict(v) for k, v in first_pick_stats.items()},
        "first_pick_wr": {k: list(v) for k, v in first_pick_wr.items()},
    }
    return train_recs, test_recs, aux


def get_matrix(recs: list[dict[str, Any]], block_names: list[str]) -> np.ndarray:
    return np.array([sum((r["blocks"][b] for b in block_names), []) for r in recs], dtype=np.float64)


def fit_lr(X_tr: np.ndarray, y_tr: np.ndarray, C: float = 0.2):
    sc = StandardScaler()
    clf = LogisticRegression(C=C, max_iter=1000)
    clf.fit(sc.fit_transform(X_tr), y_tr)
    return sc, clf


def select_lgbm_params_on_2025_cv(
    X_tr: np.ndarray, y_tr: np.ndarray, groups_tr: list[str]
) -> tuple[dict[str, Any], list[tuple]]:
    """Strictly 2025-only 5-fold series-grouped CV to choose regularized LightGBM hyperparameters."""
    candidates = [
        {
            "name": "shallow_strong_reg",
            "n_estimators": 80,
            "learning_rate": 0.03,
            "max_depth": 2,
            "num_leaves": 4,
            "min_child_samples": 40,
            "subsample": 0.8,
            "subsample_freq": 1,
            "colsample_bytree": 0.8,
            "reg_alpha": 2.0,
            "reg_lambda": 10.0,
        },
        {
            "name": "d3_reg",
            "n_estimators": 100,
            "learning_rate": 0.03,
            "max_depth": 3,
            "num_leaves": 7,
            "min_child_samples": 35,
            "subsample": 0.8,
            "subsample_freq": 1,
            "colsample_bytree": 0.8,
            "reg_alpha": 1.0,
            "reg_lambda": 5.0,
        },
        {
            "name": "d3_slow",
            "n_estimators": 150,
            "learning_rate": 0.02,
            "max_depth": 3,
            "num_leaves": 6,
            "min_child_samples": 40,
            "subsample": 0.8,
            "subsample_freq": 1,
            "colsample_bytree": 0.8,
            "reg_alpha": 2.0,
            "reg_lambda": 8.0,
        },
        {
            "name": "d2_slow",
            "n_estimators": 120,
            "learning_rate": 0.025,
            "max_depth": 2,
            "num_leaves": 4,
            "min_child_samples": 35,
            "subsample": 0.8,
            "subsample_freq": 1,
            "colsample_bytree": 0.8,
            "reg_alpha": 1.5,
            "reg_lambda": 8.0,
        },
    ]
    gkf = GroupKFold(n_splits=5)
    cv_results = []
    best_ll = 1e9
    best_cfg = candidates[0]
    for cfg in candidates:
        oof = np.zeros(len(y_tr), dtype=np.float64)
        params = {k: v for k, v in cfg.items() if k != "name"}
        for tr_i, va_i in gkf.split(X_tr, y_tr, groups=groups_tr):
            model = lgb.LGBMClassifier(**params, random_state=42, verbosity=-1, n_jobs=1)
            model.fit(X_tr[tr_i], y_tr[tr_i])
            oof[va_i] = model.predict_proba(X_tr[va_i])[:, 1]
        auc = roc_auc_score(y_tr, oof)
        ll = log_loss(y_tr, oof)
        brier = brier_score_loss(y_tr, oof)
        cv_results.append((cfg["name"], auc, ll, brier, params))
        if ll < best_ll:
            best_ll = ll
            best_cfg = cfg
    return best_cfg, cv_results


def eval_2025_cv_models(X_tr: np.ndarray, y_tr: np.ndarray, groups_tr: list[str], lgb_params: dict[str, Any]) -> dict[str, Any]:
    """2025 5-fold GroupKFold OOF for LR(0.1, 0.2, 0.5), LGBM, and LR+LGBM ensembles."""
    gkf = GroupKFold(n_splits=5)
    oofs = {k: np.zeros(len(y_tr), dtype=np.float64) for k in ("LR_0.1", "LR_0.2", "LR_0.5", "LGBM")}
    for tr_i, va_i in gkf.split(X_tr, y_tr, groups=groups_tr):
        for c_val, key in ((0.1, "LR_0.1"), (0.2, "LR_0.2"), (0.5, "LR_0.5")):
            sc, clf = fit_lr(X_tr[tr_i], y_tr[tr_i], C=c_val)
            oofs[key][va_i] = clf.predict_proba(sc.transform(X_tr[va_i]))[:, 1]
        m = lgb.LGBMClassifier(**lgb_params, random_state=42, verbosity=-1, n_jobs=1)
        m.fit(X_tr[tr_i], y_tr[tr_i])
        oofs["LGBM"][va_i] = m.predict_proba(X_tr[va_i])[:, 1]

    cv_summary = {}
    print("\n=== 2025 TRAIN 5-FOLD SERIES-GROUPED CV (ZERO 2026 EXPOSURE) ===")
    for key in ("LR_0.1", "LR_0.2", "LR_0.5", "LGBM"):
        p = oofs[key]
        auc, ll, br = float(roc_auc_score(y_tr, p)), float(log_loss(y_tr, p)), float(brier_score_loss(y_tr, p))
        cv_summary[key] = {"auc": round(auc, 4), "logloss": round(ll, 4), "brier": round(br, 4)}
        print(f"  {key:18s} | CV AUC={auc:.4f} | CV LogL={ll:.4f} | CV Brier={br:.4f}")
    for w_lr in (0.5, 0.6, 0.7):
        p_ens = w_lr * oofs["LR_0.2"] + (1.0 - w_lr) * oofs["LGBM"]
        auc, ll, br = float(roc_auc_score(y_tr, p_ens)), float(log_loss(y_tr, p_ens)), float(brier_score_loss(y_tr, p_ens))
        label = f"Ens({w_lr:.1f}LR+{1-w_lr:.1f}LGB)"
        cv_summary[label] = {"auc": round(auc, 4), "logloss": round(ll, 4), "brier": round(br, 4)}
        print(f"  {label:18s} | CV AUC={auc:.4f} | CV LogL={ll:.4f} | CV Brier={br:.4f}")
    return cv_summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 0 Reproducible Quantitative Audit (1,741 -> 1,602, Win-Prob Ablation, Series T0..T2)")
    parser.add_argument("--cache", type=str, default=None, help="Path to lol_745_extracted.json")
    parser.add_argument("--n-boot", type=int, default=2000, help="Series-clustered bootstrap resamples (default: 2000)")
    parser.add_argument("--out-json", type=str, default=None, help="Optional path to save structured JSON summary")
    args = parser.parse_args()

    cache_path = resolve_cache_path(args.cache)
    n_boot = args.n_boot
    all_series = json.loads(cache_path.read_text(encoding="utf-8"))

    # =========================================================================
    # TASK 1: EXACT DATA RECONCILIATION TABLE
    # =========================================================================
    rec_info = reconcile_dataset(all_series)
    print("=" * 110)
    print("TASK 1: EXACT DATA RECONCILIATION TABLE (1,741 Official README Games -> 1,602 Modeled Games)")
    print("=" * 110)
    print(f"Cache source                                           : {cache_path}")
    print(f"Official README raw games (745 LoL series)             : {rec_info['official_readme_games']}")
    print(
        f"  - Excluded at extraction (unfinished / alt session)  : -{rec_info['unfinished_or_alt_session']}  "
        f"(multi-session series: {rec_info['multi_session_series']})"
    )
    print(
        f"Extracted finished games in lol_745_extracted.json     : {rec_info['total_extracted_games']} "
        f"(across {rec_info['total_series']} series)"
    )
    print(
        f"  - Excluded valid:false series ({rec_info['invalid_series_total']} series: "
        f"2025={rec_info['invalid_series_by_yr'].get('2025',0)}, 2026={rec_info['invalid_series_by_yr'].get('2026',0)}) : "
        f"-{rec_info['invalid_games_total']} games "
        f"(2025={rec_info['invalid_games_by_yr'].get('2025',0)}, 2026={rec_info['invalid_games_by_yr'].get('2026',0)})"
    )
    print(
        f"Finished games inside valid series ({rec_info['valid_series_total']} series: "
        f"2025={rec_info['valid_series_by_yr'].get('2025',0)}, 2026={rec_info['valid_series_by_yr'].get('2026',0)}) : "
        f"{rec_info['valid_games_total']} games "
        f"(2025={rec_info['valid_games_by_yr'].get('2025',0)}, 2026={rec_info['valid_games_by_yr'].get('2026',0)})"
    )
    print(f"  - Valid series with 0 finished games                 : {rec_info['valid_empty_series']}")
    print(
        f"  - Excluded len(teams) != 2                           : -{sum(rec_info['excl_teams_by_yr'].values())} "
        f"(2025={rec_info['excl_teams_by_yr'].get('2025',0)}, 2026={rec_info['excl_teams_by_yr'].get('2026',0)})"
    )
    print(
        f"  - Excluded len(players) != 5                         : -{sum(rec_info['excl_players_by_yr'].values())} "
        f"(2025={rec_info['excl_players_by_yr'].get('2025',0)}, 2026={rec_info['excl_players_by_yr'].get('2026',0)})"
    )
    print(
        f"Complete valid 5v5 games                               : {rec_info['complete_valid_total']} "
        f"(2025={rec_info['complete_valid_by_yr'].get('2025',0)} across {rec_info['complete_valid_series_by_yr'].get('2025',0)} series, "
        f"2026={rec_info['complete_valid_by_yr'].get('2026',0)} across {rec_info['complete_valid_series_by_yr'].get('2026',0)} series)"
    )
    print(
        f"  - Excluded 2025 early warm-up (train_recs[:80])      : -{rec_info['warmup_drop_2025']} "
        f"(used strictly to warm causal priors)"
    )
    print(
        f"FINAL MODELED GAMES                                    : {rec_info['total_final']} "
        f"(2025 Train={rec_info['train_final']}, 2026 OOS Test={rec_info['test_final']})"
    )
    print(
        f"2026 Test by Game Number                               : {rec_info['test_gnum_counts']} | "
        f"Deep Fearless G3-5 = {rec_info['deep_2026']}"
    )

    # =========================================================================
    # CAUSAL FEATURE EXTRACTION + ROLE ACCURACY & FIRST SELECTION AUDIT
    # =========================================================================
    train_recs, test_recs, aux = build_causal_records(all_series)
    assert len(train_recs) == rec_info["complete_valid_by_yr"]["2025"]
    assert len(test_recs) == rec_info["complete_valid_by_yr"]["2026"]

    role_ok = aux["pregame_role_correct_2026"]
    role_tot = aux["pregame_role_total_2026"]
    print("\n=== PRE-GAME CAUSAL ROLE INFERENCE & 2026 FIRST SELECTION AUDIT ===")
    print(f"  2026 Pre-Game Causal Role Accuracy: {role_ok}/{role_tot} ({100.0 * role_ok / max(1, role_tot):.2f}%)")
    first_selection_summary = {}
    for yr in ("2025", "2026"):
        c = aux["first_pick_stats"].get(yr, {})
        bfp = c.get("blue_first_pick", 0)
        rfp = c.get("red_first_pick", 0)
        tot = bfp + rfp
        w_fp, n_fp = aux["first_pick_wr"].get(f"{yr}_first_pick", [0, 0])
        w_bs, n_bs = aux["first_pick_wr"].get(f"{yr}_blue_side", [0, 0])
        red_fp_pct = 100.0 * rfp / max(1, tot)
        fp_wr_pct = 100.0 * w_fp / max(1, n_fp)
        bs_wr_pct = 100.0 * w_bs / max(1, n_bs)
        first_selection_summary[yr] = {
            "blue_first_pick": bfp,
            "red_first_pick": rfp,
            "red_first_pick_pct": round(red_fp_pct, 1),
            "first_pick_wr_pct": round(fp_wr_pct, 1),
            "blue_side_wr_pct": round(bs_wr_pct, 1),
        }
        print(
            f"  {yr}: Blue=FirstPick {bfp}/{tot} ({100.0 * bfp / max(1, tot):.1f}%) | "
            f"Red=FirstPick {rfp}/{tot} ({red_fp_pct:.1f}%) | "
            f"First-Pick WR: {fp_wr_pct:.1f}% | Blue-Side WR: {bs_wr_pct:.1f}%"
        )

    tr = train_recs[WARMUP_DROP_2025:]
    te = test_recs
    y_tr = np.array([r["y"] for r in tr], dtype=np.int64)
    y_te = np.array([r["y"] for r in te], dtype=np.int64)
    sids_tr = [r["series_id"] for r in tr]
    sids_te = [r["series_id"] for r in te]
    deep_idx = np.array([i for i, r in enumerate(te) if r["game_number"] >= 3], dtype=np.int64)
    sids_deep = [sids_te[i] for i in deep_idx]

    assert len(tr) == 1162 and len(te) == 440 and len(tr) + len(te) == 1602

    # =========================================================================
    # TASK 2: ZERO-LEAKAGE EVALUATION OF PRUNED COMBINED MODEL
    # =========================================================================
    pruned_blocks = ["elo", "player", "macro"]
    X_tr_pruned = get_matrix(tr, pruned_blocks)
    X_te_pruned = get_matrix(te, pruned_blocks)

    best_lgb_cfg, lgb_cv_res = select_lgbm_params_on_2025_cv(X_tr_pruned, y_tr, sids_tr)
    best_lgb_params = {k: v for k, v in best_lgb_cfg.items() if k != "name"}
    print("\n=== 2025-ONLY CV LIGHTGBM HYPERPARAMETER SELECTION ===")
    for name, auc, ll, br, _ in lgb_cv_res:
        mark = " <-- SELECTED" if name == best_lgb_cfg["name"] else ""
        print(f"  {name:20s} | CV AUC={auc:.4f} | CV LogL={ll:.4f} | CV Brier={br:.4f}{mark}")

    cv_summary = eval_2025_cv_models(X_tr_pruned, y_tr, sids_tr, best_lgb_params)

    models_preds: dict[str, np.ndarray] = {}
    fitted_artifacts: dict[str, Any] = {}

    # 1. Elo Only (LR, C=0.2)
    sc_elo, clf_elo = fit_lr(get_matrix(tr, ["elo"]), y_tr, C=0.2)
    p_elo = clf_elo.predict_proba(sc_elo.transform(get_matrix(te, ["elo"])))[:, 1]
    models_preds["Elo Only (LR C=0.2)"] = p_elo
    fitted_artifacts["elo"] = (sc_elo, clf_elo)

    # 2. Elo + Naive Draft (WR+Syn+Lane) (LR, C=0.2)
    sc_ed, clf_ed = fit_lr(get_matrix(tr, ["elo", "draft"]), y_tr, C=0.2)
    models_preds["Elo + Naive Draft (LR C=0.2)"] = clf_ed.predict_proba(
        sc_ed.transform(get_matrix(te, ["elo", "draft"]))
    )[:, 1]

    # 3. Elo + Player-Aware (LR, C=0.2)
    sc_ep, clf_ep = fit_lr(get_matrix(tr, ["elo", "player"]), y_tr, C=0.2)
    models_preds["Elo + Player-Aware (LR C=0.2)"] = clf_ep.predict_proba(
        sc_ep.transform(get_matrix(te, ["elo", "player"]))
    )[:, 1]

    # 4. Elo + .zst Macro (LR, C=0.2)
    sc_em, clf_em = fit_lr(get_matrix(tr, ["elo", "macro"]), y_tr, C=0.2)
    models_preds["Elo + .zst Macro (LR C=0.2)"] = clf_em.predict_proba(
        sc_em.transform(get_matrix(te, ["elo", "macro"]))
    )[:, 1]
    fitted_artifacts["elo_macro"] = (sc_em, clf_em)

    # 5. Pruned Combined: Elo + Player-Aware + .zst Macro (LR C=0.1, 0.2, 0.5)
    for c_val in (0.1, 0.2, 0.5):
        sc_p, clf_p = fit_lr(X_tr_pruned, y_tr, C=c_val)
        p_pr = clf_p.predict_proba(sc_p.transform(X_te_pruned))[:, 1]
        models_preds[f"Pruned Combined (LR C={c_val})"] = p_pr
        fitted_artifacts[f"pruned_lr_{c_val}"] = (sc_p, clf_p)

    # 6. Pruned Combined (LightGBM - selected strictly via 2025 CV)
    lgb_model = lgb.LGBMClassifier(**best_lgb_params, random_state=42, verbosity=-1, n_jobs=1)
    lgb_model.fit(X_tr_pruned, y_tr)
    p_lgb = lgb_model.predict_proba(X_te_pruned)[:, 1]
    models_preds[f"Pruned Combined (LightGBM: {best_lgb_cfg['name']})"] = p_lgb

    # 7. Pruned Combined (LR C=0.2 + LightGBM 50/50 Ensemble)
    p_ens = 0.5 * models_preds["Pruned Combined (LR C=0.2)"] + 0.5 * p_lgb
    models_preds["Pruned Combined (50/50 LR+LGBM Ens)"] = p_ens

    # 8. Full (All Blocks incl. naive Draft & 8D) (LR C=0.2)
    full_blocks = ["elo", "first", "draft", "player", "struct", "macro"]
    sc_full, clf_full = fit_lr(get_matrix(tr, full_blocks), y_tr, C=0.2)
    models_preds["Full (All Blocks, LR C=0.2)"] = clf_full.predict_proba(
        sc_full.transform(get_matrix(te, full_blocks))
    )[:, 1]

    print("\n" + "=" * 155)
    print(
        f"TASK 2: STRICT ZERO-LEAKAGE 2026 OOS EVALUATION "
        f"(2025 Train n={len(tr)} -> 2026 Test n={len(te)}, G3-5 n={len(deep_idx)}, {n_boot} Series-Clustered Bootstraps)"
    )
    print("=" * 155)
    hdr = (
        f"{'Model':42s} | {'AUC':6s} | {'dAUC (pt) [95% Boot CI]':27s} | {'Acc (Hits/N)':16s} | "
        f"{'LogLoss':7s} | {'Brier':6s} | {'G3-5 AUC':8s} | {'G3-5 dAUC (pt) [95% CI]':27s}"
    )
    print(hdr)
    print("-" * len(hdr))

    auc_elo_all = float(roc_auc_score(y_te, p_elo))
    auc_elo_deep = float(roc_auc_score(y_te[deep_idx], p_elo[deep_idx]))
    ablation_rows = []

    for name, p in models_preds.items():
        auc = float(roc_auc_score(y_te, p))
        hits = int(np.sum((p >= 0.5).astype(int) == y_te))
        acc = 100.0 * hits / len(y_te)
        ll = float(log_loss(y_te, p))
        brier = float(brier_score_loss(y_te, p))
        auc_d = float(roc_auc_score(y_te[deep_idx], p[deep_idx]))
        if name.startswith("Elo Only"):
            pt_d, lo, hi = 0.0, 0.0, 0.0
            pt_dd, lod, hid = 0.0, 0.0, 0.0
            da_s = "          (baseline)       "
            dad_s = "          (baseline)       "
        else:
            pt_d = auc - auc_elo_all
            _, lo, hi = series_bootstrap_diff(y_te, p, p_elo, sids_te, "auc", n_boot=n_boot, seed=BOOT_SEED)
            pt_dd = auc_d - auc_elo_deep
            _, lod, hid = series_bootstrap_diff(
                y_te[deep_idx], p[deep_idx], p_elo[deep_idx], sids_deep, "auc", n_boot=n_boot, seed=BOOT_SEED
            )
            da_s = f"{pt_d:+.4f} [{lo:+.4f}, {hi:+.4f}]"
            dad_s = f"{pt_dd:+.4f} [{lod:+.4f}, {hid:+.4f}]"
        print(
            f"{name:42s} | {auc:.4f} | {da_s:27s} | {acc:5.2f}% ({hits:3d}/{len(y_te)}) | "
            f"{ll:7.4f} | {brier:.4f} | {auc_d:8.4f} | {dad_s:27s}"
        )
        ablation_rows.append(
            {
                "model": name,
                "auc": round(auc, 4),
                "delta_auc": round(pt_d, 4),
                "ci95": [round(lo, 4), round(hi, 4)],
                "acc": round(acc, 2),
                "hits": f"{hits}/{len(y_te)}",
                "logloss": round(ll, 4),
                "brier": round(brier, 4),
                "g35_auc": round(auc_d, 4),
                "g35_delta": round(pt_dd, 4),
                "g35_ci95": [round(lod, 4), round(hid, 4)],
            }
        )

    print(f"\n--- Additional 2026 OOS Diagnostics vs Elo Only ({n_boot} Series-Clustered Bootstraps) ---")
    ll_elo = float(log_loss(y_te, p_elo))
    for key in (
        "Pruned Combined (LR C=0.1)",
        "Pruned Combined (LR C=0.2)",
        "Pruned Combined (LR C=0.5)",
        f"Pruned Combined (LightGBM: {best_lgb_cfg['name']})",
        "Pruned Combined (50/50 LR+LGBM Ens)",
        "Full (All Blocks, LR C=0.2)",
    ):
        p = models_preds[key]
        pt_ll = float(log_loss(y_te, p)) - ll_elo
        _, lo_ll, hi_ll = series_bootstrap_diff(y_te, p, p_elo, sids_te, "logloss", n_boot=n_boot, seed=BOOT_SEED)
        m_a, lo_a, hi_a = series_bootstrap_diff(y_te, p, p_elo, sids_te, "auc", n_boot=n_boot, seed=BOOT_SEED)
        print(
            f"  {key:44s} | boot_mean dAUC={m_a:+.4f} [{lo_a:+.4f}, {hi_a:+.4f}] | "
            f"dLogLoss={pt_ll:+.4f} [{lo_ll:+.4f}, {hi_ll:+.4f}]"
        )

    # =========================================================================
    # TASK 3: TIME-POINT SEPARATED 2026 MULTI-GAME SERIES WINNER PREDICTION
    # =========================================================================
    print("\n" + "=" * 115)
    print("TASK 3: TIME-POINT SEPARATED 2026 MULTI-GAME SERIES WINNER PREDICTION (Bo3/Bo5, ZERO FUTURE DRAFTS)")
    print("=" * 115)

    sc_em, clf_em = fitted_artifacts["elo_macro"]
    p_pruned_02 = models_preds["Pruned Combined (LR C=0.2)"]
    p_pruned_01 = models_preds["Pruned Combined (LR C=0.1)"]
    p_pruned_ens = models_preds["Pruned Combined (50/50 LR+LGBM Ens)"]

    def predict_elo_macro_neutral(r0: dict[str, Any]) -> float:
        x_ab = np.array(r0["blocks"]["elo"] + r0["blocks"]["macro"], dtype=np.float64).reshape(1, -1)
        x_ba = -x_ab
        p_a_blue = float(clf_em.predict_proba(sc_em.transform(x_ab))[0, 1])
        p_b_blue = float(clf_em.predict_proba(sc_em.transform(x_ba))[0, 1])
        return 0.5 * (p_a_blue + (1.0 - p_b_blue))

    by_s = defaultdict(list)
    for idx, r in enumerate(te):
        by_s[r["series_id"]].append((r, p_pruned_02[idx], p_pruned_01[idx], p_pruned_ens[idx]))

    y_series = []
    sids_series = []
    formats_series: Counter = Counter()
    preds_series: dict[str, list[float]] = defaultdict(list)

    for sid, items in by_s.items():
        if len(items) < 2:
            continue
        items.sort(key=lambda x: x[0]["game_number"])
        r0, p_g1_lr02, p_g1_lr01, p_g1_ens = items[0]
        t_ref = r0["blue_team"]
        wins_needed = 3 if ("5" in r0["format"] or len(items) >= 4) else 2
        ref_w, opp_w = 0, 0
        for r, _, _, _ in items:
            if r["blue_team"] == t_ref:
                ref_w += r["y"]
                opp_w += 1 - r["y"]
            else:
                ref_w += 1 - r["y"]
                opp_w += r["y"]
        if ref_w == opp_w:
            continue

        actual = 1 if ref_w > opp_w else 0
        y_series.append(actual)
        sids_series.append(sid)
        formats_series["Bo5" if wins_needed == 3 else "Bo3"] += 1

        p_t0a_single = 1.0 / (1.0 + 10.0 ** ((r0["red_elo"] - r0["blue_elo"]) / 400.0))
        p_t0a = bo_win_prob(p_t0a_single, wins_needed, wins_needed)

        p_t0b_single = predict_elo_macro_neutral(r0)
        p_t0b = bo_win_prob(p_t0b_single, wins_needed, wins_needed)

        p_t1_lr02 = (
            p_g1_lr02 * bo_win_prob(p_t0b_single, wins_needed - 1, wins_needed)
            + (1.0 - p_g1_lr02) * bo_win_prob(p_t0b_single, wins_needed, wins_needed - 1)
        )
        p_t1_lr01 = (
            p_g1_lr01 * bo_win_prob(p_t0b_single, wins_needed - 1, wins_needed)
            + (1.0 - p_g1_lr01) * bo_win_prob(p_t0b_single, wins_needed, wins_needed - 1)
        )
        p_t1_ens = (
            p_g1_ens * bo_win_prob(p_t0b_single, wins_needed - 1, wins_needed)
            + (1.0 - p_g1_ens) * bo_win_prob(p_t0b_single, wins_needed, wins_needed - 1)
        )

        g1_ref_won = r0["y"]
        p_t2 = bo_win_prob(p_t0b_single, wins_needed - g1_ref_won, wins_needed - (1 - g1_ref_won))
        p_t2_elo = bo_win_prob(p_t0a_single, wins_needed - g1_ref_won, wins_needed - (1 - g1_ref_won))

        preds_series["[T0a] Pre-Series Elo Only"].append(p_t0a)
        preds_series["[T0b] Pre-Series Elo + .zst Macro"].append(p_t0b)
        preds_series["[T1]  Post-G1 Draft (Pruned LR C=0.2 + T0b rem.)"].append(p_t1_lr02)
        preds_series["[T1*] Post-G1 Draft (Pruned LR C=0.1 + T0b rem.)"].append(p_t1_lr01)
        preds_series["[T1*] Post-G1 Draft (Pruned Ens + T0b rem.)"].append(p_t1_ens)
        preds_series["[T2]  Live Post-G1 Result (G1 Score + T0b rem.)"].append(p_t2)
        preds_series["[T2*] Live Post-G1 Result (G1 Score + T0a Elo rem.)"].append(p_t2_elo)

    y_s = np.array(y_series, dtype=np.int64)
    n_s = len(y_s)
    print(f"Evaluated 2026 Multi-Game Series: n={n_s} ({dict(formats_series)})")
    p_t0a_arr = np.array(preds_series["[T0a] Pre-Series Elo Only"], dtype=np.float64)

    shdr = f"{'Time-Point Model':52s} | {'Acc (Hits/N)':16s} | {'AUC':6s} | {'dAUC vs T0a [95% CI]':27s} | {'LogLoss':7s} | {'Brier':6s}"
    print(shdr)
    print("-" * len(shdr))
    auc_t0a = float(roc_auc_score(y_s, p_t0a_arr))
    series_rows = []
    for name, plist in preds_series.items():
        pa = np.array(plist, dtype=np.float64)
        hits = int(np.sum((pa >= 0.5).astype(int) == y_s))
        acc = 100.0 * hits / n_s
        auc = float(roc_auc_score(y_s, pa))
        ll = float(log_loss(y_s, pa))
        br = float(brier_score_loss(y_s, pa))
        if name.startswith("[T0a]"):
            da_s = "          (baseline)       "
        else:
            pt_d = auc - auc_t0a
            _, lo, hi = series_bootstrap_diff(y_s, pa, p_t0a_arr, sids_series, "auc", n_boot=n_boot, seed=BOOT_SEED)
            da_s = f"{pt_d:+.4f} [{lo:+.4f}, {hi:+.4f}]"
        print(f"{name:52s} | {acc:5.2f}% ({hits:3d}/{n_s}) | {auc:.4f} | {da_s:27s} | {ll:7.4f} | {br:.4f}")
        series_rows.append(
            {
                "point": name,
                "acc": round(acc, 2),
                "hits": f"{hits}/{n_s}",
                "auc": round(auc, 4),
                "logloss": round(ll, 4),
                "brier": round(br, 4),
            }
        )

    write_optional_json(
        args.out_json,
        {
            "reconciliation": rec_info,
            "pregame_role_accuracy_2026": {
                "correct": role_ok,
                "total": role_tot,
                "pct": round(100.0 * role_ok / max(1, role_tot), 2),
            },
            "first_selection": first_selection_summary,
            "cv_2025": cv_summary,
            "win_prob_ablation": ablation_rows,
            "series_timepoints": series_rows,
        },
    )


if __name__ == "__main__":
    main()
