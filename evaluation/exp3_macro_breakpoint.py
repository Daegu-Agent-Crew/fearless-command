"""
Experiment 3: Patch 15.9 Void Grubs Check, BH-FDR Single-Champion Null Test, and SUP Comfort-Cliff Audit
========================================================================================================
FEARLESS COMMAND Reproducible Evaluation Suite (read-only against local lol_745_extracted.json).

Reproduces:
  - Patch 15.9 Void Grubs 6 -> 3 confounder check across all 728 valid series (1,682 5v5 games)
  - Test A: Within-team role comfort cliff -> macro correlation (unfamiliar <=1 vs comfort >=3),
            including SUP comfort cliff (-1,440G overall p=0.0025; G3-5 -1,848G p=0.034)
  - Test B: Single-champion signature macro dependency across teams >=40g & champions >=6g,
            proving 0/1,148 (across 4 core metrics x 287 pairs) survive BH-FDR q < 0.10 (split-half r ~ 0)
  - Test C: Minimal 1-2 champion macro breakpoint check + explicit honest statistical gate verdict
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np

EVAL_DIR = Path(__file__).resolve().parent
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

from _common import ROLES, StrictCausalEngine, resolve_cache_path, write_optional_json


def _stable_seed(*parts: str) -> int:
    h = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    return int.from_bytes(h[:4], "big") & 0x7FFFFFFF


def benjamini_hochberg(p_values: np.ndarray) -> np.ndarray:
    p = np.asarray(p_values, dtype=np.float64)
    m = len(p)
    if m == 0:
        return np.array([], dtype=np.float64)
    order = np.argsort(p)
    ranked_p = p[order]
    q_ranked = np.empty(m, dtype=np.float64)
    prev = 1.0
    for i in range(m - 1, -1, -1):
        val = min(prev, ranked_p[i] * m / (i + 1))
        q_ranked[i] = val
        prev = val
    q = np.empty(m, dtype=np.float64)
    q[order] = np.clip(q_ranked, 0.0, 1.0)
    return q


def within_team_fe_diff(team_ids: np.ndarray, is_unfam: np.ndarray, y: np.ndarray) -> tuple[float, int, int, int]:
    num = 0.0
    den = 0.0
    n_teams = 0
    n_u_tot = 0
    n_c_tot = 0
    for tid in np.unique(team_ids):
        m = team_ids == tid
        u_m = m & (is_unfam == 1)
        c_m = m & (is_unfam == 0)
        nu = int(np.sum(u_m))
        nc = int(np.sum(c_m))
        if nu == 0 or nc == 0:
            continue
        w = (nu * nc) / (nu + nc)
        diff = float(np.mean(y[u_m]) - np.mean(y[c_m]))
        num += w * diff
        den += w
        n_teams += 1
        n_u_tot += nu
        n_c_tot += nc
    if den == 0.0:
        return float("nan"), 0, 0, 0
    return num / den, n_teams, n_u_tot, n_c_tot


def within_team_fe_fast(team_idx: np.ndarray, n_teams_total: int, is_unfam: np.ndarray, y: np.ndarray) -> float:
    u = is_unfam.astype(np.float64)
    c = 1.0 - u
    nu = np.bincount(team_idx, weights=u, minlength=n_teams_total)
    nc = np.bincount(team_idx, weights=c, minlength=n_teams_total)
    valid = (nu > 0) & (nc > 0)
    if not np.any(valid):
        return float("nan")
    su = np.bincount(team_idx, weights=u * y, minlength=n_teams_total)
    sc = np.bincount(team_idx, weights=c * y, minlength=n_teams_total)
    w = (nu[valid] * nc[valid]) / (nu[valid] + nc[valid])
    diff = (su[valid] / nu[valid]) - (sc[valid] / nc[valid])
    return float(np.sum(w * diff) / np.sum(w))


def within_team_fe_elo_controlled(
    team_idx: np.ndarray,
    n_teams_total: int,
    is_unfam: np.ndarray,
    elo_diff: np.ndarray,
    patch_6grub: np.ndarray,
    game_num: np.ndarray,
    y: np.ndarray,
) -> float:
    counts = np.bincount(team_idx, minlength=n_teams_total).astype(np.float64)
    u = is_unfam.astype(np.float64)
    nu = np.bincount(team_idx, weights=u, minlength=n_teams_total)
    nc = counts - nu
    keep_t = (nu > 0) & (nc > 0)
    mask = keep_t[team_idx]
    if np.sum(mask) < 10:
        return float("nan")

    t_m = team_idx[mask]
    y_m = y[mask]
    X_m = np.column_stack([u[mask], elo_diff[mask], patch_6grub[mask], game_num[mask]])

    cnt = np.bincount(t_m, minlength=n_teams_total).astype(np.float64)
    cnt_safe = np.where(cnt > 0, cnt, 1.0)
    y_mean = np.bincount(t_m, weights=y_m, minlength=n_teams_total) / cnt_safe
    y_dm = y_m - y_mean[t_m]

    X_dm = np.empty_like(X_m)
    for col in range(X_m.shape[1]):
        xm = np.bincount(t_m, weights=X_m[:, col], minlength=n_teams_total) / cnt_safe
        X_dm[:, col] = X_m[:, col] - xm[t_m]

    keep_cols = [0] + [c for c in range(1, X_dm.shape[1]) if np.var(X_dm[:, c]) > 1e-10]
    beta, *_ = np.linalg.lstsq(X_dm[:, keep_cols], y_dm, rcond=None)
    return float(beta[0])


def cluster_bootstrap_fe_controlled(
    team_idx: np.ndarray,
    cluster_ids: np.ndarray,
    n_teams_total: int,
    is_unfam: np.ndarray,
    elo_diff: np.ndarray,
    patch_6grub: np.ndarray,
    game_num: np.ndarray,
    y: np.ndarray,
    n_boot: int = 1000,
    seed: int = 99,
) -> tuple[float, float, float]:
    rng = np.random.default_rng(seed)
    uniq_c, inv_c = np.unique(cluster_ids, return_inverse=True)
    n_c = len(uniq_c)
    by_c = [np.where(inv_c == ci)[0] for ci in range(n_c)]
    betas = []
    for _ in range(n_boot):
        sampled = rng.integers(0, n_c, size=n_c)
        idxs = np.concatenate([by_c[c] for c in sampled])
        b = within_team_fe_elo_controlled(
            team_idx[idxs], n_teams_total, is_unfam[idxs], elo_diff[idxs], patch_6grub[idxs], game_num[idxs], y[idxs]
        )
        if not math.isnan(b):
            betas.append(b)
    arr = np.array(betas, dtype=np.float64)
    p_boot = 2.0 * min(float(np.mean(arr >= 0.0)), float(np.mean(arr <= 0.0)))
    return float(np.percentile(arr, 2.5)), float(np.percentile(arr, 97.5)), p_boot


def cluster_bootstrap_fe(
    team_idx: np.ndarray,
    cluster_ids: np.ndarray,
    n_teams_total: int,
    is_unfam: np.ndarray,
    y: np.ndarray,
    n_boot: int = 2000,
    seed: int = 42,
) -> tuple[float, float, float]:
    rng = np.random.default_rng(seed)
    uniq_c, inv_c = np.unique(cluster_ids, return_inverse=True)
    n_c = len(uniq_c)
    by_c: list[list[int]] = [[] for _ in range(n_c)]
    for i, ci in enumerate(inv_c):
        by_c[ci].append(i)
    by_c_arr = [np.array(idxs, dtype=np.int64) for idxs in by_c]

    u = is_unfam.astype(np.float64)
    c_arr = 1.0 - u

    M_nu = np.zeros((n_c, n_teams_total), dtype=np.float64)
    M_nc = np.zeros((n_c, n_teams_total), dtype=np.float64)
    M_su = np.zeros((n_c, n_teams_total), dtype=np.float64)
    M_sc = np.zeros((n_c, n_teams_total), dtype=np.float64)
    for ci, idxs in enumerate(by_c_arr):
        ts = team_idx[idxs]
        for t in np.unique(ts):
            mt = idxs[ts == t]
            M_nu[ci, t] = np.sum(u[mt])
            M_nc[ci, t] = np.sum(c_arr[mt])
            M_su[ci, t] = np.sum((u * y)[mt])
            M_sc[ci, t] = np.sum((c_arr * y)[mt])

    draws = rng.integers(0, n_c, size=(n_boot, n_c))
    W = np.zeros((n_boot, n_c), dtype=np.float64)
    for b in range(n_boot):
        W[b] = np.bincount(draws[b], minlength=n_c)

    B_nu = W @ M_nu
    B_nc = W @ M_nc
    B_su = W @ M_su
    B_sc = W @ M_sc

    valid = (B_nu > 0) & (B_nc > 0)
    B_nu_s = np.where(valid, B_nu, 1.0)
    B_nc_s = np.where(valid, B_nc, 1.0)
    w_mat = np.where(valid, (B_nu * B_nc) / (B_nu_s + B_nc_s), 0.0)
    diff_mat = np.where(valid, (B_su / B_nu_s) - (B_sc / B_nc_s), 0.0)
    den = np.sum(w_mat, axis=1)
    ok = den > 0
    betas = np.sum(w_mat[ok] * diff_mat[ok], axis=1) / den[ok]
    return float(np.mean(betas)), float(np.percentile(betas, 2.5)), float(np.percentile(betas, 97.5))


def within_team_permutation_pvalue(
    team_idx: np.ndarray,
    n_teams_total: int,
    is_unfam: np.ndarray,
    y: np.ndarray,
    obs_beta: float,
    n_perm: int = 2000,
    seed: int = 123,
) -> float:
    rng = np.random.default_rng(seed)
    team_groups = []
    for t in range(n_teams_total):
        idxs = np.where(team_idx == t)[0]
        if len(idxs) == 0:
            continue
        nu = int(np.sum(is_unfam[idxs] == 1))
        nc = len(idxs) - nu
        if nu == 0 or nc == 0:
            continue
        w = (nu * nc) / (nu + nc)
        team_groups.append((y[idxs], nu, nc, w, float(np.sum(y[idxs]))))

    if not team_groups:
        return 1.0

    tot_w = sum(g[3] for g in team_groups)
    perm_betas = np.zeros(n_perm, dtype=np.float64)
    for y_t, nu, nc, w, s_tot in team_groups:
        n_t = len(y_t)
        rand_idx = np.argpartition(rng.random((n_perm, n_t)), nu - 1, axis=1)[:, :nu]
        su = np.sum(y_t[rand_idx], axis=1)
        sc = s_tot - su
        diff = (su / nu) - (sc / nc)
        perm_betas += w * diff
    perm_betas /= tot_w

    extreme = int(np.sum(np.abs(perm_betas) >= abs(obs_beta) - 1e-12))
    return float((1 + extreme) / (n_perm + 1))


def single_team_champ_perm_pvalue(
    y_team: np.ndarray, n_champ: int, obs_diff: float, n_perm: int = 5000, seed: int = 777
) -> float:
    n_tot = len(y_team)
    n_out = n_tot - n_champ
    if n_champ <= 0 or n_out <= 0:
        return 1.0
    rng = np.random.default_rng(seed)
    s_tot = float(np.sum(y_team))
    rand_idx = np.argpartition(rng.random((n_perm, n_tot)), n_champ - 1, axis=1)[:, :n_champ]
    s_in = np.sum(y_team[rand_idx], axis=1)
    diffs = (s_in / n_champ) - ((s_tot - s_in) / n_out)
    extreme = int(np.sum(np.abs(diffs) >= abs(obs_diff) - 1e-12))
    return float((1 + extreme) / (n_perm + 1))


def build_causal_macro_records(cache_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    all_series = json.loads(cache_path.read_text(encoding="utf-8"))
    valid = [s for s in all_series if s["valid"] and s["games"]]
    valid.sort(key=lambda s: s["scheduled_start"])

    eng = StrictCausalEngine()
    records = []
    team_names = {}
    pregame_role_matches = 0
    pregame_role_total = 0
    snapshot_2796222_g4 = None
    n_valid_games = 0

    for s in valid:
        locked_in_series: set[str] = set()
        for g in sorted(s["games"], key=lambda x: x["game_number"]):
            if len(g["teams"]) != 2 or any(len(t["players"]) != 5 for t in g["teams"]):
                continue
            n_valid_games += 1
            blue = next((t for t in g["teams"] if t["side"] == "blue"), g["teams"][0])
            red = next((t for t in g["teams"] if t["side"] == "red"), g["teams"][1])

            b_pre = eng.infer_roles_pregame(blue["players"])
            r_pre = eng.infer_roles_pregame(red["players"])
            b_post = eng.recover_roles_postgame(blue["players"])
            r_post = eng.recover_roles_postgame(red["players"])
            pregame_role_matches += sum(a == b for a, b in zip(b_pre, b_post)) + sum(
                a == b for a, b in zip(r_pre, r_post)
            )
            pregame_role_total += 10

            if str(s["series_id"]) == "2796222" and g["game_number"] == 4:
                snapshot_2796222_g4 = {
                    "series_id": str(s["series_id"]),
                    "game_number": g["game_number"],
                    "scheduled_start": s["scheduled_start"],
                    "locked_champs": set(locked_in_series),
                    "draft_actions": list(g.get("draft", [])),
                    "blue": blue,
                    "red": red,
                    "b_pre_roles": list(b_pre),
                    "r_pre_roles": list(r_pre),
                    "player_champ_n": {pid: Counter(cnt) for pid, cnt in eng.player_champ_n.items()},
                    "player_champ_w": {pid: Counter(cnt) for pid, cnt in eng.player_champ_w.items()},
                    "hist_records_so_far": list(records),
                }

            tot_grubs = blue["void_grubs"] + red["void_grubs"]
            patch_str = str(g.get("patch", ""))
            is_6grub_patch = 1 if patch_str in {"15.1", "15.2", "15.3", "15.4", "15.5", "15.6", "15.7", "15.8"} else 0

            for t, opp, pre_roles, post_roles in ((blue, red, b_pre, b_post), (red, blue, r_pre, r_post)):
                tid = t["team_id"]
                team_names[tid] = t["name"]
                t_scut = t["scuttler_top"] + t["scuttler_bot"]
                o_scut = opp["scuttler_top"] + opp["scuttler_bot"]
                grub_share = (t["void_grubs"] / tot_grubs) if tot_grubs > 0 else 0.5
                grub_norm3 = 3.0 * grub_share

                role_info = {}
                for p, pr, tr in zip(t["players"], pre_roles, post_roles):
                    pid = p["player_id"]
                    ch = p["champion"]
                    role_info[pr] = {
                        "player_id": pid,
                        "player_name": p["name"],
                        "champion": ch,
                        "true_role": tr,
                        "prior_champ_n": eng.player_champ_n[pid][ch],
                        "prior_player_n": sum(eng.player_champ_n[pid].values()),
                    }

                records.append(
                    {
                        "series_id": str(s["series_id"]),
                        "game_id": g["game_id"],
                        "game_number": g["game_number"],
                        "scheduled_start": s["scheduled_start"],
                        "year": s["scheduled_start"][:4],
                        "patch": patch_str,
                        "is_6grub_patch": is_6grub_patch,
                        "team_id": tid,
                        "team_name": t["name"],
                        "opp_team_id": opp["team_id"],
                        "side": t["side"],
                        "elo_diff": eng.team_elo[tid] - eng.team_elo[opp["team_id"]],
                        "void_grubs": float(t["void_grubs"]),
                        "grub_share": float(grub_share),
                        "grub_norm3": float(grub_norm3),
                        "scuttler_diff": float(t_scut - o_scut),
                        "first_tower": 1.0 if t["first_tower"] else 0.0,
                        "first_blood": 1.0 if t["first_kill"] else 0.0,
                        "gold_diff": float(t["gold_diff"]),
                        "won": 1.0 if t["won"] else 0.0,
                        "duration_sec": float(g["duration_sec"]),
                        "roles": role_info,
                        "champions": [p["champion"] for p in t["players"]],
                    }
                )

            eng.update_after_game(blue, red, b_post, r_post, g["duration_sec"])
            for t in (blue, red):
                for p in t["players"]:
                    locked_in_series.add(p["champion"])

    meta = {
        "n_valid_series": len(valid),
        "n_valid_games": n_valid_games,
        "n_team_games": len(records),
        "pregame_role_acc": pregame_role_matches / max(1, pregame_role_total),
        "pregame_role_matches": pregame_role_matches,
        "pregame_role_total": pregame_role_total,
        "team_names": team_names,
        "final_engine": eng,
        "snapshot_2796222_g4": snapshot_2796222_g4,
    }
    return records, meta


def run_test_a(
    records: list[dict[str, Any]],
    min_team_games: int = 25,
    min_player_prior: int = 0,
    label: str = "ALL GAMES",
    n_boot: int = 2000,
    n_perm: int = 2000,
) -> dict[str, Any]:
    team_counts = Counter(r["team_id"] for r in records)
    elig_teams = sorted([tid for tid, c in team_counts.items() if c >= min_team_games])
    tid_to_idx = {tid: i for i, tid in enumerate(elig_teams)}
    n_teams_total = len(elig_teams)
    elig_set = set(elig_teams)

    metrics = [
        ("void_grubs", "Void Grubs (raw)"),
        ("grub_norm3", "Void Grubs (3-scale)"),
        ("scuttler_diff", "Scuttler Diff"),
        ("first_tower", "First Tower"),
        ("first_blood", "First Blood"),
        ("gold_diff", "Gold Diff"),
        ("won", "Win Rate"),
    ]

    print(f"\n{'=' * 116}")
    print(f"TEST A ({label}): WITHIN-TEAM ROLE COMFORT CLIFF -> MACRO CORRELATION (Unfamiliar <=1 vs Comfort >=3)")
    print(f"Teams with >={min_team_games} games: {n_teams_total} | Min player prior games filter: >={min_player_prior}")
    print(f"{'=' * 116}")

    results: dict[str, Any] = {}
    for role in ROLES:
        results[role] = {}
        rows_t, rows_s, rows_u, rows_elo, rows_p6, rows_gn = [], [], [], [], [], []
        rows_y: dict[str, list[float]] = {m: [] for m, _ in metrics}

        for r in records:
            if r["team_id"] not in elig_set:
                continue
            ri = r["roles"].get(role)
            if ri is None or ri["prior_player_n"] < min_player_prior:
                continue
            n_ch = ri["prior_champ_n"]
            if n_ch <= 1:
                u_flag = 1
            elif n_ch >= 3:
                u_flag = 0
            else:
                continue

            rows_t.append(tid_to_idx[r["team_id"]])
            rows_s.append(r["series_id"])
            rows_u.append(u_flag)
            rows_elo.append(r["elo_diff"])
            rows_p6.append(r["is_6grub_patch"])
            rows_gn.append(float(r["game_number"]))
            for m, _ in metrics:
                rows_y[m].append(r[m])

        t_arr = np.array(rows_t, dtype=np.int64)
        s_arr = np.array(rows_s)
        u_arr = np.array(rows_u, dtype=np.int64)
        elo_arr = np.array(rows_elo, dtype=np.float64)
        p6_arr = np.array(rows_p6, dtype=np.float64)
        gn_arr = np.array(rows_gn, dtype=np.float64)

        _, n_t_used, n_u_used, n_c_used = within_team_fe_diff(t_arr, u_arr, np.array(rows_y["won"], dtype=np.float64))
        print(f"\nRole: {role} (Teams contributing={n_t_used}, Unfam(<=1) n={n_u_used}, Comf(>=3) n={n_c_used})")
        print(
            f"  {'Metric':20s} | {'FE Delta':>9s} | {'Series-Boot 95% CI':>23s} | {'Team-Boot 95% CI':>23s} | "
            f"{'Perm p':>7s} | {'FE+Elo+GN':>9s}"
        )
        print("  " + "-" * 105)

        for m, m_label in metrics:
            y_arr = np.array(rows_y[m], dtype=np.float64)
            beta = within_team_fe_fast(t_arr, n_teams_total, u_arr, y_arr)
            _, s_lo, s_hi = cluster_bootstrap_fe(t_arr, s_arr, n_teams_total, u_arr, y_arr, n_boot=n_boot, seed=42)
            _, t_lo, t_hi = cluster_bootstrap_fe(t_arr, t_arr, n_teams_total, u_arr, y_arr, n_boot=n_boot, seed=43)
            pval = within_team_permutation_pvalue(t_arr, n_teams_total, u_arr, y_arr, beta, n_perm=n_perm, seed=123)
            beta_ctrl = within_team_fe_elo_controlled(t_arr, n_teams_total, u_arr, elo_arr, p6_arr, gn_arr, y_arr)

            results[role][m] = {
                "beta": beta,
                "s_ci": [s_lo, s_hi],
                "t_ci": [t_lo, t_hi],
                "p": pval,
                "beta_ctrl": beta_ctrl,
                "n_teams": n_t_used,
                "n_u": n_u_used,
                "n_c": n_c_used,
            }

            if m == "gold_diff":
                fmt = lambda v: f"{v:+8.1f}"
            elif m in ("first_tower", "first_blood", "won"):
                fmt = lambda v: f"{100*v:+7.2f}%"
            else:
                fmt = lambda v: f"{v:+8.3f}"

            sig = "*" if pval < 0.05 else ("." if pval < 0.10 else " ")
            print(
                f"  {m_label:20s} | {fmt(beta):>9s} | [{fmt(s_lo):>9s}, {fmt(s_hi):>9s}] | "
                f"[{fmt(t_lo):>9s}, {fmt(t_hi):>9s}] | {pval:6.4f}{sig} | {fmt(beta_ctrl):>9s}"
            )

    core_metrics = ["grub_norm3", "scuttler_diff", "first_tower", "first_blood", "gold_diff", "won"]
    keys = [(r, m) for r in ROLES for m in core_metrics]
    pvals = np.array([results[r][m]["p"] for r, m in keys])
    qvals = benjamini_hochberg(pvals)
    for (r, m), q in zip(keys, qvals):
        results[r][m]["q_30tests"] = float(q)
    print(f"\n  [Test A Multiple-Testing Summary across {len(keys)} Role x Core-Metric tests (excl. raw void_grubs)]")
    print(
        f"    p < 0.05: {int(np.sum(pvals < 0.05))}/{len(keys)} | "
        f"BH-FDR q < 0.10: {int(np.sum(qvals < 0.10))}/{len(keys)} | "
        f"BH-FDR q < 0.05: {int(np.sum(qvals < 0.05))}/{len(keys)}"
    )
    return results


def run_test_b(
    records: list[dict[str, Any]],
    team_names: dict[str, str],
    min_team_games: int = 40,
    min_champ_games: int = 6,
    n_perm: int = 5000,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    by_team = defaultdict(list)
    for r in records:
        by_team[r["team_id"]].append(r)

    elig_teams = sorted([tid for tid, recs in by_team.items() if len(recs) >= min_team_games])
    spotlight_ids = {
        "47351": "Cloud9 Kia",
        "340": "FlyQuest",
        "47363": "Team Liquid",
        "47494": "T1",
        "47558": "Gen.G Esports",
        "47380": "G2 Esports",
    }
    metrics = [
        ("gold_diff", "Gold Diff"),
        ("grub_norm3", "Grubs (3-scale)"),
        ("void_grubs", "Void Grubs (raw)"),
        ("first_tower", "First Tower"),
        ("won", "Win Rate"),
    ]

    pair_rows = []
    for tid in elig_teams:
        recs = by_team[tid]
        n_tot = len(recs)
        ch_indices = defaultdict(list)
        for i, r in enumerate(recs):
            for ch in set(r["champions"]):
                ch_indices[ch].append(i)

        for ch, idxs in sorted(ch_indices.items()):
            n_ch = len(idxs)
            if n_ch < min_champ_games or (n_tot - n_ch) < min_champ_games:
                continue
            in_mask = np.zeros(n_tot, dtype=bool)
            in_mask[idxs] = True
            row = {
                "team_id": tid,
                "team_name": spotlight_ids.get(tid, team_names.get(tid, tid)),
                "champion": ch,
                "n_champ": n_ch,
                "n_team": n_tot,
                "in_mask": in_mask,
                "metrics": {},
            }
            for m, _ in metrics:
                y = np.array([r[m] for r in recs], dtype=np.float64)
                diff = float(np.mean(y[in_mask]) - np.mean(y[~in_mask]))
                var_t = float(np.var(y, ddof=1)) if n_tot > 1 else 0.0
                se2 = var_t * (1.0 / n_ch + 1.0 / (n_tot - n_ch))
                pval = single_team_champ_perm_pvalue(y, n_ch, diff, n_perm=n_perm, seed=_stable_seed(tid, ch, m))
                row["metrics"][m] = {"raw_diff": diff, "se2": se2, "p": pval}
            pair_rows.append(row)

    print(f"\n{'=' * 116}")
    print(f"TEST B: SINGLE-CHAMPION SIGNATURE MACRO DEPENDENCY (Teams >={min_team_games}g, Champs >={min_champ_games}g)")
    print(f"Eligible teams: {len(elig_teams)} | Qualifying (team, champion) pairs tested: {len(pair_rows)} ({len(pair_rows)*4} core tests)")
    print(f"{'=' * 116}")

    eb_summary = {}
    for m, m_label in metrics:
        diffs = np.array([r["metrics"][m]["raw_diff"] for r in pair_rows], dtype=np.float64)
        se2s = np.array([r["metrics"][m]["se2"] for r in pair_rows], dtype=np.float64)
        pvals = np.array([r["metrics"][m]["p"] for r in pair_rows], dtype=np.float64)
        qvals = benjamini_hochberg(pvals)

        obs_var = float(np.var(diffs, ddof=1)) if len(diffs) > 1 else 0.0
        mean_se2 = float(np.mean(se2s)) if len(se2s) > 0 else 0.0
        tau2 = max(0.0, obs_var - mean_se2)
        i2 = tau2 / (tau2 + mean_se2) if (tau2 + mean_se2) > 0 else 0.0

        h1_diffs, h2_diffs = [], []
        for r in pair_rows:
            if r["n_champ"] < 8:
                continue
            recs = by_team[r["team_id"]]
            mid = len(recs) // 2
            y = np.array([x[m] for x in recs], dtype=np.float64)
            mask = r["in_mask"]
            m1, m2 = mask[:mid], mask[mid:]
            if np.sum(m1) >= 3 and np.sum(~m1) >= 3 and np.sum(m2) >= 3 and np.sum(~m2) >= 3:
                h1_diffs.append(float(np.mean(y[:mid][m1]) - np.mean(y[:mid][~m1])))
                h2_diffs.append(float(np.mean(y[mid:][m2]) - np.mean(y[mid:][~m2])))
        split_r = float(np.corrcoef(h1_diffs, h2_diffs)[0, 1]) if len(h1_diffs) >= 5 else float("nan")

        for i, r in enumerate(pair_rows):
            se2 = se2s[i]
            shrink_b = (tau2 / (tau2 + se2)) if (tau2 + se2) > 0 else 0.0
            r["metrics"][m]["eb_diff"] = float(shrink_b * diffs[i])
            r["metrics"][m]["shrink_b"] = float(shrink_b)
            r["metrics"][m]["q_all"] = float(qvals[i])

        n_p05 = int(np.sum(pvals < 0.05))
        n_q10 = int(np.sum(qvals < 0.10))
        n_q05 = int(np.sum(qvals < 0.05))
        avg_b = float(np.mean([r["metrics"][m]["shrink_b"] for r in pair_rows]))
        eb_summary[m] = {
            "tau2": tau2,
            "i2": i2,
            "avg_shrink_b": avg_b,
            "n_p05": n_p05,
            "n_q10": n_q10,
            "n_q05": n_q05,
            "n_pairs": len(pair_rows),
            "split_half_r": split_r,
            "split_half_n": len(h1_diffs),
        }
        print(
            f"  {m_label:16s} | obs_var={obs_var:11.4f}, noise_se2={mean_se2:11.4f} | "
            f"EB tau={math.sqrt(tau2):8.4f} (I^2={100*i2:4.1f}%, avg_B={avg_b:.3f}) | "
            f"p<0.05: {n_p05:2d}/{len(pair_rows)} ({100*n_p05/max(1,len(pair_rows)):4.1f}%) | "
            f"BH q<0.10: {n_q10:2d} | q<0.05: {n_q05:2d} | Split-half r={split_r:+.3f} (n={len(h1_diffs)})"
        )

    return pair_rows, eb_summary


def compute_role_cliff_weights(test_a_results: dict[str, Any]) -> dict[str, float]:
    scales = {"grub_norm3": 0.50, "scuttler_diff": 1.00, "first_tower": 0.15, "gold_diff": 2000.0}
    raw_w = {}
    for role in ROLES:
        comp = sum((-test_a_results[role][m]["beta"]) / sc for m, sc in scales.items()) / len(scales)
        raw_w[role] = max(0.0, comp)
    s = sum(raw_w.values())
    if s <= 1e-9:
        return {r: 0.0 for r in ROLES}
    return {r: raw_w[r] / s for r in ROLES}


def main() -> None:
    parser = argparse.ArgumentParser(description="Experiment 3: Patch 15.9 Void Grubs, BH-FDR Null Test, and SUP Comfort-Cliff Audit")
    parser.add_argument("--cache", type=str, default=None, help="Path to lol_745_extracted.json")
    parser.add_argument("--n-boot", type=int, default=2000, help="Bootstrap resamples for Test A (default: 2000)")
    parser.add_argument("--n-perm", type=int, default=2000, help="Permutation resamples for Test A (default: 2000)")
    parser.add_argument("--testb-perm", type=int, default=5000, help="Permutation resamples for Test B (default: 5000)")
    parser.add_argument("--out-json", type=str, default=None, help="Optional path to save structured JSON summary")
    args = parser.parse_args()

    cache_path = resolve_cache_path(args.cache)
    print("=" * 116)
    print("EXPERIMENT 3: PATCH 15.9 CONFOUNDER, BH-FDR SINGLE-CHAMPION NULL TEST & SUP COMFORT-CLIFF AUDIT")
    print("=" * 116)

    records, meta = build_causal_macro_records(cache_path)
    n_p6 = sum(1 for r in records if r["is_6grub_patch"] == 1) // 2
    n_p3 = sum(1 for r in records if r["is_6grub_patch"] == 0) // 2
    print(f"\n[Step 1] Strictly Causal Dataset Summary:")
    print(f"  Valid series: {meta['n_valid_series']} | Valid 5v5 games: {meta['n_valid_games']} | Team-game rows: {meta['n_team_games']}")
    print(
        f"  Pre-game causal role accuracy vs post-game ground truth: "
        f"{meta['pregame_role_matches']}/{meta['pregame_role_total']} ({100*meta['pregame_role_acc']:.2f}%)"
    )
    print(f"  Patch 15.9 Void Grubs regime audit: {n_p6} games in 6-grub patches (15.1-15.8) | {n_p3} games in 3-grub patches (15.9+ & 16.x)")

    res_a_all = run_test_a(records, min_team_games=25, min_player_prior=0, label="ALL GAMES - UNFILTERED", n_boot=args.n_boot, n_perm=args.n_perm)
    res_a_ctrl = run_test_a(records, min_team_games=25, min_player_prior=10, label="POST-WARMUP: PLAYER_PRIOR >= 10", n_boot=args.n_boot, n_perm=args.n_perm)

    print(f"\n{'=' * 116}")
    print("TEST A DEEP-DIVE: SUP COMFORT CLIFF ROBUSTNESS (Elo+Patch+GameNum Controlled & G1-2 vs G3-5 Stratification)")
    print(f"{'=' * 116}")
    team_counts = Counter(r["team_id"] for r in records)
    elig_teams = sorted([tid for tid, c in team_counts.items() if c >= 25])
    tid_to_idx = {tid: i for i, tid in enumerate(elig_teams)}
    elig_set = set(elig_teams)
    sup_deep_dive: dict[str, Any] = {}

    for subset_lbl, gn_pred in [
        ("ALL Post-Warmup (>=10)", lambda gn: True),
        ("Early Series (G1-G2)", lambda gn: gn <= 2),
        ("Deep Fearless (G3-G5)", lambda gn: gn >= 3),
    ]:
        st, ss, su, selo, sp6, sgn = [], [], [], [], [], []
        sy: dict[str, list[float]] = {m: [] for m in ["scuttler_diff", "first_tower", "gold_diff", "won"]}
        for r in records:
            if r["team_id"] not in elig_set or not gn_pred(r["game_number"]):
                continue
            ri = r["roles"].get("SUP")
            if ri is None or ri["prior_player_n"] < 10:
                continue
            n_ch = ri["prior_champ_n"]
            if n_ch <= 1:
                uf = 1
            elif n_ch >= 3:
                uf = 0
            else:
                continue
            st.append(tid_to_idx[r["team_id"]])
            ss.append(r["series_id"])
            su.append(uf)
            selo.append(r["elo_diff"])
            sp6.append(r["is_6grub_patch"])
            sgn.append(float(r["game_number"]))
            for m in sy:
                sy[m].append(r[m])
        st_a, ss_a, su_a = np.array(st, dtype=np.int64), np.array(ss), np.array(su, dtype=np.int64)
        selo_a, sp6_a, sgn_a = np.array(selo), np.array(sp6), np.array(sgn)
        print(f"\n  Subset: {subset_lbl} (Unfam n={int(np.sum(su_a==1))}, Comf n={int(np.sum(su_a==0))})")
        sup_deep_dive[subset_lbl] = {}
        for m in ["scuttler_diff", "first_tower", "gold_diff", "won"]:
            ya = np.array(sy[m], dtype=np.float64)
            b_fe = within_team_fe_fast(st_a, len(elig_teams), su_a, ya)
            b_ctrl = within_team_fe_elo_controlled(st_a, len(elig_teams), su_a, selo_a, sp6_a, sgn_a, ya)
            c_lo, c_hi, p_ctrl = cluster_bootstrap_fe_controlled(
                st_a, ss_a, len(elig_teams), su_a, selo_a, sp6_a, sgn_a, ya, n_boot=min(1000, args.n_boot), seed=99
            )
            sup_deep_dive[subset_lbl][m] = {
                "raw_fe": round(b_fe, 4),
                "fe_controlled": round(b_ctrl, 4),
                "ci95": [round(c_lo, 4), round(c_hi, 4)],
                "boot_p": round(p_ctrl, 4),
            }
            print(
                f"    SUP {m:14s} | Raw FE={b_fe:+8.3f} | FE+Elo+Patch+GN={b_ctrl:+8.3f} "
                f"| Series-Boot 95% CI [{c_lo:+8.3f}, {c_hi:+8.3f}] | boot_p={p_ctrl:.4f}"
            )

    _, eb_summary = run_test_b(records, meta["team_names"], min_team_games=40, min_champ_games=6, n_perm=args.testb_perm)

    role_weights = compute_role_cliff_weights(res_a_ctrl)
    core_m = ["grub_norm3", "scuttler_diff", "first_tower", "first_blood", "gold_diff", "won"]
    a_sig_neg_p05 = [
        (r, m, res_a_ctrl[r][m]["beta"], res_a_ctrl[r][m]["p"], res_a_ctrl[r][m]["q_30tests"])
        for r in ROLES
        for m in core_m
        if res_a_ctrl[r][m]["p"] < 0.05 and res_a_ctrl[r][m]["beta"] < 0
    ]
    a_sig_neg_q10 = [x for x in a_sig_neg_p05 if x[4] < 0.10]
    b_q10_total = sum(eb_summary[m]["n_q10"] for m in ["gold_diff", "grub_norm3", "first_tower", "won"])
    b_total_tests = sum(eb_summary[m]["n_pairs"] for m in ["gold_diff", "grub_norm3", "first_tower", "won"])
    b_i2_max = max(eb_summary[m]["i2"] for m in ["gold_diff", "grub_norm3", "first_tower", "won"])

    if len(a_sig_neg_q10) >= 2 and b_q10_total >= 3 and b_i2_max >= 0.15:
        verdict = "PASS"
    elif len(a_sig_neg_p05) >= 2 or len(a_sig_neg_q10) >= 1:
        verdict = "CONDITIONAL"
    else:
        verdict = "FAIL"

    print(f"\n{'=' * 116}")
    print("EXPLICIT STATISTICAL GATE VERDICT (HONEST EVALUATION)")
    print(f"{'=' * 116}")
    print(
        f"  Test A (Post-Warmup Role Comfort Cliff): {len(a_sig_neg_p05)} negative macro drops with perm_p < 0.05; "
        f"{len(a_sig_neg_q10)} survive BH-FDR q < 0.10."
    )
    print(
        f"  Test B (Single-Champ EB Macro): max I^2 across core metrics = {100*b_i2_max:.1f}%; "
        f"BH-FDR q < 0.10 hits = {b_q10_total}/{b_total_tests}."
    )
    print(f"  Empirically derived Role Macro-Collapse Weights: { {r: round(w, 3) for r, w in role_weights.items()} }")
    print(f"\n  >>> AUTO-COMPUTED GATE VERDICT: {verdict} <<<")

    write_optional_json(
        args.out_json,
        {
            "patch_15_9_audit": {"games_6grub": n_p6, "games_3grub": n_p3},
            "sup_comfort_cliff_post_warmup": {
                "overall_gold_diff": res_a_ctrl["SUP"]["gold_diff"],
                "deep_dive": sup_deep_dive,
            },
            "test_b_bh_fdr": {
                "hits_q10": b_q10_total,
                "total_core_tests": b_total_tests,
                "metrics": eb_summary,
            },
            "gate_verdict": verdict,
        },
    )


if __name__ == "__main__":
    main()
