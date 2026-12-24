"""
Experiment 1: Pick Survival Probability — Research Benchmark vs Deployed Service Engine
=======================================================================================
FEARLESS COMMAND Reproducible Evaluation Suite (read-only against local lol_745_extracted.json).

Strict zero-leakage causal evaluation on 2025 Train -> 2026 OOS pro League of Legends drafts
(n=30,488 uncensored candidate turns across 202 series).

Reproduces BOTH:
  1. Offline Research Benchmark (58 features, 5-fold series-grouped OOF + Platt calibration):
       - Baseline: Global PB Only (ROC-AUC 0.5771)
       - Model 1: 58-feature L2 Logistic Regression (ROC-AUC 0.7623)
       - Model 2: 58-feature LightGBM
       - Model 3: 58-feature LR + LightGBM Calibrated Ensemble (ROC-AUC 0.7661, +0.1892*,
         Brier 0.0835, LogLoss 0.2824, 10-bin ECE 0.0179, 8 non-empty bins summing to 30,488)
       - Subgroup breakdown (Round 1, Cross-Phase, Round 2, Deep Fearless G3-5)
       - Iconic Case Study: Series 2796222 (C9 vs FLY Finals, 2025-06-15) G4 seq 9 (pre-cutoff)
  2. Deployed Live Service Model (`backend/engine.py` 18-feature LogisticRegression(C=0.05)):
       - Trained strictly on 2025 (< 2026-01-01, 80-game warm-up excluded) via FearlessCommandEngine
       - Evaluated causally on the exact same 30,488 uncensored 2026 OOS candidate turns
         (ROC-AUC 0.7163, +0.1392 vs Global PB, Brier 0.0849, LogLoss 0.2960, 10-bin ECE 0.0113)
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import warnings
from collections import Counter, defaultdict, deque
from itertools import permutations
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.special import logit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore", category=UserWarning)

EVAL_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVAL_DIR.parent
BACKEND_DIR = REPO_ROOT / "backend"
for p in (str(EVAL_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from _common import ROLES, StrictCausalEngine, resolve_cache_path, write_optional_json
from engine import FearlessCommandEngine

CANONICAL_PATTERN = "BBBBBBPPPPPPBBBBPPPP"
WARMUP_GAMES = 80
TOP_K_CANDIDATES = 15

FEATURE_NAMES = [
    "intervening_opp_picks",
    "intervening_opp_bans",
    "is_cross_phase",
    "seq_norm",
    "game_number",
    "n_fearless_locked",
    "blue_has_first_pick",
    "my_has_first_pick",
    "global_recent_pb_rate",
    "global_recent_pick_rate",
    "global_recent_ban_rate",
    "global_short_pb_rate",
    "global_recent_r1_pick_rate",
    "global_recent_r2_ban_rate",
    "champ_inv_rank_in_pool",
    "champ_role_rel_share",
    "champ_pb_rank_in_role",
    "role_meta_depleted_frac",
    "role_avail_pick_share",
    "opp_role_open_prob",
    "opp_primary_role_open",
    "opp_any_viable_role_open",
    "opp_player_comfort_open_logn",
    "opp_player_comfort_open_recent",
    "opp_player_comfort_weighted_logn",
    "opp_player_rem_pool_share",
    "opp_player_rem_inv_rank",
    "opp_team_recent_presence",
    "opp_team_recent_pick_rate",
    "opp_team_recent_ban_rate",
    "opp_role_scarcity",
    "opp_inv_role_scarcity",
    "opp_n_open_roles",
    "my_role_open_prob",
    "my_any_viable_role_open",
    "my_player_comfort_open_logn",
    "my_player_comfort_open_recent",
    "my_player_comfort_max_logn",
    "my_player_rem_pool_share",
    "my_player_rem_inv_rank",
    "my_team_recent_pick_rate",
    "my_team_banned_against_rate",
    "my_role_scarcity",
    "champ_flex_entropy",
    "champ_wr",
    "opp_synergy_with_picked",
    "pick_hazard_role",
    "pick_hazard_rel",
    "pick_hazard_avail_pick",
    "pick_hazard_comfort",
    "pick_hazard_pool_share",
    "pick_hazard_scarcity",
    "pick_hazard_team",
    "ban_hazard_role",
    "ban_hazard_comfort",
    "ban_hazard_pool_share",
    "ban_hazard_pb",
    "ban_hazard_target",
]


class CausalDraftTracker:
    """Strictly causal stationary rolling tracker for global, team, and player draft presence."""

    def __init__(self, global_window: int = 120, short_window: int = 40, team_window: int = 30, player_window: int = 40):
        self.global_window = global_window
        self.short_window = short_window
        self.team_window = team_window
        self.player_window = player_window

        self.known_champs: set[str] = set()
        self.n_games_seen: int = 0

        self.g_win: deque = deque()
        self.g_pick: Counter = Counter()
        self.g_ban: Counter = Counter()
        self.g_pb: Counter = Counter()
        self.g_r1_pick: Counter = Counter()
        self.g_r2_ban: Counter = Counter()

        self.s_win: deque = deque()
        self.s_pb: Counter = Counter()

        self.team_win: dict[str, deque] = defaultdict(deque)
        self.team_pick: dict[str, Counter] = defaultdict(Counter)
        self.team_ban: dict[str, Counter] = defaultdict(Counter)
        self.team_pb: dict[str, Counter] = defaultdict(Counter)
        self.team_banned_against: dict[str, Counter] = defaultdict(Counter)

        self.player_win: dict[str, deque] = defaultdict(deque)
        self.player_recent_n: dict[str, Counter] = defaultdict(Counter)

    def global_rates(self, ch: str) -> tuple[float, float, float, float, float, float]:
        n = max(1, len(self.g_win))
        ns = max(1, len(self.s_win))
        return (
            self.g_pb[ch] / n,
            self.g_pick[ch] / n,
            self.g_ban[ch] / n,
            self.s_pb[ch] / ns,
            self.g_r1_pick[ch] / n,
            self.g_r2_ban[ch] / n,
        )

    def team_rates(self, tid: str, ch: str, g_pb: float, g_pick: float, g_ban: float) -> tuple[float, float, float, float]:
        n = len(self.team_win[tid])
        prior_w = 6.0
        pb = (self.team_pb[tid][ch] + prior_w * g_pb) / (n + prior_w)
        pk = (self.team_pick[tid][ch] + prior_w * (g_pick * 0.5)) / (n + prior_w)
        bn = (self.team_ban[tid][ch] + prior_w * (g_ban * 0.5)) / (n + prior_w)
        ba = (self.team_banned_against[tid][ch] + prior_w * (g_ban * 0.5)) / (n + prior_w)
        return pb, pk, bn, ba

    def player_recent_count(self, pid: str, ch: str) -> int:
        return self.player_recent_n[pid][ch]

    def player_recent_rate(self, pid: str, ch: str) -> float:
        n = len(self.player_win[pid])
        return (self.player_recent_n[pid][ch] / n) if n > 0 else 0.0

    def count_rem_comfort_recent(self, pid: str, already_used: set[str]) -> int:
        return sum(1 for ch, cnt in self.player_recent_n[pid].items() if cnt >= 2 and ch not in already_used)

    def player_rem_pool_stats(self, pid: str, already_used: set[str]):
        avail_items = [(cnt, ch) for ch, cnt in self.player_recent_n[pid].items() if cnt > 0 and ch not in already_used]
        avail_items.sort(key=lambda x: (-x[0], x[1]))
        tot_rem = sum(cnt for cnt, _ in avail_items)
        rank_map: dict[str, int] = {}
        for idx, (cnt, ch) in enumerate(avail_items):
            if idx > 0 and cnt == avail_items[idx - 1][0]:
                rank_map[ch] = rank_map[avail_items[idx - 1][1]]
            else:
                rank_map[ch] = idx
        return tot_rem, rank_map

    def update_after_game(self, g: dict[str, Any], blue: dict[str, Any], red: dict[str, Any]) -> None:
        self.n_games_seen += 1
        draft = sorted(g.get("draft", []), key=lambda x: x["seq"])

        picks, bans, r1_picks, r2_bans = set(), set(), set(), set()
        team_picks: dict[str, set[str]] = defaultdict(set)
        team_bans: dict[str, set[str]] = defaultdict(set)

        if draft:
            for a in draft:
                ch = a["champion"]
                tid = a["team_id"]
                self.known_champs.add(ch)
                if a["type"] == "pick":
                    picks.add(ch)
                    team_picks[tid].add(ch)
                    if a["seq"] <= 12:
                        r1_picks.add(ch)
                elif a["type"] == "ban":
                    bans.add(ch)
                    team_bans[tid].add(ch)
                    if a["seq"] >= 13:
                        r2_bans.add(ch)
        else:
            for t in (blue, red):
                tid = t["team_id"]
                for p in t["players"]:
                    ch = p["champion"]
                    self.known_champs.add(ch)
                    picks.add(ch)
                    team_picks[tid].add(ch)

        pb = picks | bans

        self.g_win.append((picks, bans, pb, r1_picks, r2_bans))
        for ch in picks:
            self.g_pick[ch] += 1
        for ch in bans:
            self.g_ban[ch] += 1
        for ch in pb:
            self.g_pb[ch] += 1
        for ch in r1_picks:
            self.g_r1_pick[ch] += 1
        for ch in r2_bans:
            self.g_r2_ban[ch] += 1
        if len(self.g_win) > self.global_window:
            op, ob, opb, or1, or2 = self.g_win.popleft()
            for ch in op:
                self.g_pick[ch] -= 1
            for ch in ob:
                self.g_ban[ch] -= 1
            for ch in opb:
                self.g_pb[ch] -= 1
            for ch in or1:
                self.g_r1_pick[ch] -= 1
            for ch in or2:
                self.g_r2_ban[ch] -= 1

        self.s_win.append(pb)
        for ch in pb:
            self.s_pb[ch] += 1
        if len(self.s_win) > self.short_window:
            opb = self.s_win.popleft()
            for ch in opb:
                self.s_pb[ch] -= 1

        b_tid, r_tid = blue["team_id"], red["team_id"]
        for tid, opp_tid in ((b_tid, r_tid), (r_tid, b_tid)):
            tp = team_picks[tid]
            tb = team_bans[tid]
            tpb = tp | tb
            tba = team_bans[opp_tid]
            self.team_win[tid].append((tp, tb, tpb, tba))
            for ch in tp:
                self.team_pick[tid][ch] += 1
            for ch in tb:
                self.team_ban[tid][ch] += 1
            for ch in tpb:
                self.team_pb[tid][ch] += 1
            for ch in tba:
                self.team_banned_against[tid][ch] += 1
            if len(self.team_win[tid]) > self.team_window:
                otp, otb, otpb, otba = self.team_win[tid].popleft()
                for ch in otp:
                    self.team_pick[tid][ch] -= 1
                for ch in otb:
                    self.team_ban[tid][ch] -= 1
                for ch in otpb:
                    self.team_pb[tid][ch] -= 1
                for ch in otba:
                    self.team_banned_against[tid][ch] -= 1

        for t in (blue, red):
            for p in t["players"]:
                pid, ch = p["player_id"], p["champion"]
                self.known_champs.add(ch)
                self.player_win[pid].append(ch)
                self.player_recent_n[pid][ch] += 1
                if len(self.player_win[pid]) > self.player_window:
                    old_ch = self.player_win[pid].popleft()
                    self.player_recent_n[pid][old_ch] -= 1


def assign_roster_roles_causal(eng: StrictCausalEngine, players: list[dict[str, Any]]) -> dict[int, str]:
    score = np.zeros((5, 5), dtype=np.float64)
    for i, p in enumerate(players):
        pid = p["player_id"]
        tot = sum(eng.hist_player_role[pid].values())
        for r in range(5):
            prob = (eng.hist_player_role[pid][r] + 0.15) / (tot + 0.75)
            w = 5.0 if tot >= 2 else (2.5 if tot == 1 else 0.0)
            score[i, r] = w * math.log(prob)
    row_ind, col_ind = linear_sum_assignment(-score)
    return {int(c): players[int(r)]["player_id"] for r, c in zip(row_ind, col_ind)}


def champ_role_probs(eng: StrictCausalEngine, ch: str) -> np.ndarray:
    rc = eng.hist_champ_role[ch]
    tot = sum(rc.values())
    if tot == 0:
        return np.full(5, 0.2, dtype=np.float64)
    alpha = 0.15
    arr = np.array([(rc[r] + alpha) / (tot + 5.0 * alpha) for r in range(5)], dtype=np.float64)
    return arr / arr.sum()


def champ_flex_entropy(eng: StrictCausalEngine, ch: str) -> float:
    rc = eng.hist_champ_role[ch]
    tot = sum(rc.values())
    if tot == 0:
        return 0.0
    return float(-sum((c / tot) * math.log2(c / tot) for c in rc.values() if c > 0))


def compute_open_role_probs(
    eng: StrictCausalEngine,
    tracker: CausalDraftTracker,
    picked_champs: list[str],
    role_to_pid: dict[int, str],
) -> np.ndarray:
    k = len(picked_champs)
    if k == 0:
        return np.ones(5, dtype=np.float64)
    if k >= 5:
        return np.zeros(5, dtype=np.float64)

    lik = np.zeros((k, 5), dtype=np.float64)
    for j, ch in enumerate(picked_champs):
        cp = champ_role_probs(eng, ch)
        for r in range(5):
            pid = role_to_pid[r]
            p_n = tracker.player_recent_count(pid, ch)
            p_rate = tracker.player_recent_rate(pid, ch)
            lik[j, r] = cp[r] * (0.25 + 2.0 * p_rate + 0.15 * math.log1p(p_n))

    open_mass = np.zeros(5, dtype=np.float64)
    total_mass = 0.0
    for perm in permutations(range(5), k):
        w = 1.0
        for j, r in enumerate(perm):
            w *= lik[j, r]
        total_mass += w
        used = set(perm)
        for r in range(5):
            if r not in used:
                open_mass[r] += w

    if total_mass <= 0.0:
        return np.full(5, (5.0 - k) / 5.0, dtype=np.float64)
    return open_mass / total_mass


def build_turn_context(
    eng: StrictCausalEngine,
    tracker: CausalDraftTracker,
    draft: list[dict[str, Any]],
    turn_idx: int,
    next_idx: int,
    blue: dict[str, Any],
    red: dict[str, Any],
    b_role_pid: dict[int, str],
    r_role_pid: dict[int, str],
    locked_before: set[str],
    game_num: int,
    blue_has_fp: int,
) -> dict[str, Any]:
    act = draft[turn_idx]
    my_tid = act["team_id"]
    my_is_blue = 1 if my_tid == blue["team_id"] else 0
    my_role_pid = b_role_pid if my_is_blue else r_role_pid
    opp_role_pid = r_role_pid if my_is_blue else b_role_pid
    opp_tid = red["team_id"] if my_is_blue else blue["team_id"]

    prior_actions = draft[:turn_idx]
    already_used = set(locked_before) | {a["champion"] for a in prior_actions}
    my_picks_so_far = [a["champion"] for a in prior_actions if a["type"] == "pick" and a["team_id"] == my_tid]
    opp_picks_so_far = [a["champion"] for a in prior_actions if a["type"] == "pick" and a["team_id"] == opp_tid]

    opp_intervening = [draft[j] for j in range(turn_idx + 1, next_idx) if draft[j]["team_id"] == opp_tid]
    n_opp_picks = sum(1 for x in opp_intervening if x["type"] == "pick")
    n_opp_bans = sum(1 for x in opp_intervening if x["type"] == "ban")
    my_has_fp = 1 if ((my_is_blue == 1 and blue_has_fp == 1) or (my_is_blue == 0 and blue_has_fp == 0)) else 0

    opp_open = compute_open_role_probs(eng, tracker, opp_picks_so_far, opp_role_pid)
    my_open = compute_open_role_probs(eng, tracker, my_picks_so_far, my_role_pid)

    role_all_pick_mass = np.zeros(5, dtype=np.float64)
    role_avail_pick_mass = np.zeros(5, dtype=np.float64)
    role_pb_totals = np.zeros(5, dtype=np.float64)
    role_avail_lists = defaultdict(list)

    cand_meta = {}
    avail = []

    for ch in tracker.known_champs:
        g_pb, g_pk, g_bn, s_pb, g_r1, g_r2 = tracker.global_rates(ch)
        rp = champ_role_probs(eng, ch)
        prim_r = int(np.argmax(rp))
        role_all_pick_mass += rp * g_pk
        if ch in already_used:
            continue

        avail.append(ch)
        role_avail_pick_mass += rp * g_pk
        opp_pb, opp_pk, opp_bn, _ = tracker.team_rates(opp_tid, ch, g_pb, g_pk, g_bn)
        my_pb, my_pk, _, my_ba = tracker.team_rates(my_tid, ch, g_pb, g_pk, g_bn)
        rank_score = g_pb + 0.35 * s_pb + 0.35 * opp_pb + 0.35 * my_pb

        cand_meta[ch] = {
            "g_pb": g_pb,
            "g_pk": g_pk,
            "g_bn": g_bn,
            "s_pb": s_pb,
            "g_r1": g_r1,
            "g_r2": g_r2,
            "opp_pb": opp_pb,
            "opp_pk": opp_pk,
            "opp_bn": opp_bn,
            "my_pb": my_pb,
            "my_pk": my_pk,
            "my_ba": my_ba,
            "rp": rp,
            "prim_r": prim_r,
            "rank_score": rank_score,
        }
        role_pb_totals[prim_r] += max(g_pb, 1e-4)
        role_avail_lists[prim_r].append((g_pb, ch))

    role_depleted_frac = np.clip(1.0 - role_avail_pick_mass / np.maximum(role_all_pick_mass, 1e-4), 0.0, 1.0)
    avail_sorted = sorted(avail, key=lambda c: (-cand_meta[c]["rank_score"], c))
    pool_rank_map = {ch: idx for idx, ch in enumerate(avail_sorted)}

    role_rank_map = {}
    for r in range(5):
        r_sorted = sorted(role_avail_lists[r], key=lambda x: (-x[0], x[1]))
        for idx, (_, ch) in enumerate(r_sorted):
            role_rank_map[ch] = idx

    opp_rem_comfort = [tracker.count_rem_comfort_recent(opp_role_pid[r], already_used) for r in range(5)]
    my_rem_comfort = [tracker.count_rem_comfort_recent(my_role_pid[r], already_used) for r in range(5)]
    opp_rem_pool = [tracker.player_rem_pool_stats(opp_role_pid[r], already_used) for r in range(5)]
    my_rem_pool = [tracker.player_rem_pool_stats(my_role_pid[r], already_used) for r in range(5)]

    return {
        "seq": act["seq"],
        "my_tid": my_tid,
        "opp_tid": opp_tid,
        "blue_has_fp": blue_has_fp,
        "my_has_fp": my_has_fp,
        "game_num": game_num,
        "n_locked": len(locked_before),
        "n_opp_picks": n_opp_picks,
        "n_opp_bans": n_opp_bans,
        "opp_picks_so_far": opp_picks_so_far,
        "my_picks_so_far": my_picks_so_far,
        "opp_open": opp_open,
        "my_open": my_open,
        "opp_role_pid": opp_role_pid,
        "my_role_pid": my_role_pid,
        "opp_rem_comfort": opp_rem_comfort,
        "my_rem_comfort": my_rem_comfort,
        "opp_rem_pool": opp_rem_pool,
        "my_rem_pool": my_rem_pool,
        "role_avail_pick_mass": role_avail_pick_mass,
        "role_depleted_frac": role_depleted_frac,
        "already_used": already_used,
        "avail_sorted": avail_sorted,
        "cand_meta": cand_meta,
        "pool_rank_map": pool_rank_map,
        "role_rank_map": role_rank_map,
        "role_pb_totals": role_pb_totals,
    }


def extract_candidate_features(eng: StrictCausalEngine, tracker: CausalDraftTracker, ctx: dict[str, Any], ch: str) -> list[float]:
    cm = ctx["cand_meta"].get(ch)
    if cm is None:
        g_pb, g_pk, g_bn, s_pb, g_r1, g_r2 = tracker.global_rates(ch)
        opp_pb, opp_pk, opp_bn, _ = tracker.team_rates(ctx["opp_tid"], ch, g_pb, g_pk, g_bn)
        _, my_pk, _, my_ba = tracker.team_rates(ctx["my_tid"], ch, g_pb, g_pk, g_bn)
        rp = champ_role_probs(eng, ch)
        prim_r = int(np.argmax(rp))
    else:
        g_pb, g_pk, g_bn, s_pb, g_r1, g_r2 = cm["g_pb"], cm["g_pk"], cm["g_bn"], cm["s_pb"], cm["g_r1"], cm["g_r2"]
        opp_pb, opp_pk, opp_bn = cm["opp_pb"], cm["opp_pk"], cm["opp_bn"]
        my_pk, my_ba = cm["my_pk"], cm["my_ba"]
        rp, prim_r = cm["rp"], cm["prim_r"]

    opp_open = ctx["opp_open"]
    my_open = ctx["my_open"]

    opp_role_open_prob = float(np.dot(rp, opp_open))
    opp_primary_role_open = float(opp_open[prim_r])
    my_role_open_prob = float(np.dot(rp, my_open))

    viable_roles = [r for r in range(5) if rp[r] >= 0.15 or r == prim_r]
    opp_any_viable_open = float(max(opp_open[r] for r in viable_roles))
    my_any_viable_open = float(max(my_open[r] for r in viable_roles))

    best_opp_r = max(viable_roles, key=lambda r: (opp_open[r] * (rp[r] + 0.15)))
    role_depl_frac = float(ctx["role_depleted_frac"][best_opp_r])
    role_avail_pick_share = float((rp[best_opp_r] * g_pk) / max(ctx["role_avail_pick_mass"][best_opp_r], 1e-4))

    opp_comf_open_logn = 0.0
    opp_comf_open_rec = 0.0
    opp_comf_w_logn = 0.0
    opp_rem_pool_share = 0.0
    opp_rem_inv_rank = 0.0
    for r in range(5):
        pid = ctx["opp_role_pid"][r]
        n_play = tracker.player_recent_count(pid, ch)
        rec_r = tracker.player_recent_rate(pid, ch)
        ln = math.log1p(n_play)
        opp_comf_w_logn += rp[r] * opp_open[r] * ln
        if rp[r] >= 0.10 or r == prim_r:
            opp_comf_open_logn = max(opp_comf_open_logn, opp_open[r] * ln)
            opp_comf_open_rec = max(opp_comf_open_rec, opp_open[r] * rec_r)
            tot_rem, rmap = ctx["opp_rem_pool"][r]
            if n_play > 0:
                opp_rem_pool_share = max(opp_rem_pool_share, opp_open[r] * (n_play / (tot_rem + 2.0)))
                if ch in rmap:
                    opp_rem_inv_rank = max(opp_rem_inv_rank, opp_open[r] / (1.0 + rmap[ch]))

    my_comf_open_logn = 0.0
    my_comf_open_rec = 0.0
    my_comf_max_logn = 0.0
    my_rem_pool_share = 0.0
    my_rem_inv_rank = 0.0
    for r in range(5):
        pid = ctx["my_role_pid"][r]
        n_play = tracker.player_recent_count(pid, ch)
        rec_r = tracker.player_recent_rate(pid, ch)
        ln = math.log1p(n_play)
        my_comf_max_logn = max(my_comf_max_logn, ln)
        if rp[r] >= 0.10 or r == prim_r:
            my_comf_open_logn = max(my_comf_open_logn, my_open[r] * ln)
            my_comf_open_rec = max(my_comf_open_rec, my_open[r] * rec_r)
            tot_rem, rmap = ctx["my_rem_pool"][r]
            if n_play > 0:
                my_rem_pool_share = max(my_rem_pool_share, my_open[r] * (n_play / (tot_rem + 2.0)))
                if ch in rmap:
                    my_rem_inv_rank = max(my_rem_inv_rank, my_open[r] / (1.0 + rmap[ch]))

    opp_scarc = float(ctx["opp_rem_comfort"][best_opp_r])
    opp_inv_scarc = 1.0 / (1.0 + opp_scarc)
    my_scarc = float(ctx["my_rem_comfort"][prim_r])

    pool_rank = ctx["pool_rank_map"].get(ch, len(ctx["avail_sorted"]))
    inv_pool_rank = 1.0 / (1.0 + pool_rank)
    role_rank = ctx["role_rank_map"].get(ch, 20)
    inv_role_rank = 1.0 / (1.0 + role_rank)
    role_rel_share = g_pb / max(ctx["role_pb_totals"][prim_r], 1e-4)

    flex_ent = champ_flex_entropy(eng, ch)
    c_wr = eng.get_champ_wr(ch)

    if ctx["opp_picks_so_far"]:
        opp_syn = float(
            np.mean(
                [
                    (eng.synergy_w[tuple(sorted([ch, oc]))] + 2.0) / (eng.synergy_n[tuple(sorted([ch, oc]))] + 4.0)
                    for oc in ctx["opp_picks_so_far"]
                ]
            )
        )
    else:
        opp_syn = 0.5

    n_op = float(ctx["n_opp_picks"])
    n_ob = float(ctx["n_opp_bans"])
    is_cross = 1.0 if n_ob > 0 else 0.0
    opp_n_open = float(5 - len(ctx["opp_picks_so_far"]))

    return [
        n_op, n_ob, is_cross, ctx["seq"] / 20.0, float(ctx["game_num"]), ctx["n_locked"] / 40.0,
        float(ctx["blue_has_fp"]), float(ctx["my_has_fp"]),
        g_pb, g_pk, g_bn, s_pb, g_r1, g_r2, inv_pool_rank, role_rel_share, inv_role_rank, role_depl_frac, role_avail_pick_share,
        opp_role_open_prob, opp_primary_role_open, opp_any_viable_open, opp_comf_open_logn, opp_comf_open_rec,
        opp_comf_w_logn, opp_rem_pool_share, opp_rem_inv_rank, opp_pb, opp_pk, opp_bn, opp_scarc, opp_inv_scarc, opp_n_open,
        my_role_open_prob, my_any_viable_open, my_comf_open_logn, my_comf_open_rec, my_comf_max_logn,
        my_rem_pool_share, my_rem_inv_rank, my_pk, my_ba, my_scarc,
        flex_ent, c_wr, opp_syn,
        n_op * opp_any_viable_open * g_pk,
        n_op * opp_any_viable_open * role_rel_share,
        n_op * opp_any_viable_open * role_avail_pick_share,
        n_op * opp_comf_open_logn,
        n_op * opp_rem_pool_share,
        n_op * opp_any_viable_open * opp_inv_scarc,
        n_op * opp_any_viable_open * opp_pk,
        n_ob * my_any_viable_open * g_r2,
        n_ob * my_comf_open_logn,
        n_ob * my_rem_pool_share,
        n_ob * my_any_viable_open * g_bn,
        n_ob * my_any_viable_open * my_ba,
    ]


def _weighted_auc_sorted(y_ord: np.ndarray, group_ids: np.ndarray, n_groups: int, sw_ord: np.ndarray) -> float:
    w_pos = np.bincount(group_ids, weights=sw_ord * y_ord, minlength=n_groups)
    w_neg = np.bincount(group_ids, weights=sw_ord * (1 - y_ord), minlength=n_groups)
    tot_pos = w_pos.sum()
    tot_neg = w_neg.sum()
    if tot_pos <= 0.0 or tot_neg <= 0.0:
        return float("nan")
    cum_pos_before = np.cumsum(w_pos) - w_pos
    concordant = np.sum(w_neg * (cum_pos_before + 0.5 * w_pos))
    return float(concordant / (tot_pos * tot_neg))


def fast_series_bootstrap_diff(
    y_true: np.ndarray,
    p_model: np.ndarray,
    p_base: np.ndarray,
    series_ids: list[str],
    metric: str = "auc",
    n_boot: int = 2000,
    seed: int = 42,
) -> tuple[float, float, float]:
    rng = np.random.default_rng(seed)
    uniq_s, s_inv = np.unique(series_ids, return_inverse=True)
    n_s = len(uniq_s)
    y_arr = np.asarray(y_true, dtype=np.int32)

    if metric in ("logloss", "brier"):
        eps = 1e-15
        pm = np.clip(p_model, eps, 1.0 - eps)
        pb = np.clip(p_base, eps, 1.0 - eps)
        if metric == "logloss":
            lm = -(y_arr * np.log(pm) + (1 - y_arr) * np.log(1.0 - pm))
            lb = -(y_arr * np.log(pb) + (1 - y_arr) * np.log(1.0 - pb))
        else:
            lm = (pm - y_arr) ** 2
            lb = (pb - y_arr) ** 2
        s_diff = np.bincount(s_inv, weights=(lm - lb), minlength=n_s)
        s_cnt = np.bincount(s_inv, minlength=n_s).astype(np.float64)
        W = rng.multinomial(n_s, np.full(n_s, 1.0 / n_s), size=n_boot).astype(np.float64)
        diffs = (W @ s_diff) / (W @ s_cnt)
        return float(np.mean(diffs)), float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))

    def prep(p: np.ndarray):
        order = np.argsort(-p, kind="mergesort")
        p_ord = p[order]
        y_ord = y_arr[order]
        s_ord = s_inv[order]
        diff_mask = np.empty(len(p_ord), dtype=bool)
        diff_mask[0] = True
        diff_mask[1:] = p_ord[1:] != p_ord[:-1]
        gids = np.cumsum(diff_mask) - 1
        return y_ord, s_ord, gids, int(gids[-1]) + 1

    ym, sm, gm, ngm = prep(p_model)
    yb, sb, gb, ngb = prep(p_base)

    unit = np.ones(len(y_arr), dtype=np.float64)
    assert abs(_weighted_auc_sorted(ym, gm, ngm, unit) - roc_auc_score(y_arr, p_model)) < 1e-10
    assert abs(_weighted_auc_sorted(yb, gb, ngb, unit) - roc_auc_score(y_arr, p_base)) < 1e-10

    W = rng.multinomial(n_s, np.full(n_s, 1.0 / n_s), size=n_boot).astype(np.float64)
    diffs = []
    for b in range(n_boot):
        wb = W[b]
        am = _weighted_auc_sorted(ym, gm, ngm, wb[sm])
        ab = _weighted_auc_sorted(yb, gb, ngb, wb[sb])
        if not (math.isnan(am) or math.isnan(ab)):
            diffs.append(am - ab)
    arr = np.asarray(diffs, dtype=np.float64)
    return float(np.mean(arr)), float(np.percentile(arr, 2.5)), float(np.percentile(arr, 97.5))


def compute_ece(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> tuple[float, list[dict[str, Any]]]:
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    bins = []
    for b in range(n_bins):
        lo, hi = edges[b], edges[b + 1]
        mask = (y_prob >= lo) & (y_prob < hi) if b < n_bins - 1 else (y_prob >= lo) & (y_prob <= hi)
        cnt = int(np.sum(mask))
        if cnt > 0:
            mp = float(np.mean(y_prob[mask]))
            ma = float(np.mean(y_true[mask]))
            gap = abs(mp - ma)
            ece += (cnt / n) * gap
        else:
            mp, ma, gap = float("nan"), float("nan"), float("nan")
        bins.append({"lo": float(lo), "hi": float(hi), "n": cnt, "pred": mp, "actual": ma, "gap": gap})
    return float(ece), bins


def _platt_calibrate(p_oof: np.ndarray, y_oof: np.ndarray, p_te: np.ndarray) -> tuple[np.ndarray, float, float]:
    eps = 1e-6
    z_oof = logit(np.clip(p_oof, eps, 1.0 - eps)).reshape(-1, 1)
    z_te = logit(np.clip(p_te, eps, 1.0 - eps)).reshape(-1, 1)
    cal = LogisticRegression(C=100.0, max_iter=1000)
    cal.fit(z_oof, y_oof)
    p_cal = cal.predict_proba(z_te)[:, 1]
    return p_cal, float(cal.coef_[0, 0]), float(cal.intercept_[0])


def fit_and_predict_models(
    X_tr: np.ndarray,
    y_tr: np.ndarray,
    sids_tr: list[str],
    X_te: np.ndarray,
    g_pb_idx: int,
):
    gkf = GroupKFold(n_splits=5)
    folds = list(gkf.split(X_tr, y_tr, groups=sids_tr))

    base_sc = StandardScaler()
    base_clf = LogisticRegression(C=1.0, max_iter=1000)
    base_clf.fit(base_sc.fit_transform(X_tr[:, [g_pb_idx]]), y_tr)
    p_base_te = base_clf.predict_proba(base_sc.transform(X_te[:, [g_pb_idx]]))[:, 1]

    best_c, best_lr_ll, best_lr_oof = 0.1, 1e9, None
    for c_val in (0.01, 0.05, 0.2, 1.0):
        oof = np.zeros(len(y_tr), dtype=np.float64)
        for tr_i, va_i in folds:
            sc = StandardScaler()
            clf = LogisticRegression(C=c_val, max_iter=2000)
            clf.fit(sc.fit_transform(X_tr[tr_i]), y_tr[tr_i])
            oof[va_i] = clf.predict_proba(sc.transform(X_tr[va_i]))[:, 1]
        ll = log_loss(y_tr, oof)
        if ll < best_lr_ll:
            best_lr_ll, best_c, best_lr_oof = ll, c_val, oof

    lr_sc = StandardScaler()
    lr_clf = LogisticRegression(C=best_c, max_iter=2000)
    lr_clf.fit(lr_sc.fit_transform(X_tr), y_tr)
    p_lr_raw_te = lr_clf.predict_proba(lr_sc.transform(X_te))[:, 1]
    p_lr_te, lr_a, lr_b = _platt_calibrate(best_lr_oof, y_tr, p_lr_raw_te)

    best_cfg, best_lgb_ll, best_lgb_oof, best_lgb_iter = None, 1e9, None, 250
    for max_d, num_l, min_c, lr_rate in ((4, 15, 100, 0.03), (5, 23, 120, 0.03), (4, 15, 160, 0.03)):
        oof = np.zeros(len(y_tr), dtype=np.float64)
        iters = []
        for tr_i, va_i in folds:
            m = lgb.LGBMClassifier(
                objective="binary",
                n_estimators=1000,
                learning_rate=lr_rate,
                max_depth=max_d,
                num_leaves=num_l,
                min_child_samples=min_c,
                subsample=0.8,
                subsample_freq=1,
                colsample_bytree=0.75,
                reg_alpha=2.0,
                reg_lambda=12.0,
                random_state=42,
                n_jobs=1,
                verbose=-1,
            )
            m.fit(
                X_tr[tr_i],
                y_tr[tr_i],
                eval_set=[(X_tr[va_i], y_tr[va_i])],
                callbacks=[lgb.early_stopping(50, verbose=False)],
            )
            oof[va_i] = m.predict_proba(X_tr[va_i])[:, 1]
            iters.append(max(50, int(m.best_iteration_ or 200)))
        ll = log_loss(y_tr, oof)
        if ll < best_lgb_ll:
            best_lgb_ll = ll
            best_cfg = (max_d, num_l, min_c, lr_rate)
            best_lgb_oof = oof
            best_lgb_iter = int(round(np.mean(iters)))

    max_d, num_l, min_c, lr_rate = best_cfg
    lgb_full = lgb.LGBMClassifier(
        objective="binary",
        n_estimators=best_lgb_iter,
        learning_rate=lr_rate,
        max_depth=max_d,
        num_leaves=num_l,
        min_child_samples=min_c,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.75,
        reg_alpha=2.0,
        reg_lambda=12.0,
        random_state=42,
        n_jobs=1,
        verbose=-1,
    )
    lgb_full.fit(X_tr, y_tr)
    p_lgb_raw_te = lgb_full.predict_proba(X_te)[:, 1]
    p_lgb_te, lgb_a, lgb_b = _platt_calibrate(best_lgb_oof, y_tr, p_lgb_raw_te)

    eps = 1e-6
    Z_oof = np.column_stack([logit(np.clip(best_lr_oof, eps, 1.0 - eps)), logit(np.clip(best_lgb_oof, eps, 1.0 - eps))])
    Z_te = np.column_stack([logit(np.clip(p_lr_raw_te, eps, 1.0 - eps)), logit(np.clip(p_lgb_raw_te, eps, 1.0 - eps))])
    stack = LogisticRegression(C=10.0, max_iter=1000)
    stack.fit(Z_oof, y_tr)
    p_ens_te = stack.predict_proba(Z_te)[:, 1]
    w_lr_s, w_lgb_s = float(stack.coef_[0, 0]), float(stack.coef_[0, 1])

    meta = {
        "best_c": best_c,
        "best_lgb_cfg": best_cfg,
        "best_lgb_iter": best_lgb_iter,
        "lr_platt": (lr_a, lr_b),
        "lgb_platt": (lgb_a, lgb_b),
        "stack_weights": (w_lr_s, w_lgb_s, float(stack.intercept_[0])),
        "lr_clf": lr_clf,
        "lgb_full": lgb_full,
    }
    return {
        "Baseline: Global PB Only": p_base_te,
        "Model 1: Logistic Reg (L2)": p_lr_te,
        "Model 2: LightGBM": p_lgb_te,
        "Model 3: LR + LGBM Ensemble": p_ens_te,
    }, meta


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Experiment 1: Pick Survival Benchmark (58-feat Research Ensemble + 18-feat Deployed Service LR)"
    )
    parser.add_argument("--cache", type=str, default=None, help="Path to lol_745_extracted.json")
    parser.add_argument("--n-boot", type=int, default=2000, help="Series-clustered bootstrap resamples (default: 2000)")
    parser.add_argument("--out-json", type=str, default=None, help="Optional path to save structured JSON summary")
    args = parser.parse_args()

    cache_path = resolve_cache_path(args.cache)
    n_boot = args.n_boot
    all_series = json.loads(cache_path.read_text(encoding="utf-8"))
    valid = [s for s in all_series if s["valid"] and s["games"]]
    valid.sort(key=lambda s: (s["scheduled_start"], str(s["series_id"])))

    # 1. Fit the ACTUAL deployed 18-feature service model strictly on 2025 (< 2026-01-01)
    svc_trained = FearlessCommandEngine()
    svc_trained.fit_from_cache(cache_path, cutoff_date="2026-01-01")
    svc_scaler = svc_trained.surv_scaler
    svc_clf = svc_trained.surv_clf
    assert svc_scaler is not None and svc_clf is not None, "Deployed service survival model failed to fit on 2025."

    # 2. Walk chronologically through 2025 -> 2026 with BOTH the 58-feature research tracker
    #    and a clean causal FearlessCommandEngine state tracker (using frozen 2025 svc_clf on 2026!)
    eng = StrictCausalEngine()
    tracker = CausalDraftTracker(global_window=120, short_window=40, team_window=30, player_window=40)
    svc_walk = FearlessCommandEngine()
    svc_walk.surv_scaler = svc_scaler
    svc_walk.surv_clf = svc_clf

    rows_2025 = []
    rows_2026 = []
    svc_probs_2026: list[float] = []
    games_processed = 0
    canonical_20_games = 0
    censored_actual_cnt = 0
    censored_myban_cnt = 0

    case_study_champs = ["Corki", "Aurora", "Jayce", "Braum", "Ziggs", "Jhin", "Cassiopeia", "Nautilus"]
    case_study_data = None

    for s in valid:
        yr = s["scheduled_start"][:4]
        sched = s["scheduled_start"]
        sid = str(s["series_id"])
        locked_before: set[str] = set()

        for g in sorted(s["games"], key=lambda x: x["game_number"]):
            if len(g["teams"]) != 2 or any(len(t["players"]) != 5 for t in g["teams"]):
                continue
            blue = next((t for t in g["teams"] if t["side"] == "blue"), g["teams"][0])
            red = next((t for t in g["teams"] if t["side"] == "red"), g["teams"][1])

            draft = sorted(g.get("draft", []), key=lambda x: x["seq"])
            pat = "".join("B" if a["type"] == "ban" else "P" for a in draft)
            is_canonical = len(draft) == 20 and pat == CANONICAL_PATTERN

            if is_canonical:
                canonical_20_games += 1
                blue_has_fp = 1 if draft[6]["team_id"] == blue["team_id"] else 0

                b_role_pid = assign_roster_roles_causal(eng, blue["players"])
                r_role_pid = assign_roster_roles_causal(eng, red["players"])

                # Pre-game causal rosters for deployed 18-feature FearlessCommandEngine
                b_pre_svc = svc_walk.infer_roles_pregame(blue["players"])
                r_pre_svc = svc_walk.infer_roles_pregame(red["players"])
                b_roster_svc = {r: p["player_id"] for p, r in zip(blue["players"], b_pre_svc)}
                r_roster_svc = {r: p["player_id"] for p, r in zip(red["players"], r_pre_svc)}

                for i, act in enumerate(draft):
                    if act["type"] != "pick":
                        continue
                    my_tid = act["team_id"]
                    next_i = None
                    for j in range(i + 1, 20):
                        if draft[j]["type"] == "pick" and draft[j]["team_id"] == my_tid:
                            next_i = j
                            break
                    if next_i is None:
                        continue

                    opp_acts = [draft[j] for j in range(i + 1, next_i) if draft[j]["team_id"] != my_tid]
                    if not opp_acts:
                        continue

                    ctx = build_turn_context(
                        eng, tracker, draft, i, next_i, blue, red,
                        b_role_pid, r_role_pid, locked_before, g["game_number"], blue_has_fp,
                    )

                    if sid == "2796222" and g["game_number"] == 4 and act["seq"] == 9:
                        cs_rows = []
                        opp_taken_ch = {x["champion"]: (x["seq"], x["type"]) for x in opp_acts}
                        for ch in case_study_champs:
                            fv = extract_candidate_features(eng, tracker, ctx, ch)
                            if ch == act["champion"]:
                                outcome = f"C9 LOCKED @ seq {act['seq']}"
                            elif ch in opp_taken_ch:
                                tseq, ttype = opp_taken_ch[ch]
                                outcome = f"FLY {ttype.upper()} @ seq {tseq} (LOST)"
                            else:
                                outcome = "SURVIVED to seq 12"
                            cs_rows.append({"champion": ch, "features": fv, "outcome": outcome})
                        case_study_data = {
                            "scheduled_start": sched,
                            "seq": act["seq"],
                            "next_seq": draft[next_i]["seq"],
                            "opp_open": ctx["opp_open"].copy(),
                            "my_open": ctx["my_open"].copy(),
                            "rows": cs_rows,
                        }

                    if games_processed >= WARMUP_GAMES and yr in ("2025", "2026"):
                        top15 = ctx["avail_sorted"][:TOP_K_CANDIDATES]
                        c_actual = act["champion"]
                        my_intervening_bans = {
                            draft[j]["champion"]
                            for j in range(i + 1, next_i)
                            if draft[j]["team_id"] == my_tid and draft[j]["type"] == "ban"
                        }
                        opp_removed = {x["champion"] for x in opp_acts}
                        phase = "R1" if act["seq"] in (7, 9) else ("Cross-Phase" if act["seq"] in (11, 12) else "R2")

                        my_is_blue = my_tid == blue["team_id"]
                        my_r_svc = b_roster_svc if my_is_blue else r_roster_svc
                        opp_r_svc = r_roster_svc if my_is_blue else b_roster_svc
                        opp_tid = red["team_id"] if my_is_blue else blue["team_id"]

                        for ch in top15:
                            if ch == c_actual:
                                censored_actual_cnt += 1
                                continue
                            if ch in my_intervening_bans:
                                censored_myban_cnt += 1
                                continue
                            survived = 0 if ch in opp_removed else 1
                            fv = extract_candidate_features(eng, tracker, ctx, ch)
                            rec = {
                                "series_id": sid,
                                "scheduled_start": sched,
                                "game_number": g["game_number"],
                                "seq": act["seq"],
                                "phase": phase,
                                "champion": ch,
                                "y": survived,
                                "x": fv,
                            }
                            if yr == "2025":
                                rows_2025.append(rec)
                            else:
                                rows_2026.append(rec)
                                sf_18 = svc_walk.extract_survival_features(
                                    ch,
                                    act["seq"],
                                    my_tid,
                                    opp_tid,
                                    my_r_svc,
                                    opp_r_svc,
                                    ctx["my_picks_so_far"],
                                    ctx["opp_picks_so_far"],
                                    ctx["already_used"],
                                    g["game_number"],
                                    blue_has_fp,
                                )
                                svc_probs_2026.append(svc_walk.predict_survival_prob(sf_18))

            # Strictly POST-GAME updates
            b_post = eng.recover_roles_postgame(blue["players"])
            r_post = eng.recover_roles_postgame(red["players"])
            eng.update_after_game(blue, red, b_post, r_post, g["duration_sec"])
            tracker.update_after_game(g, blue, red)

            b_post_svc = svc_walk.recover_roles_postgame(blue["players"])
            r_post_svc = svc_walk.recover_roles_postgame(red["players"])
            svc_walk.update_after_game(blue, red, b_post_svc, r_post_svc, g)

            for t in (blue, red):
                for p in t["players"]:
                    locked_before.add(p["champion"])
            games_processed += 1

    g_pb_idx = FEATURE_NAMES.index("global_recent_pb_rate")
    X_tr = np.array([r["x"] for r in rows_2025], dtype=np.float64)
    y_tr = np.array([r["y"] for r in rows_2025], dtype=np.int32)
    sids_tr = [r["series_id"] for r in rows_2025]
    X_te = np.array([r["x"] for r in rows_2026], dtype=np.float64)
    y_te = np.array([r["y"] for r in rows_2026], dtype=np.int32)
    sids_te = [r["series_id"] for r in rows_2026]
    p_svc = np.asarray(svc_probs_2026, dtype=np.float64)

    print("=" * 128)
    print("EXPERIMENT 1: PICK SURVIVAL PROBABILITY — STRICT ZERO-LEAKAGE CAUSAL BACKTEST (2025 -> 2026)")
    print("=" * 128)
    print(f"Total valid games walked         : {games_processed} (canonical 20-step drafts: {canonical_20_games})")
    print(f"Warm-up games excluded from train: {WARMUP_GAMES}")
    print(f"Right-censored obs excluded      : c_actual={censored_actual_cnt}, my_phase2_bans={censored_myban_cnt}")
    print(f"2025 Train rows (uncensored)     : n={len(y_tr):,} ({len(set(sids_tr))} series) | Survival={100*y_tr.mean():.2f}%")
    print(f"2026 OOS Test rows (uncensored)  : n={len(y_te):,} ({len(set(sids_te))} series) | Survival={100*y_te.mean():.2f}%")

    preds, meta = fit_and_predict_models(X_tr, y_tr, sids_tr, X_te, g_pb_idx)
    preds["Deployed Service LR (18-feat)"] = p_svc

    p_base = preds["Baseline: Global PB Only"]
    print(f"\n=== 1. OVERALL 2026 OUT-OF-SAMPLE BACKTEST (n={len(y_te):,}, {len(set(sids_te))} series) ===")
    hdr = f"{'Model':30s} | {'AUC':6s} | {'dAUC vs Base [95% CI]':25s} | {'Brier':6s} | {'LogLoss':7s} | {'dLogL vs Base [95% CI]':25s} | {'ECE(10)':7s} | {'ECE(5)':6s}"
    print(hdr)
    print("-" * len(hdr))
    overall_json = {}
    for name, p in preds.items():
        auc = float(roc_auc_score(y_te, p))
        br = float(brier_score_loss(y_te, p))
        ll = float(log_loss(y_te, p))
        ece10, _ = compute_ece(y_te, p, n_bins=10)
        ece5, _ = compute_ece(y_te, p, n_bins=5)
        if name == "Baseline: Global PB Only":
            da_s = "          (ref)          "
            dl_s = "          (ref)          "
            ma, loa, hia = 0.0, 0.0, 0.0
        else:
            ma, loa, hia = fast_series_bootstrap_diff(y_te, p, p_base, sids_te, metric="auc", n_boot=n_boot, seed=42)
            ml, lol, hil = fast_series_bootstrap_diff(y_te, p, p_base, sids_te, metric="logloss", n_boot=n_boot, seed=42)
            da_s = f"{ma:+.4f} [{loa:+.4f}, {hia:+.4f}]"
            dl_s = f"{ml:+.4f} [{lol:+.4f}, {hil:+.4f}]"
        print(f"{name:30s} | {auc:.4f} | {da_s:25s} | {br:.4f} | {ll:.4f}  | {dl_s:25s} | {ece10:.4f}  | {ece5:.4f}")
        overall_json[name] = {
            "auc": round(auc, 4),
            "delta_auc_boot": round(ma, 4),
            "delta_auc_ci95": [round(loa, 4), round(hia, 4)],
            "brier": round(br, 4),
            "logloss": round(ll, 4),
            "ece_10bin": round(ece10, 4),
        }

    # Subgroup table
    print("\n=== 2. 2026 OUT-OF-SAMPLE PERFORMANCE BY DRAFT PHASE & FEARLESS DEPTH ===")
    splits = [
        ("Round 1 (seq 7, 9: before P2 bans)", np.array([r["phase"] == "R1" for r in rows_2026])),
        ("Cross-Phase (seq 11, 12: spans P2 bans)", np.array([r["phase"] == "Cross-Phase" for r in rows_2026])),
        ("Round 2 (seq 17: after P2 bans)", np.array([r["phase"] == "R2" for r in rows_2026])),
        ("Deep Fearless (Games 3-5)", np.array([r["game_number"] >= 3 for r in rows_2026])),
    ]
    shdr = f"{'Subgroup':40s} | {'N':6s} | {'Base AUC':8s} | {'Svc18 AUC':9s} | {'Ens58 AUC':9s} | {'Ens dAUC vs Base [95% CI]':25s} | {'Ens ECE':7s}"
    print(shdr)
    print("-" * len(shdr))
    p_ens = preds["Model 3: LR + LGBM Ensemble"]
    subgroups_json = []
    for label, mask in splits:
        idx = np.where(mask)[0]
        yt = y_te[idx]
        s_sub = [sids_te[k] for k in idx]
        a_b = float(roc_auc_score(yt, p_base[idx]))
        a_s18 = float(roc_auc_score(yt, p_svc[idx]))
        a_en = float(roc_auc_score(yt, p_ens[idx]))
        m, lo, hi = fast_series_bootstrap_diff(yt, p_ens[idx], p_base[idx], s_sub, metric="auc", n_boot=n_boot, seed=42)
        ece_e, _ = compute_ece(yt, p_ens[idx], n_bins=10)
        print(f"{label:40s} | {len(idx):6d} | {a_b:8.4f} | {a_s18:9.4f} | {a_en:9.4f} | {m:+.4f} [{lo:+.4f}, {hi:+.4f}] | {ece_e:7.4f}")
        subgroups_json.append(
            {"name": label, "n": int(len(idx)), "base_auc": round(a_b, 4), "svc18_auc": round(a_s18, 4), "ens_auc": round(a_en, 4), "delta": round(m, 4)}
        )

    # 10-bin Calibration Table (Research Ensemble)
    ece10, bins10 = compute_ece(y_te, p_ens, n_bins=10)
    non_empty_bins = [b for b in bins10 if b["n"] > 0]
    total_binned = sum(b["n"] for b in non_empty_bins)
    print(
        f"\n=== 3. 10-BIN CALIBRATION TABLE — RESEARCH ENSEMBLE | ECE(10) = {ece10:.4f} "
        f"| Non-empty bins = {len(non_empty_bins)} | Sum = {total_binned:,}/{len(y_te):,} ==="
    )
    print(f"{'Bin Range':12s} | {'Count':7s} | {'Mean Pred P(surv)':18s} | {'Empirical Surv%':16s} | {'|Pred - Emp|':12s}")
    print("-" * 76)
    cal_json = []
    for b in bins10:
        if b["n"] == 0:
            print(f"[{b['lo']:.1f}, {b['hi']:.1f}]   | {b['n']:7d} | {'-':>18s} | {'-':>16s} | {'-':>12s}")
        else:
            print(f"[{b['lo']:.1f}, {b['hi']:.1f}]   | {b['n']:7d} | {b['pred']:18.4f} | {b['actual']:16.4f} | {b['gap']:12.4f}")
            cal_json.append({"bin": f"{b['lo']:.1f}-{b['hi']:.1f}", "n": b["n"], "pred": round(b["pred"], 3), "emp": round(b["actual"], 3)})

    # Case study 2796222 G4 seq 9 (strictly pre-2025-06-15)
    if case_study_data is not None:
        print("\n" + "=" * 124)
        print("TASK 4: ICONIC CASE STUDY — C9 KIA vs FLYQUEST FINALS (Series 2796222, 2025-06-15) G4 seq 9 (Pre-Cutoff)")
        print("=" * 124)
        pre_rows = [r for r in rows_2025 if r["scheduled_start"] < "2025-06-15"]
        X_pre = np.array([r["x"] for r in pre_rows], dtype=np.float64)
        y_pre = np.array([r["y"] for r in pre_rows], dtype=np.int32)
        sids_pre = [r["series_id"] for r in pre_rows]
        X_cs = np.array([r["features"] for r in case_study_data["rows"]], dtype=np.float64)
        cs_preds, _ = fit_and_predict_models(X_pre, y_pre, sids_pre, X_cs, g_pb_idx)
        print(f"Pre-2025-06-15 Training Set: n={len(y_pre):,} uncensored rows across {len(set(sids_pre))} series")
        order = np.argsort(cs_preds["Model 3: LR + LGBM Ensemble"])
        print(f"{'Champion':12s} | {'Base P':7s} | {'LR58 P':7s} | {'LGBM P':7s} | {'Ens58 P':8s} | {'Actual Outcome (G4 seq 9-12)'}")
        print("-" * 82)
        for idx in order:
            row = case_study_data["rows"][idx]
            print(
                f"{row['champion']:12s} | {100*cs_preds['Baseline: Global PB Only'][idx]:6.1f}% | "
                f"{100*cs_preds['Model 1: Logistic Reg (L2)'][idx]:6.1f}% | "
                f"{100*cs_preds['Model 2: LightGBM'][idx]:6.1f}% | "
                f"{100*cs_preds['Model 3: LR + LGBM Ensemble'][idx]:7.1f}% | {row['outcome']}"
            )

    write_optional_json(
        args.out_json,
        {
            "n_test_rows": int(len(y_te)),
            "n_test_series": int(len(set(sids_te))),
            "overall_models": overall_json,
            "subgroups": subgroups_json,
            "calibration_bins_non_empty": cal_json,
            "calibration_sum": int(total_binned),
        },
    )


if __name__ == "__main__":
    main()
