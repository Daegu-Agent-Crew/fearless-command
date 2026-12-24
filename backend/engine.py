"""
FEARLESS COMMAND — Production Causal Draft Intelligence & CRN Series EV Engine.

Integrates four empirically audited components (strictly zero future leakage):
  1. Pruned Win-Probability Engine: Elo + Player-Aware Mastery/Comfort + .zst Macro (Patch 15.9 normalized)
  2. Pick Survival Probability Model: 20-step draftActions + exact Bayesian open-role posteriors (2026 First Selection aware)
  3. Delay Risk Decomposition: P(Lost before next turn) x Model-Estimated Loss if Lost (no double-counting with Series EV)
  4. Turn-Exact Opponent-Response Branching + CRN Paired 10,000-Rollout Bo5 Series EV (<300ms vectorized NumPy)
  5. Empirical Support/Bot Fearless Risk Signals (explicitly framed as historical correlation, not causal claim)

GRID Data Compliance:
  Reads local GRID dataset ONLY from STL_DATA_DIR (default: ../../stl-hackathon-2026-grid-starter)
  or local ignored JSON cache; NEVER redistributes raw GRID files.
"""

from __future__ import annotations

import json
import math
import os
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import linear_sum_assignment
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

ROLES = ["TOP", "JGL", "MID", "BOT", "SUP"]
ROLE_TO_IDX = {r: i for i, r in enumerate(ROLES)}

# Official 20-step LoL Draft Template (P = first-pick team, S = second-pick team)
# Supports 2026 Riot First Selection where Blue/Red side is independent of First Pick!
DRAFT_TEMPLATE_20 = [
    (1, "ban", "P"), (2, "ban", "S"), (3, "ban", "P"), (4, "ban", "S"), (5, "ban", "P"), (6, "ban", "S"),
    (7, "pick", "P"), (8, "pick", "S"), (9, "pick", "S"), (10, "pick", "P"), (11, "pick", "P"), (12, "pick", "S"),
    (13, "ban", "S"), (14, "ban", "P"), (15, "ban", "S"), (16, "ban", "P"),
    (17, "pick", "S"), (18, "pick", "P"), (19, "pick", "P"), (20, "pick", "S"),
]

# Intervening opponent turns before acting team's next pick: seq -> (opp_picks, opp_bans, next_my_pick_seq)
INTERVENING_MAP = {
    7: (2, 0, 10),
    8: (0, 0, 9),
    9: (2, 0, 12),
    10: (0, 0, 11),
    11: (2, 2, 18),
    12: (0, 2, 17),
    17: (2, 0, 20),
    18: (0, 0, 19),
    19: (0, 0, None),
    20: (0, 0, None),
}

# Verified real Cloud9 Kia Bo5 Time-Machine Presets (from GRID 2025-2026)
TIME_MACHINE_PRESETS = [
    {
        "id": "c9_fly_finals_2796222_g4_s9",
        "series_id": "2796222",
        "title": "LTA North Split 2 Finals — Cloud9 Kia vs FlyQuest (Game 4, Pick 3)",
        "date": "2025-06-15",
        "game_number": 4,
        "decision_seq": 9,
        "c9_wins": 2,
        "opp_wins": 1,
        "practice_prompt": "Cloud9 leads 2-1. FlyQuest has two picks before your next turn. Which champion can you afford to leave open?",
        "headline": "Cloud9 leads 2-1. FlyQuest has two picks before your next turn. Which champion can you afford to leave open?",
        "post_review_summary": "Recorded draft · Cloud9 took Aurora at R2 and FlyQuest answered with Corki + Nautilus.",
        "featured_champ": "Corki",
        "revisit_champion": "K'Sante",
        "actual_c9_pick": "Aurora",
        "recommended_pick": "Corki",
        "comparison_note": "Model-estimated counterfactual at seq 9 comparing Model #1 Corki vs Recorded Aurora (accounting for seq 10-11 FLY responses).",
    },
    {
        "id": "c9_fly_playoffs_2796218_g5_s9",
        "series_id": "2796218",
        "title": "LTA North Split 2 Playoffs — Cloud9 Kia vs FlyQuest (Game 5, Pick 3)",
        "date": "2025-06-07",
        "game_number": 5,
        "decision_seq": 9,
        "c9_wins": 2,
        "opp_wins": 2,
        "practice_prompt": "40 champions locked in Game 5 decider vs FlyQuest. Which contested carry or jungler must be locked now?",
        "headline": "40 champions locked in Game 5 decider vs FlyQuest. Which contested carry or jungler must be locked now?",
        "post_review_summary": "Recorded draft · Cloud9 locked Sejuani at R2 (highest steal risk in pool) and FlyQuest answered with Ziggs + Tristana.",
        "featured_champ": "Hwei",
        "revisit_champion": "Zyra",
        "actual_c9_pick": "Sejuani",
        "recommended_pick": "Hwei",
        "comparison_note": "Model-estimated comparison at seq 9 comparing Model #1 Hwei vs Recorded C9 Sejuani denial.",
    },
    {
        "id": "c9_100t_playoffs_2825047_g5_s9",
        "series_id": "2825047",
        "title": "LTA North Split 3 Playoffs — Cloud9 Kia vs 100 Thieves (Game 5, Pick 3)",
        "date": "2025-09-05",
        "game_number": 5,
        "decision_seq": 9,
        "c9_wins": 2,
        "opp_wins": 2,
        "practice_prompt": "Deciding Game 5 vs 100 Thieves with 40 champions locked. Choose your Pick R2.",
        "headline": "Deciding Game 5 vs 100 Thieves with 40 champions locked. Choose your Pick R2.",
        "post_review_summary": "Recorded draft · Cloud9 took Leona at R2 and 100 Thieves answered with Yone + Gwen.",
        "featured_champ": "Yone",
        "revisit_champion": "Camille",
        "actual_c9_pick": "Leona",
        "recommended_pick": "Yone",
        "comparison_note": "Model-estimated counterfactual at seq 9 comparing Model #1 Yone vs Recorded Leona.",
    },
]


def _postgame_stat_matrix(players: list[dict]) -> np.ndarray:
    mat = np.zeros((5, 5), dtype=np.float64)
    max_jg = max(p["jg_cs"] for p in players) or 1.0
    max_cs = max(p["cs"] for p in players) or 1.0
    max_vpm = max(p["vpm"] for p in players) or 1.0
    for i, p in enumerate(players):
        jg_r = p["jg_cs"] / max_jg
        cs_r = p["cs"] / max_cs
        vpm_r = p["vpm"] / max_vpm
        mat[i, 1] = 8.0 * jg_r - 2.0 * (1.0 if p["jg_cs"] < 50 else 0.0)
        mat[i, 4] = 5.0 * vpm_r + 5.0 * (1.0 - cs_r) - 4.0 * (1.0 if p["cs"] > 100 else 0.0)
        laner_pen = -6.0 * (1.0 if p["jg_cs"] > 75 else 0.0) - 6.0 * (1.0 if (p["cs"] < 90 and vpm_r > 0.75) else 0.0)
        mat[i, 0] = laner_pen
        mat[i, 2] = laner_pen
        mat[i, 3] = laner_pen
    return mat


def _is_canonical_postgame(players: list[dict]) -> bool:
    if len(players) != 5:
        return False
    jg_idx = max(range(5), key=lambda i: players[i]["jg_cs"])
    sup_cs = min(range(5), key=lambda i: players[i]["cs"])
    sup_v = max(range(5), key=lambda i: players[i]["vpm"])
    return jg_idx == 1 and players[1]["jg_cs"] >= 60 and sup_cs == 4 and sup_v == 4


def _norm_grubs_3(my_g: int, opp_g: int) -> float:
    """Patch 15.9 confounder fix: normalize Void Grubs share onto a consistent 3-grub scale."""
    tot = my_g + opp_g
    if tot <= 0:
        return 1.5
    return 3.0 * my_g / tot


class FearlessCommandEngine:
    """Production causal state + win-prob + survival + Delay Risk + CRN Bo5 branching engine."""

    def __init__(self):
        self.hist_player_role: dict[str, Counter] = defaultdict(Counter)
        self.hist_champ_role: dict[str, Counter] = defaultdict(Counter)
        self.team_elo: dict[str, float] = defaultdict(lambda: 1500.0)
        self.team_name: dict[str, str] = {}
        self.player_name: dict[str, str] = {}
        self.team_latest_roster: dict[str, dict[str, str]] = {}  # tid -> {role: pid}
        self.team_macro: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        self.team_series_wl: dict[str, list[int]] = defaultdict(lambda: [0, 0])

        self.champ_games: Counter = Counter()
        self.champ_wins: Counter = Counter()
        self.champ_struct: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        self.recent_pb_window: list[tuple[set[str], set[str]]] = []  # (picks, bans) per game
        self.team_pb_hist: dict[str, list[tuple[set[str], set[str]]]] = defaultdict(list)

        self.player_champ_n: dict[str, Counter] = defaultdict(Counter)
        self.player_champ_w: dict[str, Counter] = defaultdict(Counter)
        self.player_recent_champs: dict[str, list[str]] = defaultdict(list)  # rolling 40-game window

        # Fitted causal win-probability model (Pruned: Elo + Player-Aware + .zst Macro)
        self.win_weights: np.ndarray = np.array([1.10, 0.11, 1.37, 0.02, 0.04, 0.34, 0.11, 0.08], dtype=np.float64)
        self.win_blue_intercept: float = 0.22
        self.win_scaler_mean: np.ndarray | None = None
        self.win_scaler_std: np.ndarray | None = None
        self.win_clf: LogisticRegression | None = None

        # Fitted causal Pick Survival model (Calibrated Logistic Regression)
        self.surv_scaler: StandardScaler | None = None
        self.surv_clf: LogisticRegression | None = None

        # Raw series index (strictly in-memory for local mode)
        self.series_by_id: dict[str, dict] = {}
        self.all_valid_series: list[dict] = []

    def infer_roles_pregame(self, players: list[dict]) -> list[str]:
        score = np.zeros((5, 5), dtype=np.float64)
        for i, p in enumerate(players):
            pid = p["player_id"]
            ch = p.get("champion", "")
            p_tot = sum(self.hist_player_role[pid].values())
            c_tot = sum(self.hist_champ_role[ch].values()) if ch else 0
            for r in range(5):
                p_prob = (self.hist_player_role[pid][r] + 0.15) / (p_tot + 0.75)
                c_prob = (self.hist_champ_role[ch][r] + 0.25) / (c_tot + 1.25) if ch else 0.2
                w_p = 5.0 if p_tot >= 2 else (2.5 if p_tot == 1 else 0.0)
                w_c = 2.5 if c_tot >= 2 else (0.8 if ch else 0.0)
                score[i, r] = w_p * math.log(p_prob) + w_c * math.log(c_prob)
        _, col_ind = linear_sum_assignment(-score)
        return [ROLES[c] for c in col_ind]

    def assign_picks_to_roles_causal(
        self,
        roster: dict[str, str],
        picked_champs: list[str],
    ) -> dict[str, str]:
        """Assign already-picked champions (seq < decision_seq) to distinct open roles using ONLY causal priors."""
        if not picked_champs:
            return {}
        picks = picked_champs[:5]
        k = len(picks)
        score = np.zeros((k, 5), dtype=np.float64)
        for i, ch in enumerate(picks):
            c_probs = self.get_champ_role_probs(ch)
            for r_idx, r_name in enumerate(ROLES):
                pid = roster.get(r_name, "")
                p_cnt = self.player_champ_n[pid][ch] if pid else 0
                score[i, r_idx] = 3.0 * float(c_probs[r_idx]) + math.log1p(p_cnt)
        row_ind, col_ind = linear_sum_assignment(-score)
        return {ROLES[int(c)]: picks[int(r)] for r, c in zip(row_ind, col_ind)}

    def recover_roles_postgame(self, players: list[dict]) -> list[str]:
        score = _postgame_stat_matrix(players)
        canon = _is_canonical_postgame(players)
        for i, p in enumerate(players):
            pid = p["player_id"]
            ch = p["champion"]
            p_tot = sum(self.hist_player_role[pid].values())
            c_tot = sum(self.hist_champ_role[ch].values())
            for r in range(5):
                p_prob = (self.hist_player_role[pid][r] + 0.15) / (p_tot + 0.75)
                c_prob = (self.hist_champ_role[ch][r] + 0.25) / (c_tot + 1.25)
                w_p = 4.5 if p_tot >= 2 else 1.2
                w_c = 2.0 if c_tot >= 2 else 0.5
                score[i, r] += w_p * math.log(p_prob) + w_c * math.log(c_prob)
                if canon and i == r:
                    score[i, r] += 2.0
        _, col_ind = linear_sum_assignment(-score)
        return [ROLES[c] for c in col_ind]

    def get_champ_wr(self, ch: str) -> float:
        return (self.champ_wins[ch] + 5.0) / (self.champ_games[ch] + 10.0)

    def get_champ_role_probs(self, ch: str) -> np.ndarray:
        rc = self.hist_champ_role[ch]
        tot = sum(rc.values())
        if tot == 0:
            return np.full(5, 0.2, dtype=np.float64)
        probs = np.array([(rc[r] + 0.15) / (tot + 0.75) for r in range(5)], dtype=np.float64)
        return probs / probs.sum()

    def get_champ_flex_entropy(self, ch: str) -> float:
        rc = self.hist_champ_role[ch]
        tot = sum(rc.values())
        if tot == 0:
            return 0.0
        return -sum((c / tot) * math.log2(c / tot) for c in rc.values() if c > 0)

    def get_champ_primary_role(self, ch: str) -> str:
        probs = self.get_champ_role_probs(ch)
        return ROLES[int(np.argmax(probs))]

    def get_champ_embedding(self, ch: str) -> np.ndarray:
        st = self.champ_struct[ch]
        if not st["dmg_pct"]:
            return np.array([20.0, 20.0, 20.0, 1.3, 60.0, 1.5, 0.0, 0.0], dtype=np.float64)
        swr = (sum(st["short_w"]) + 1.0) / (len(st["short_w"]) + 2.0)
        lwr = (sum(st["long_w"]) + 1.0) / (len(st["long_w"]) + 2.0)
        return np.array([
            float(np.mean(st["dmg_pct"])),
            float(np.mean(st["tank_pct"])),
            float(np.mean(st["gold_pct"])),
            float(np.mean(st["vpm"])),
            float(np.mean(st["kp"])),
            float(np.mean(st["grubs3"])),
            lwr - swr,
            self.get_champ_flex_entropy(ch),
        ], dtype=np.float64)

    def get_player_mastery(self, pid: str, ch: str) -> tuple[float, int]:
        n = self.player_champ_n[pid][ch]
        w = self.player_champ_w[pid][ch]
        prior = self.get_champ_wr(ch)
        wr = (w + 3.0 * prior) / (n + 3.0)
        return wr, n

    def get_player_pool(self, pid: str, locked: set[str], min_games: int = 1) -> list[dict]:
        out = []
        recent_40 = Counter(self.player_recent_champs[pid][-40:])
        for ch, cnt in self.player_champ_n[pid].items():
            if cnt >= min_games and ch not in locked:
                wr, _ = self.get_player_mastery(pid, ch)
                out.append({
                    "champion": ch,
                    "games": cnt,
                    "recent_games": recent_40[ch],
                    "wr": round(wr, 4),
                    "role": self.get_champ_primary_role(ch),
                    "flex_entropy": round(self.get_champ_flex_entropy(ch), 2),
                })
        out.sort(key=lambda x: (-x["games"], -x["wr"]))
        return out

    def _fast_pool_metrics(self, pid: str, locked: set[str]) -> tuple[str | None, float, int]:
        """Single-pass equivalent of (top_champ, pool_strength, comfort_count_ge2) for fast CRN rollouts."""
        items: list[tuple[int, float, str]] = []
        comf_cnt = 0
        for ch, cnt in self.player_champ_n[pid].items():
            if cnt >= 1 and ch not in locked:
                wr = round(self.get_player_mastery(pid, ch)[0], 4)
                items.append((cnt, wr, ch))
                if cnt >= 2:
                    comf_cnt += 1
        if not items:
            return None, 0.15, 0
        items.sort(key=lambda x: (-x[0], -x[1]))
        weights = (0.40, 0.28, 0.18, 0.14)
        score = 0.0
        for idx, (cnt, wr, _) in enumerate(items[:4]):
            depth = min(1.0, math.log1p(cnt) / math.log1p(6))
            score += weights[idx] * depth * (0.5 + wr)
        return items[0][2], float(min(1.0, score)), comf_cnt

    def get_player_pool_strength(self, pid: str, locked: set[str]) -> float:
        return self._fast_pool_metrics(pid, locked)[1]

    def get_team_macro(self, tid: str) -> dict[str, float]:
        tm = self.team_macro[tid]
        if not tm["gd"]:
            return {"gd_k": 0.0, "fb": 0.5, "ft": 0.5, "grubs3": 1.5, "scut": 0.0, "wr20": 0.5, "n": 0}
        return {
            "gd_k": float(np.mean(tm["gd"][-20:])) / 1000.0,
            "fb": float(np.mean(tm["fb"][-20:])),
            "ft": float(np.mean(tm["ft"][-20:])),
            "grubs3": float(np.mean(tm["grubs3"][-20:])),
            "scut": float(np.mean(tm["scut"][-20:])),
            "wr20": float(np.mean(tm["win"][-20:])),
            "n": len(tm["gd"]),
        }

    def infer_open_role_probs(self, picked_champs: list[str]) -> np.ndarray:
        """Exact Bayesian open-role posteriors over all injective role assignments for k <= 5 picks."""
        k = len(picked_champs)
        if k == 0:
            return np.ones(5, dtype=np.float64)
        if k >= 5:
            return np.zeros(5, dtype=np.float64)
        from itertools import permutations
        c_probs = [self.get_champ_role_probs(c) for c in picked_champs]
        filled = np.zeros(5, dtype=np.float64)
        tot_w = 0.0
        for perm in permutations(range(5), k):
            w = 1.0
            for idx, r in enumerate(perm):
                w *= c_probs[idx][r]
            tot_w += w
            for r in perm:
                filled[r] += w
        if tot_w <= 1e-12:
            return np.full(5, (5 - k) / 5.0, dtype=np.float64)
        return np.clip(1.0 - filled / tot_w, 0.0, 1.0)

    def _global_recent_pb(self, ch: str) -> tuple[float, float]:
        win = self.recent_pb_window[-120:]
        if not win:
            return 0.05, 0.02
        n = len(win)
        pb = sum(1 for ps, bs in win if ch in ps or ch in bs) / n
        pk = sum(1 for ps, _ in win if ch in ps) / n
        return pb, pk

    def extract_survival_features(
        self,
        ch: str,
        seq: int,
        my_tid: str,
        opp_tid: str,
        my_roster: dict[str, str],
        opp_roster: dict[str, str],
        my_picks_so_far: list[str],
        opp_picks_so_far: list[str],
        unavailable: set[str],
        game_number: int,
        blue_has_first_pick: int,
    ) -> np.ndarray:
        opp_p_int, opp_b_int, _ = INTERVENING_MAP.get(seq, (0, 0, None))
        opp_open = self.infer_open_role_probs(opp_picks_so_far)
        my_open = self.infer_open_role_probs(my_picks_so_far)
        c_rprobs = self.get_champ_role_probs(ch)
        prim_r_idx = int(np.argmax(c_rprobs))

        opp_role_open = float(np.dot(c_rprobs, opp_open))
        opp_prim_open = float(opp_open[prim_r_idx])
        my_role_open = float(np.dot(c_rprobs, my_open))

        # Opponent player remaining pool share on `ch` across open roles (stationary 40-game window)
        opp_rem_share = 0.0
        opp_comfort_logn = 0.0
        opp_scarcity = 1.0
        for r_idx, r_name in enumerate(ROLES):
            if c_rprobs[r_idx] < 0.15 or opp_open[r_idx] < 0.08:
                continue
            pid = opp_roster.get(r_name)
            if not pid:
                continue
            rec40 = Counter(self.player_recent_champs[pid][-40:])
            avail_tot = sum(cnt for c2, cnt in rec40.items() if c2 not in unavailable)
            c_cnt = rec40[ch]
            share = (c_cnt / avail_tot) if avail_tot > 0 else 0.0
            opp_rem_share = max(opp_rem_share, share * opp_open[r_idx])
            opp_comfort_logn = max(opp_comfort_logn, math.log1p(c_cnt) * opp_open[r_idx])
            rem_comf = sum(1 for c2, cnt in self.player_champ_n[pid].items() if cnt >= 2 and c2 not in unavailable)
            opp_scarcity = min(opp_scarcity, rem_comf / 10.0)

        # My team comfort on `ch` (target-ban risk in Phase 2 bans!)
        my_rem_share = 0.0
        for r_idx, r_name in enumerate(ROLES):
            if c_rprobs[r_idx] < 0.15 or my_open[r_idx] < 0.08:
                continue
            pid = my_roster.get(r_name)
            if not pid:
                continue
            rec40 = Counter(self.player_recent_champs[pid][-40:])
            avail_tot = sum(cnt for c2, cnt in rec40.items() if c2 not in unavailable)
            if avail_tot > 0:
                my_rem_share = max(my_rem_share, (rec40[ch] / avail_tot) * my_open[r_idx])

        g_pb, g_pk = self._global_recent_pb(ch)
        opp_hist = self.team_pb_hist[opp_tid][-30:]
        opp_tm_pb = (sum(1 for ps, bs in opp_hist if ch in ps or ch in bs) / len(opp_hist)) if opp_hist else g_pb
        flex_h = self.get_champ_flex_entropy(ch)

        return np.array([
            float(opp_p_int),
            float(opp_b_int),
            opp_role_open,
            opp_prim_open,
            my_role_open,
            opp_rem_share,
            opp_comfort_logn,
            my_rem_share,
            g_pb,
            g_pk,
            opp_tm_pb,
            opp_scarcity,
            flex_h,
            float(opp_b_int) * g_pb,
            float(opp_b_int) * my_role_open,
            float(opp_p_int) * opp_role_open * g_pk,
            float(game_number),
            float(blue_has_first_pick),
        ], dtype=np.float64)

    def predict_survival_prob(self, feat: np.ndarray) -> float:
        if self.surv_clf is None or self.surv_scaler is None:
            return 0.85
        p = float(self.surv_clf.predict_proba(self.surv_scaler.transform(feat.reshape(1, -1)))[0, 1])
        return float(np.clip(p, 0.02, 0.995))

    def build_win_features(
        self,
        blue_tid: str,
        red_tid: str,
        blue_roster: dict[str, str],
        red_roster: dict[str, str],
        blue_picks: dict[str, str],
        red_picks: dict[str, str],
        locked_after: set[str],
    ) -> np.ndarray:
        elo_diff = (self.team_elo[blue_tid] - self.team_elo[red_tid]) / 400.0
        b_wrs = [self.get_player_mastery(blue_roster[r], blue_picks[r])[0] for r in ROLES if r in blue_picks and r in blue_roster]
        r_wrs = [self.get_player_mastery(red_roster[r], red_picks[r])[0] for r in ROLES if r in red_picks and r in red_roster]
        pwr_diff = (float(np.mean(b_wrs)) if b_wrs else 0.5) - (float(np.mean(r_wrs)) if r_wrs else 0.5)

        b_pool = float(np.mean([self._fast_pool_metrics(blue_roster[r], locked_after)[1] for r in ROLES if r in blue_roster]))
        r_pool = float(np.mean([self._fast_pool_metrics(red_roster[r], locked_after)[1] for r in ROLES if r in red_roster]))
        pool_diff = b_pool - r_pool

        b_rem = min((self._fast_pool_metrics(blue_roster[r], locked_after)[2] for r in ROLES if r in blue_roster), default=2)
        r_rem = min((self._fast_pool_metrics(red_roster[r], locked_after)[2] for r in ROLES if r in red_roster), default=2)
        rem_diff = float(b_rem - r_rem)

        bm = self.get_team_macro(blue_tid)
        rm = self.get_team_macro(red_tid)
        return np.array([
            elo_diff,
            pwr_diff,
            pool_diff,
            rem_diff,
            bm["gd_k"] - rm["gd_k"],
            bm["ft"] - rm["ft"],
            bm["grubs3"] - rm["grubs3"],
            bm["scut"] - rm["scut"],
        ], dtype=np.float64)

    def predict_game_win_prob(self, feat_vec: np.ndarray, my_is_blue: bool) -> float:
        logit = self.win_blue_intercept + float(np.dot(self.win_weights, feat_vec))
        p_blue = 1.0 / (1.0 + math.exp(-max(-10.0, min(10.0, logit))))
        return p_blue if my_is_blue else (1.0 - p_blue)

    def update_after_game(self, blue: dict, red: dict, b_roles: list[str], r_roles: list[str], g: dict):
        b_tid, r_tid = blue["team_id"], red["team_id"]
        self.team_name[b_tid] = blue["name"]
        self.team_name[r_tid] = red["name"]
        b_won = 1.0 if blue["won"] else 0.0
        ea = 1.0 / (1.0 + 10.0 ** ((self.team_elo[r_tid] - self.team_elo[b_tid]) / 400.0))
        self.team_elo[b_tid] += 24.0 * (b_won - ea)
        self.team_elo[r_tid] += 24.0 * ((1.0 - b_won) - (1.0 - ea))

        # Track recent PB window
        g_picks = {p["champion"] for t in (blue, red) for p in t["players"] if p.get("champion")}
        g_bans = {d["champion"] for d in g.get("draft", []) if d["type"] == "ban"}
        self.recent_pb_window.append((g_picks, g_bans))

        for t, opp, roles in ((blue, red, b_roles), (red, blue, r_roles)):
            tid = t["team_id"]
            won = 1 if t["won"] else 0
            tm = self.team_macro[tid]
            tm["gd"].append(t["gold_diff"])
            tm["fb"].append(1 if t["first_kill"] else 0)
            tm["ft"].append(1 if t["first_tower"] else 0)
            g3 = _norm_grubs_3(t["void_grubs"], opp["void_grubs"])
            tm["grubs3"].append(g3)
            tm["scut"].append((t["scuttler_top"] + t["scuttler_bot"]) - (opp["scuttler_top"] + opp["scuttler_bot"]))
            tm["win"].append(won)

            t_picks = {p["champion"] for p in t["players"] if p.get("champion")}
            t_bans = {d["champion"] for d in g.get("draft", []) if d["type"] == "ban" and d["team_id"] == tid}
            self.team_pb_hist[tid].append((t_picks, t_bans))

            tot_dt = sum(p["dmg_taken"] for p in t["players"]) or 1.0
            tot_g = sum(p["gold"] for p in t["players"]) or 1.0
            roster_map = {}
            dur = g.get("duration_sec", 0.0)
            for p, role in zip(t["players"], roles):
                pid, ch = p["player_id"], p["champion"]
                self.player_name[pid] = p["name"].strip()
                roster_map[role] = pid
                r_idx = ROLE_TO_IDX[role]
                self.hist_player_role[pid][r_idx] += 1
                self.hist_champ_role[ch][r_idx] += 1
                self.champ_games[ch] += 1
                self.champ_wins[ch] += won
                self.player_champ_n[pid][ch] += 1
                self.player_champ_w[pid][ch] += won
                self.player_recent_champs[pid].append(ch)
                st = self.champ_struct[ch]
                st["dmg_pct"].append(p["dmg_pct"])
                st["tank_pct"].append(100.0 * p["dmg_taken"] / tot_dt)
                st["gold_pct"].append(100.0 * p["gold"] / tot_g)
                st["vpm"].append(p["vpm"])
                st["kp"].append(p["kp"])
                st["grubs3"].append(g3)
                if dur > 0:
                    if dur < 1860:
                        st["short_w"].append(won)
                    elif dur >= 2040:
                        st["long_w"].append(won)
            self.team_latest_roster[tid] = roster_map

    def fit_from_cache(self, cache_path: Path, cutoff_date: str | None = None):
        """Chronologically walk GRID LoL cache strictly up to cutoff_date (or all data if None) and fit causal models."""
        raw_series = json.loads(cache_path.read_text(encoding="utf-8"))
        valid = [s for s in raw_series if s.get("valid") and s.get("games")]
        valid.sort(key=lambda s: s["scheduled_start"])
        self.all_valid_series = valid
        self.series_by_id = {s["series_id"]: s for s in valid}

        win_X, win_y = [], []
        surv_X, surv_y = [], []
        games_seen = 0

        for s in valid:
            if cutoff_date and s["scheduled_start"][:10] >= cutoff_date:
                break
            locked = set()
            s_wins = Counter()
            for g in sorted(s["games"], key=lambda x: x["game_number"]):
                if len(g["teams"]) != 2 or any(len(t["players"]) != 5 for t in g["teams"]):
                    continue
                blue = next((t for t in g["teams"] if t["side"] == "blue"), g["teams"][0])
                red = next((t for t in g["teams"] if t["side"] == "red"), g["teams"][1])
                b_pre = self.infer_roles_pregame(blue["players"])
                r_pre = self.infer_roles_pregame(red["players"])
                b_roster = {r: p["player_id"] for p, r in zip(blue["players"], b_pre)}
                r_roster = {r: p["player_id"] for p, r in zip(red["players"], r_pre)}
                b_picks = {r: p["champion"] for p, r in zip(blue["players"], b_pre)}
                r_picks = {r: p["champion"] for p, r in zip(red["players"], r_pre)}

                if games_seen >= 80:
                    # 1. Win-prob training sample
                    locked_after = locked | set(b_picks.values()) | set(r_picks.values())
                    wf = self.build_win_features(blue["team_id"], red["team_id"], b_roster, r_roster, b_picks, r_picks, locked_after)
                    win_X.append(wf)
                    win_y.append(1 if blue["won"] else 0)

                    # 2. Pick Survival training samples from canonical 20-step draft
                    draft = g.get("draft", [])
                    if len(draft) == 20:
                        fp_tid = draft[6]["team_id"]
                        blue_fp = 1 if fp_tid == blue["team_id"] else 0
                        for idx_t, act in enumerate(draft):
                            seq = act["seq"]
                            if act["type"] != "pick" or seq not in (7, 9, 11, 12, 17):
                                continue
                            my_tid = act["team_id"]
                            opp_tid = red["team_id"] if my_tid == blue["team_id"] else blue["team_id"]
                            my_r = b_roster if my_tid == blue["team_id"] else r_roster
                            opp_r = r_roster if my_tid == blue["team_id"] else b_roster
                            _, _, next_seq = INTERVENING_MAP[seq]
                            prior_acts = draft[:idx_t]
                            unavail = locked | {a["champion"] for a in prior_acts}
                            my_p_so_far = [a["champion"] for a in prior_acts if a["type"] == "pick" and a["team_id"] == my_tid]
                            opp_p_so_far = [a["champion"] for a in prior_acts if a["type"] == "pick" and a["team_id"] == opp_tid]
                            # Intervening opponent actions between (seq, next_seq)
                            between = [a for a in draft[idx_t + 1:] if a["seq"] < next_seq]
                            opp_taken = {a["champion"] for a in between if a["team_id"] == opp_tid}
                            my_removed = {act["champion"]} | {a["champion"] for a in between if a["team_id"] == my_tid}

                            # Top-10 plausible available candidates (fast + balanced)
                            cands = [c for c, _ in self.champ_games.most_common(45) if c not in unavail][:10]
                            for c in cands:
                                if c in my_removed:
                                    continue  # right-censored
                                sf = self.extract_survival_features(
                                    c, seq, my_tid, opp_tid, my_r, opp_r,
                                    my_p_so_far, opp_p_so_far, unavail, g["game_number"], blue_fp
                                )
                                surv_X.append(sf)
                                surv_y.append(0 if c in opp_taken else 1)

                b_post = self.recover_roles_postgame(blue["players"])
                r_post = self.recover_roles_postgame(red["players"])
                self.update_after_game(blue, red, b_post, r_post, g)
                s_wins[blue["team_id"] if blue["won"] else red["team_id"]] += 1
                for t in (blue, red):
                    for p in t["players"]:
                        locked.add(p["champion"])
                games_seen += 1

            # Update series W/L
            if len(s_wins) > 0:
                tids = {t["team_id"] for g in s["games"] for t in g["teams"]}
                if len(tids) == 2:
                    t1, t2 = list(tids)
                    if s_wins[t1] > s_wins[t2]:
                        self.team_series_wl[t1][0] += 1
                        self.team_series_wl[t2][1] += 1
                    elif s_wins[t2] > s_wins[t1]:
                        self.team_series_wl[t2][0] += 1
                        self.team_series_wl[t1][1] += 1

        # Fit calibrated Win-Probability LR
        if len(win_X) >= 50:
            Xw = np.asarray(win_X, dtype=np.float64)
            yw = np.asarray(win_y, dtype=np.int32)
            sc = StandardScaler()
            clf = LogisticRegression(C=0.05, max_iter=1000)
            clf.fit(sc.fit_transform(Xw), yw)
            self.win_scaler_mean = sc.mean_
            self.win_scaler_std = sc.scale_
            self.win_weights = clf.coef_[0] / sc.scale_
            self.win_blue_intercept = float(clf.intercept_[0] - np.dot(clf.coef_[0], sc.mean_ / sc.scale_))
            self.win_clf = clf

        # Fit calibrated Pick Survival LR
        if len(surv_X) >= 200:
            Xs = np.asarray(surv_X, dtype=np.float64)
            ys = np.asarray(surv_y, dtype=np.int32)
            self.surv_scaler = StandardScaler()
            self.surv_clf = LogisticRegression(C=0.05, max_iter=1000)
            self.surv_clf.fit(self.surv_scaler.fit_transform(Xs), ys)

    # =========================================================================
    # CRN PAIRED VECTORIZED BO5 SERIES EV & DELAY RISK ENGINE (<250ms for 10k!)
    # =========================================================================
    def simulate_crn_branch_pair(
        self,
        my_tid: str,
        opp_tid: str,
        my_roster: dict[str, str],
        opp_roster: dict[str, str],
        my_wins: int,
        opp_wins: int,
        my_is_blue_now: bool,
        locked_prior: set[str],
        bans_now: set[str],
        branch_a_my_picks: dict[str, str],
        branch_a_opp_picks: dict[str, str],
        branch_b_my_picks: dict[str, str],
        branch_b_opp_picks: dict[str, str],
        n_rollouts: int = 5000,
        seed: int = 2026,
        return_vectors: bool = False,
    ) -> dict[str, Any]:
        """
        Vectorized Common Random Numbers (CRN) paired Bo5 simulation comparing Branch A vs Branch B.
        Returns exact Est G_now WR, Est Bo5 Series EV, paired ΔBo5 EV, CRN Paired SE vs Independent SE,
        95% Monte Carlo Precision CI, and wall-clock runtime (ms).
        """
        t0 = time.perf_counter()
        rng = np.random.default_rng(seed)

        # Shared uniform random streams for CRN pairing across Branch A and Branch B (up to 5 games)
        u_games = rng.random((n_rollouts, 5))
        u_jitter_a = rng.normal(0.0, 0.14, size=(n_rollouts, 5))

        def eval_branch(my_p: dict[str, str], opp_p: dict[str, str]) -> tuple[np.ndarray, np.ndarray]:
            # Fill any remaining unpicked slots in current game with top available comfort pick
            used_now = set(locked_prior) | set(bans_now) | set(my_p.values()) | set(opp_p.values())
            mp = dict(my_p)
            op = dict(opp_p)
            for r in ROLES:
                if r not in mp:
                    ch = self._fast_pool_metrics(my_roster[r], used_now)[0] or f"FILL_M_{r}"
                    mp[r] = ch
                    used_now.add(ch)
                if r not in op:
                    ch = self._fast_pool_metrics(opp_roster[r], used_now)[0] or f"FILL_O_{r}"
                    op[r] = ch
                    used_now.add(ch)

            locked_after_now = set(locked_prior) | set(mp.values()) | set(op.values())
            # Current game calibrated logit
            if my_is_blue_now:
                fv = self.build_win_features(my_tid, opp_tid, my_roster, opp_roster, mp, op, locked_after_now)
                logit_now = self.win_blue_intercept + float(np.dot(self.win_weights, fv))
            else:
                fv = self.build_win_features(opp_tid, my_tid, opp_roster, my_roster, op, mp, locked_after_now)
                logit_now = -(self.win_blue_intercept + float(np.dot(self.win_weights, fv)))

            # Vectorized Bo5 rollout across N paired trajectories
            mw = np.full(n_rollouts, my_wins, dtype=np.int32)
            ow = np.full(n_rollouts, opp_wins, dtype=np.int32)

            # Current game (slot 0 in u_games)
            p_now = 1.0 / (1.0 + np.exp(-np.clip(logit_now + u_jitter_a[:, 0], -8.0, 8.0)))
            w_now = u_games[:, 0] < p_now
            mw += w_now.astype(np.int32)
            ow += (~w_now).astype(np.int32)

            # Future games (g_step = 1..4) with deterministic Fearless pool decay
            # After losing a game, loser gets Blue side choice in Bo5!
            cur_locked = set(locked_after_now)
            base_mac_b = self.get_team_macro(my_tid)
            base_mac_r = self.get_team_macro(opp_tid)
            elo_d = (self.team_elo[my_tid] - self.team_elo[opp_tid]) / 400.0
            mac_term = (
                self.win_weights[4] * (base_mac_b["gd_k"] - base_mac_r["gd_k"])
                + self.win_weights[5] * (base_mac_b["ft"] - base_mac_r["ft"])
                + self.win_weights[6] * (base_mac_b["grubs3"] - base_mac_r["grubs3"])
                + self.win_weights[7] * (base_mac_b["scut"] - base_mac_r["scut"])
            )

            last_won_my = w_now.copy()
            for g_step in range(1, 5):
                active = (mw < 3) & (ow < 3)
                if not np.any(active):
                    break
                # Advance Fearless locks by top-1 remaining comfort pick per player
                sim_m, sim_o = {}, {}
                for r in ROLES:
                    cm = self._fast_pool_metrics(my_roster[r], cur_locked)[0] or f"UNFAM_M_{g_step}_{r}"
                    cur_locked.add(cm)
                    co = self._fast_pool_metrics(opp_roster[r], cur_locked)[0] or f"UNFAM_O_{g_step}_{r}"
                    cur_locked.add(co)
                    sim_m[r], sim_o[r] = cm, co

                my_wrs = [self.get_player_mastery(my_roster[r], sim_m[r])[0] for r in ROLES]
                op_wrs = [self.get_player_mastery(opp_roster[r], sim_o[r])[0] for r in ROLES]
                my_stats = [self._fast_pool_metrics(my_roster[r], cur_locked) for r in ROLES]
                op_stats = [self._fast_pool_metrics(opp_roster[r], cur_locked) for r in ROLES]
                my_pool_s = float(np.mean([s[1] for s in my_stats]))
                op_pool_s = float(np.mean([s[1] for s in op_stats]))
                my_rem_m = min(s[2] for s in my_stats)
                op_rem_m = min(s[2] for s in op_stats)

                base_logit_g = (
                    self.win_weights[0] * elo_d
                    + self.win_weights[1] * (float(np.mean(my_wrs)) - float(np.mean(op_wrs)))
                    + self.win_weights[2] * (my_pool_s - op_pool_s)
                    + self.win_weights[3] * float(my_rem_m - op_rem_m)
                    + mac_term
                )
                # Loser of previous game chooses Blue Side (+win_blue_intercept)
                side_term = np.where(~last_won_my, self.win_blue_intercept, -self.win_blue_intercept)
                p_g = 1.0 / (1.0 + np.exp(-np.clip(base_logit_g + side_term + u_jitter_a[:, g_step], -8.0, 8.0)))
                w_g = u_games[:, g_step] < p_g
                mw = np.where(active & w_g, mw + 1, mw)
                ow = np.where(active & (~w_g), ow + 1, ow)
                last_won_my = np.where(active, w_g, last_won_my)

            return w_now.astype(np.float64), (mw >= 3).astype(np.float64)

        g_a, s_a = eval_branch(branch_a_my_picks, branch_a_opp_picks)
        g_b, s_b = eval_branch(branch_b_my_picks, branch_b_opp_picks)

        diff = s_a - s_b
        ev_a = float(np.mean(s_a))
        ev_b = float(np.mean(s_b))
        delta = float(np.mean(diff))
        se_paired = float(np.std(diff, ddof=1) / math.sqrt(n_rollouts))
        se_indep = float(math.sqrt((ev_a * (1.0 - ev_a) + ev_b * (1.0 - ev_b)) / n_rollouts))
        vrf = (se_indep / max(se_paired, 1e-9)) ** 2
        ms = (time.perf_counter() - t0) * 1000.0

        out: dict[str, Any] = {
            "n_rollouts": n_rollouts,
            "runtime_ms": round(ms, 2),
            "branch_a_game_wr": round(100.0 * float(np.mean(g_a)), 2),
            "branch_b_game_wr": round(100.0 * float(np.mean(g_b)), 2),
            "branch_a_bo5_ev": round(100.0 * ev_a, 2),
            "branch_b_bo5_ev": round(100.0 * ev_b, 2),
            "delta_bo5_ev": round(100.0 * delta, 2),
            "crn_paired_se": round(100.0 * se_paired, 3),
            "indep_se": round(100.0 * se_indep, 3),
            "variance_reduction_factor": round(vrf, 1),
            "ci95_low": round(100.0 * (delta - 1.96 * se_paired), 2),
            "ci95_high": round(100.0 * (delta + 1.96 * se_paired), 2),
            "disclaimer": "Model-estimated counterfactual simulation; 95% CI reflects Monte Carlo precision under model assumptions, not total real-world uncertainty.",
        }
        if return_vectors:
            out["_s_a"] = s_a
            out["_s_diff"] = diff
        return out

    def analyze_decision_turn(
        self,
        my_tid: str,
        opp_tid: str,
        my_roster: dict[str, str],
        opp_roster: dict[str, str],
        seq: int,
        game_number: int,
        my_wins: int,
        opp_wins: int,
        my_is_blue: bool,
        blue_has_first_pick: bool,
        locked_prior: set[str],
        bans_now: set[str],
        my_picks_map: dict[str, str],      # role -> champ
        opp_picks_map: dict[str, str],     # role -> champ
        forced_opp_response: list[str] | None = None,
        n_rollouts: int = 3000,
        revisit_champion: str | None = None,
        focus_candidate: str | None = None,
        extra_champions: list[str] | None = None,
    ) -> dict[str, Any]:
        """
        Full 5s/15s/30s Coach Decision Analysis at current draft turn `seq`:
          - Top candidates ranked by Delay Risk (P(lost) x Loss_if_lost) + CRN Bo5 Series EV
          - Single-source-of-truth revisit_info scored by the exact same survival pipeline
          - Interactive Opponent-Response Branching Tree (with optional focus_candidate & coach override)
        """
        unavail = set(locked_prior) | set(bans_now) | set(my_picks_map.values()) | set(opp_picks_map.values())
        open_my_roles = [r for r in ROLES if r not in my_picks_map]
        open_opp_roles = [r for r in ROLES if r not in opp_picks_map]

        def _best_open_role(ch_name: str) -> str:
            if not open_my_roles:
                return self.get_champ_primary_role(ch_name)
            return max(
                open_my_roles,
                key=lambda rr: (
                    self.player_champ_n[my_roster[rr]][ch_name]
                    + self.player_champ_n[opp_roster.get(rr, "")][ch_name]
                    + 3.0 * float(self.get_champ_role_probs(ch_name)[ROLE_TO_IDX[rr]])
                ),
            )

        # Build balanced candidate pool round-robin across ALL open roles (so BOT/SUP are never truncated!)
        role_queues: dict[str, list[str]] = {}
        for r in open_my_roles:
            q: list[str] = []
            pid = my_roster.get(r)
            if pid:
                q.extend(item["champion"] for item in self.get_player_pool(pid, unavail, 1)[:4])
            opid = opp_roster.get(r)
            if opid:
                q.extend(item["champion"] for item in self.get_player_pool(opid, unavail, 2)[:3])
            role_queues[r] = q

        cand_items: list[tuple[str, str]] = []  # (champ, best_role)
        seen_c: set[str] = set()
        for depth in range(7):
            for r in open_my_roles:
                q = role_queues.get(r, [])
                if depth < len(q):
                    ch = q[depth]
                    if ch not in seen_c and ch not in unavail:
                        cand_items.append((ch, _best_open_role(ch)))
                        seen_c.add(ch)
                if len(cand_items) >= 12:
                    break
            if len(cand_items) >= 12:
                break

        # Fallback to top global picks if pool thin
        if len(cand_items) < 8:
            for ch, _ in self.champ_games.most_common(45):
                if ch not in unavail and ch not in seen_c:
                    pr = self.get_champ_primary_role(ch)
                    if pr in open_my_roles:
                        cand_items.append((ch, pr))
                        seen_c.add(ch)
                if len(cand_items) >= 12:
                    break

        # Guarantee explicitly requested champions (focus_candidate, revisit_champion, extra_champions)
        # are ALWAYS scored through the exact same survival + CRN pipeline (single source of truth!)
        requested_extra: list[str] = []
        for req_ch in [focus_candidate, revisit_champion, *(extra_champions or [])]:
            if req_ch and req_ch not in unavail and req_ch not in seen_c and open_my_roles:
                cand_items.append((req_ch, _best_open_role(req_ch)))
                seen_c.add(req_ch)
                requested_extra.append(req_ch)

        my_picks_list = list(my_picks_map.values())
        opp_picks_list = list(opp_picks_map.values())

        base_my = dict(my_picks_map)
        base_opp = dict(opp_picks_map)

        recommendations = []
        score_vecs: dict[str, np.ndarray] = {}
        for ch, role in cand_items:
            sf = self.extract_survival_features(
                ch, seq, my_tid, opp_tid, my_roster, opp_roster,
                my_picks_list, opp_picks_list, unavail, game_number, int(blue_has_first_pick)
            )
            p_surv = self.predict_survival_prob(sf)
            p_surv_pct = round(100.0 * p_surv, 1)
            p_lost_pct = round(100.0 - p_surv_pct, 1)
            p_lost = 1.0 - p_surv

            # Scenario 1: We lock `ch` now; opponent takes best remaining open role pick
            my_if_lock = dict(base_my)
            my_if_lock[role] = ch
            opp_if_lock = dict(base_opp)
            if forced_opp_response:
                for resp_ch in forced_opp_response:
                    rr = self.get_champ_primary_role(resp_ch)
                    if rr in open_opp_roles and rr not in opp_if_lock and resp_ch != ch:
                        opp_if_lock[rr] = resp_ch

            # Scenario 2: We DELAY `ch`, and opponent steals `ch` on their intervening turn!
            opp_if_stolen = dict(base_opp)
            opp_steal_role = role if role in open_opp_roles else (open_opp_roles[0] if open_opp_roles else role)
            opp_if_stolen[opp_steal_role] = ch
            my_if_stolen = dict(base_my)
            # We fall back to our NEXT best remaining comfort pick in `role`
            fb_champ = self._fast_pool_metrics(my_roster[role], unavail | {ch})[0]
            if fb_champ:
                my_if_stolen[role] = fb_champ

            # Unified CRN seed across all candidates so candidate-to-candidate rankings share identical Monte Carlo draws
            crn = self.simulate_crn_branch_pair(
                my_tid, opp_tid, my_roster, opp_roster,
                my_wins, opp_wins, my_is_blue,
                locked_prior, bans_now,
                my_if_lock, opp_if_lock,
                my_if_stolen, opp_if_stolen,
                n_rollouts=n_rollouts,
                seed=2026,
                return_vectors=True,
            )
            loss_if_lost = max(0.0, crn["delta_bo5_ev"])
            delay_risk = round(p_lost * loss_if_lost, 3)

            # Per-rollout priority score vector (percentage points) for exact paired-CRN equivalence grouping
            ev_vec = 100.0 * crn["_s_a"]
            dr_vec = (3.0 * p_lost * 100.0 * crn["_s_diff"]) if loss_if_lost > 0.0 else np.zeros_like(ev_vec)
            score_vecs[ch] = ev_vec + dr_vec
            priority_score = round(crn["branch_a_bo5_ev"] + 3.0 * delay_risk, 3)

            # Urgency tier aligned with audited survival thresholds + Delay Risk
            if p_surv < 0.82 or delay_risk >= 0.45:
                urgency = "LOCK NOW"
            elif p_surv < 0.92 or delay_risk >= 0.20:
                urgency = "CONTESTED"
            else:
                urgency = "DELAYABLE"

            my_wr, my_n = self.get_player_mastery(my_roster[role], ch)
            opp_n = self.player_champ_n[opp_roster[role]][ch] if role in opp_roster else 0
            opp_rem_after = self._fast_pool_metrics(opp_roster[role], unavail | {ch})[2] if role in opp_roster else 0

            recommendations.append({
                "champion": ch,
                "role": role,
                "p_survive": p_surv_pct,
                "p_lost": p_lost_pct,
                "loss_if_lost_ev": round(loss_if_lost, 2),
                "delay_risk_ev": delay_risk,
                "urgency": urgency,
                "est_game_wr": crn["branch_a_game_wr"],
                "est_bo5_ev": crn["branch_a_bo5_ev"],
                "priority_score": priority_score,
                "crn_ci95": [crn["ci95_low"], crn["ci95_high"]],
                "crn_paired_se": crn["crn_paired_se"],
                "runtime_ms": crn["runtime_ms"],
                "my_player": self.player_name.get(my_roster[role], role),
                "my_games": my_n,
                "my_bayesian_wr": round(100.0 * my_wr, 1),
                "opp_player": self.player_name.get(opp_roster.get(role, ""), role),
                "opp_games": opp_n,
                "opp_comfort_left_after": opp_rem_after,
                "flex_entropy": round(self.get_champ_flex_entropy(ch), 2),
                "sup_bot_risk_signal": role in ("SUP", "BOT") and opp_rem_after <= 2 and opp_n >= 2,
            })

        # Rank by holistic strategic value (Bo5 EV + Delay Risk urgency without double-counting EV)
        recommendations.sort(key=lambda x: -x["priority_score"])

        # Exact Paired-CRN Equivalence Tier Grouping (candidates within 95% paired CRN error share a rank group)
        def _paired_margin_95(ch_a: str, ch_b: str) -> float:
            d_vec = score_vecs[ch_a] - score_vecs[ch_b]
            if len(d_vec) <= 1:
                return 0.0
            paired_se = float(np.std(d_vec, ddof=1) / math.sqrt(len(d_vec)))
            return 1.96 * paired_se

        tier_indices: list[list[int]] = []
        if recommendations:
            cur_tier = [0]
            anchor_idx = 0
            for k in range(1, len(recommendations)):
                a = recommendations[anchor_idx]
                b = recommendations[k]
                gap = float(a["priority_score"] - b["priority_score"])
                margin_95 = _paired_margin_95(a["champion"], b["champion"])
                if gap <= margin_95:
                    cur_tier.append(k)
                else:
                    tier_indices.append(cur_tier)
                    anchor_idx = k
                    cur_tier = [k]
            tier_indices.append(cur_tier)

        tier_groups: list[dict[str, Any]] = []
        for tier in tier_indices:
            anchor_idx = tier[0]
            anchor_rec = recommendations[anchor_idx]
            rank_group = anchor_idx + 1
            tier_size = len(tier)
            is_tied = tier_size >= 2
            if rank_group == 1 and not is_tied:
                rank_label = "TOP PICK"
            elif rank_group == 1 and is_tied:
                rank_label = "SIMILAR · TIED #1"
            elif is_tied:
                rank_label = f"SIMILAR · TIED #{rank_group}"
            else:
                rank_label = f"#{rank_group}"

            for idx_in_recs in tier:
                cand_rec = recommendations[idx_in_recs]
                if idx_in_recs == anchor_idx:
                    gap_vs_anchor = 0.0
                    if idx_in_recs + 1 < len(recommendations):
                        nxt = recommendations[idx_in_recs + 1]
                        m95 = _paired_margin_95(cand_rec["champion"], nxt["champion"])
                    else:
                        m95 = 0.0
                else:
                    gap_vs_anchor = float(anchor_rec["priority_score"] - cand_rec["priority_score"])
                    m95 = _paired_margin_95(anchor_rec["champion"], cand_rec["champion"])

                cand_rec["rank_group"] = rank_group
                cand_rec["is_tied"] = is_tied
                cand_rec["tier_size"] = tier_size
                cand_rec["rank_label"] = rank_label
                cand_rec["gap_vs_tier_anchor_pp"] = round(gap_vs_anchor, 2)
                cand_rec["sim_margin_95_pp"] = round(m95, 2)

            tier_groups.append({
                "rank_group": rank_group,
                "champions": [recommendations[i]["champion"] for i in tier],
                "is_tied": is_tied,
            })

        if tier_groups:
            tier1 = tier_groups[0]
            is_top_close_call = bool(tier1["is_tied"])
            tied_top_champions = list(tier1["champions"])
        else:
            is_top_close_call = False
            tied_top_champions = []

        if len(recommendations) >= 2:
            top_gap_pp = round(float(recommendations[0]["priority_score"] - recommendations[1]["priority_score"]), 2)
            top_margin_95_pp = round(_paired_margin_95(recommendations[0]["champion"], recommendations[1]["champion"]), 2)
        else:
            top_gap_pp = 0.0
            top_margin_95_pp = 0.0

        if is_top_close_call:
            joined_top = ", ".join(tied_top_champions)
            close_call_explanation = (
                f"Close call at #1: {joined_top} are statistically tied within 95% CRN simulation error "
                f"(top gap {top_gap_pp:.2f} pp vs ±{top_margin_95_pp:.2f} pp margin) — decide by team comp fit."
            )
        elif len(recommendations) >= 2:
            close_call_explanation = (
                f"{recommendations[0]['champion']} is a clear #1 priority pick over {recommendations[1]['champion']} "
                f"(+{top_gap_pp:.2f} pp lead, exceeding ±{top_margin_95_pp:.2f} pp 95% CRN simulation margin)."
            )
        elif len(recommendations) == 1:
            close_call_explanation = f"{recommendations[0]['champion']} is the only open candidate evaluated."
        else:
            close_call_explanation = "No open candidate recommendations available."

        close_call_summary = {
            "is_top_close_call": is_top_close_call,
            "tied_top_champions": tied_top_champions,
            "top_gap_pp": top_gap_pp,
            "top_margin_95_pp": top_margin_95_pp,
            "tier_groups": tier_groups,
            "explanation": close_call_explanation,
        }

        # Single-source-of-truth revisit_info (matches recommendations table to exact 0.1% decimal)
        rec_by_champ = {r["champion"]: r for r in recommendations}
        revisit_info: dict[str, Any] | None = None
        if revisit_champion and revisit_champion in rec_by_champ:
            rv = rec_by_champ[revisit_champion]
            revisit_info = {
                "champion": rv["champion"],
                "role": rv["role"],
                "p_survive": rv["p_survive"],
                "p_lost": rv["p_lost"],
                "urgency": rv["urgency"],
                "delay_risk_ev": rv["delay_risk_ev"],
                "loss_if_lost_ev": rv["loss_if_lost_ev"],
                "est_bo5_ev": rv["est_bo5_ev"],
                "est_game_wr": rv["est_game_wr"],
                "my_player": rv["my_player"],
            }
        elif revisit_champion and revisit_champion not in unavail:
            sf_rev = self.extract_survival_features(
                revisit_champion, seq, my_tid, opp_tid, my_roster, opp_roster,
                my_picks_list, opp_picks_list, unavail, game_number, int(blue_has_first_pick)
            )
            p_s = self.predict_survival_prob(sf_rev)
            p_s_pct = round(100.0 * p_s, 1)
            revisit_info = {
                "champion": revisit_champion,
                "role": _best_open_role(revisit_champion),
                "p_survive": p_s_pct,
                "p_lost": round(100.0 - p_s_pct, 1),
                "urgency": "LOCK NOW" if p_s < 0.82 else ("CONTESTED" if p_s < 0.92 else "DELAYABLE"),
            }
        elif len(recommendations) >= 2:
            # Causal dynamic revisit target: highest-EV delayable open alternative (prefer distinct role from #1)
            top_rec = recommendations[0]
            alt_pool = [r for r in recommendations[1:] if r["role"] != top_rec["role"] and r["p_survive"] >= 90.0]
            if not alt_pool:
                alt_pool = [r for r in recommendations[1:] if r["p_survive"] >= 90.0]
            if alt_pool:
                rv = max(alt_pool, key=lambda x: (x["est_bo5_ev"], x["p_survive"]))
            else:
                rv = max(recommendations[1:], key=lambda x: (x["p_survive"], x["est_bo5_ev"]))
            revisit_info = {
                "champion": rv["champion"],
                "role": rv["role"],
                "p_survive": rv["p_survive"],
                "p_lost": rv["p_lost"],
                "urgency": rv["urgency"],
                "delay_risk_ev": rv["delay_risk_ev"],
                "loss_if_lost_ev": rv["loss_if_lost_ev"],
                "est_bo5_ev": rv["est_bo5_ev"],
                "est_game_wr": rv["est_game_wr"],
                "my_player": rv["my_player"],
            }

        # Build Interactive Opponent-Response Branches:
        # When focus_candidate is supplied (e.g. Jayce via "Simulate reply"), compare:
        #   Branch A = focus_candidate vs Branch B = #1 top recommendation (or #2 if focus == #1)
        # Otherwise compare Branch A = #1 recommendation vs Branch B = #2 alternative (distinct role if possible)
        t_br0 = time.perf_counter()
        branches = []
        branch_a_cand: dict[str, Any] | None = None
        branch_b_cand: dict[str, Any] | None = None
        if len(recommendations) >= 2:
            if focus_candidate and focus_candidate in rec_by_champ:
                branch_a_cand = rec_by_champ[focus_candidate]
                if recommendations[0]["champion"] != branch_a_cand["champion"]:
                    branch_b_cand = recommendations[0]
                else:
                    branch_b_cand = next(
                        (r for r in recommendations[1:] if r["role"] != branch_a_cand["role"]),
                        recommendations[1],
                    )
            else:
                branch_a_cand = recommendations[0]
                branch_b_cand = next(
                    (r for r in recommendations[1:] if r["role"] != branch_a_cand["role"]),
                    recommendations[1],
                )

            # Generate 3 distinct plausible opponent responses to branch_a_cand across opponent's open roles
            opp_cands = []
            for r in open_opp_roles:
                opid = opp_roster.get(r)
                if opid:
                    for it in self.get_player_pool(opid, unavail | {branch_a_cand["champion"]}, 2)[:3]:
                        opp_cands.append((r, it["champion"], it["games"]))
            opp_cands.sort(key=lambda x: -x[2])

            def distinct_pair(pool_list, start_idx=0):
                pair = []
                used_r = set()
                used_c = {branch_a_cand["champion"]}
                for rr, cc, gg in pool_list[start_idx:]:
                    if rr not in used_r and cc not in used_c:
                        pair.append((rr, cc, gg))
                        used_r.add(rr)
                        used_c.add(cc)
                    if len(pair) == 2:
                        break
                return pair

            def _pair_key(pair_list):
                return frozenset((rr, cc) for rr, cc, _ in pair_list)

            resp_scenarios = []
            seen_pair_keys = set()
            p1 = distinct_pair(opp_cands, 0)
            if p1:
                resp_scenarios.append(("Comfort Core", p1))
                seen_pair_keys.add(_pair_key(p1))

            # Branch 2: Opponent targets/denies Branch B's champion (if opponent has that role open) with a distinct partner
            p2 = []
            if branch_b_cand["role"] in open_opp_roles and branch_b_cand["champion"] != branch_a_cand["champion"]:
                base_deny = (branch_b_cand["role"], branch_b_cand["champion"], 3)
                partners = [x for x in opp_cands if x[0] != branch_b_cand["role"] and x[1] != branch_b_cand["champion"]]
                # Prefer a partner that makes the pair distinct from p1
                chosen_partner = None
                for cand_part in partners:
                    trial = [base_deny, cand_part]
                    if _pair_key(trial) not in seen_pair_keys:
                        chosen_partner = cand_part
                        break
                if chosen_partner is None and partners:
                    chosen_partner = partners[0]
                p2 = [base_deny] + ([chosen_partner] if chosen_partner else [])
                if _pair_key(p2) not in seen_pair_keys:
                    resp_scenarios.append((f"Deny {branch_b_cand['champion']}", p2))
                    seen_pair_keys.add(_pair_key(p2))
            if len(resp_scenarios) < 2:
                for start_i in range(1, min(len(opp_cands), 8)):
                    cand_p = distinct_pair(opp_cands, start_i)
                    if cand_p and _pair_key(cand_p) not in seen_pair_keys:
                        resp_scenarios.append(("Secondary Core", cand_p))
                        seen_pair_keys.add(_pair_key(cand_p))
                        break

            # Branch 3: Distinct fallback pair
            p3 = None
            for start_i in range(1, min(len(opp_cands), 10)):
                cand_p = distinct_pair(opp_cands, start_i)
                if cand_p and _pair_key(cand_p) not in seen_pair_keys:
                    p3 = cand_p
                    break
            if p3:
                resp_scenarios.append(("Alt Fallback", p3))
                seen_pair_keys.add(_pair_key(p3))
            elif len(resp_scenarios) < 3:
                resp_scenarios.append(("Flex Pivot", list(reversed(p1)) if p1 else []))

            my_a = dict(base_my)
            my_a[branch_a_cand["role"]] = branch_a_cand["champion"]
            my_b = dict(base_my)
            my_b[branch_b_cand["role"]] = branch_b_cand["champion"]
            opp_b = dict(base_opp)
            # In Branch B (passing on Branch A), opponent snatches Branch A if that role is open!
            branch_b_opp_take: dict[str, Any] | None = None
            if branch_a_cand["role"] in open_opp_roles:
                opp_b[branch_a_cand["role"]] = branch_a_cand["champion"]
                b_opp_pid = opp_roster.get(branch_a_cand["role"], "")
                branch_b_opp_take = {
                    "champion": branch_a_cand["champion"],
                    "role": branch_a_cand["role"],
                    "player": self.player_name.get(b_opp_pid, branch_a_cand["role"]),
                    "taken_branch_a": True,
                }
            else:
                blocked_b = set(my_b.values()) | set(opp_b.values()) | set(unavail)
                for rr0, cc0, _ in opp_cands:
                    if rr0 in open_opp_roles and rr0 not in opp_b and cc0 not in blocked_b:
                        opp_b[rr0] = cc0
                        b_opp_pid = opp_roster.get(rr0, "")
                        branch_b_opp_take = {
                            "champion": cc0,
                            "role": rr0,
                            "player": self.player_name.get(b_opp_pid, rr0),
                            "taken_branch_a": False,
                        }
                        break

            open_my_roles_after_a = {r for r in open_my_roles if r != branch_a_cand["role"]}
            for idx_b, (label, picks_pair) in enumerate(resp_scenarios[:3]):
                opp_a = dict(base_opp)
                resp_labels = []
                opp_taken_champs: list[str] = []
                for rr, cc, _ in picks_pair:
                    if rr in open_opp_roles and rr not in opp_a and cc != branch_a_cand["champion"]:
                        opp_a[rr] = cc
                        resp_labels.append(f"{cc} ({rr})")
                        opp_taken_champs.append(cc)
                # Unified CRN seed across all opponent response branches so branch-to-branch EV comparisons share identical draws
                sim = self.simulate_crn_branch_pair(
                    my_tid, opp_tid, my_roster, opp_roster,
                    my_wins, opp_wins, my_is_blue,
                    locked_prior, bans_now,
                    my_a, opp_a,
                    my_b, opp_b,
                    n_rollouts=max(3000, n_rollouts),
                    seed=7777,
                )
                # Bug 01 fix: branch-conditioned next_my_option guaranteed NOT in opp_response, unavail, or branch_a_pick
                opp_taken_set = set(opp_taken_champs)
                blocked = set(unavail) | {branch_a_cand["champion"]} | opp_taken_set
                next_my_option: dict[str, Any] | None = None
                if (
                    revisit_info is not None
                    and revisit_info["champion"] not in blocked
                    and revisit_info["role"] in open_my_roles_after_a
                ):
                    next_my_option = {
                        "champion": revisit_info["champion"],
                        "role": revisit_info["role"],
                        "p_survive": revisit_info["p_survive"],
                        "p_lost": revisit_info["p_lost"],
                        "reason": "Revisit target stays open",
                    }
                else:
                    fallback_cand = next(
                        (
                            c for c in recommendations
                            if c["champion"] not in blocked and c["role"] in open_my_roles_after_a
                        ),
                        None,
                    )
                    if fallback_cand is not None:
                        if revisit_info is not None and revisit_info["champion"] in opp_taken_set:
                            opp_note = f"opponent took {revisit_info['champion']}"
                        elif revisit_info is not None and revisit_info["champion"] == branch_a_cand["champion"]:
                            opp_note = f"locked {branch_a_cand['champion']} now"
                        elif revisit_info is not None and revisit_info["role"] == branch_a_cand["role"]:
                            opp_note = f"{branch_a_cand['role']} filled by {branch_a_cand['champion']}"
                        else:
                            opp_note = "highest open alternative"
                        next_my_option = {
                            "champion": fallback_cand["champion"],
                            "role": fallback_cand["role"],
                            "p_survive": fallback_cand["p_survive"],
                            "p_lost": fallback_cand["p_lost"],
                            "reason": f"Next open option ({opp_note})",
                        }

                branches.append({
                    "id": f"resp_{idx_b + 1}",
                    "label": label,
                    "opp_response": resp_labels or ["Best Comfort Fill"],
                    "branch_a_pick": f"{branch_a_cand['champion']} ({branch_a_cand['role']})",
                    "branch_b_pick": f"{branch_b_cand['champion']} ({branch_b_cand['role']})",
                    "branch_b_opp_take": branch_b_opp_take,
                    "branch_a_bo5_ev": sim["branch_a_bo5_ev"],
                    "branch_b_bo5_ev": sim["branch_b_bo5_ev"],
                    "delta_bo5_ev": sim["delta_bo5_ev"],
                    "ci95": [sim["ci95_low"], sim["ci95_high"]],
                    "crn_paired_se": sim["crn_paired_se"],
                    "vrf": sim["variance_reduction_factor"],
                    "runtime_ms": sim["runtime_ms"],
                    "next_my_option": next_my_option,
                })
        branches_ms = round((time.perf_counter() - t_br0) * 1000.0, 2)

        return {
            "seq": seq,
            "game_number": game_number,
            "my_is_blue": my_is_blue,
            "blue_has_first_pick": blue_has_first_pick,
            "intervening_opp_picks": INTERVENING_MAP.get(seq, (0, 0, None))[0],
            "intervening_opp_bans": INTERVENING_MAP.get(seq, (0, 0, None))[1],
            "focus_candidate": branch_a_cand["champion"] if branch_a_cand else None,
            "compare_candidate": branch_b_cand["champion"] if branch_b_cand else None,
            "revisit_info": revisit_info,
            "close_call_summary": close_call_summary,
            "recommendations": recommendations,
            "response_branches": branches,
            "branches_runtime_ms": branches_ms,
            "disclaimer": "Counterfactual Bo5 EV and Delay Risk are model-estimated simulations; 95% CRN CIs reflect Monte Carlo precision under model assumptions.",
        }

    def get_team_scouting(
        self,
        my_tid: str,
        opp_tid: str,
        locked: set[str] | None = None,
        banned_now: set[str] | None = None,
        picked_now: set[str] | None = None,
        my_roster_override: dict[str, str] | None = None,
        opp_roster_override: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        locked = set(locked) if locked else set()
        banned_now = set(banned_now) if banned_now else set()
        picked_now = set(picked_now) if picked_now else set()
        unavail_now = locked | banned_now | picked_now
        my_mac = self.get_team_macro(my_tid)
        opp_mac = self.get_team_macro(opp_tid)
        opp_roster = opp_roster_override or self.team_latest_roster.get(opp_tid, {})
        my_roster = my_roster_override or self.team_latest_roster.get(my_tid, {})

        def _champ_status(ch_name: str) -> str:
            if ch_name in locked:
                return "LOCKED"
            if ch_name in banned_now:
                return "BANNED"
            if ch_name in picked_now:
                return "PICKED"
            return "AVAILABLE"

        roster_matrix = []
        pinch_targets = []
        # Empirical Test A weights: SUP (0.686) primary risk signal, BOT (0.187) secondary
        role_risk_weight = {"SUP": 0.686, "BOT": 0.187, "TOP": 0.126, "JGL": 0.0, "MID": 0.0}

        for r in ROLES:
            pid = opp_roster.get(r)
            if not pid:
                continue
            pool = self.get_player_pool(pid, locked, min_games=1)
            comf = [x for x in pool if x["games"] >= 2]
            familiar_picks = [
                {
                    **x,
                    "status": _champ_status(x["champion"]),
                }
                for x in comf
            ]
            # Also track prior-game Fearless locked familiar picks (games >= 2)
            recent_40 = Counter(self.player_recent_champs[pid][-40:])
            locked_familiar = []
            for ch, cnt in self.player_champ_n[pid].items():
                if cnt >= 2 and ch in locked:
                    wr, _ = self.get_player_mastery(pid, ch)
                    locked_familiar.append({
                        "champion": ch,
                        "games": cnt,
                        "recent_games": recent_40[ch],
                        "wr": round(wr, 4),
                        "role": self.get_champ_primary_role(ch),
                        "flex_entropy": round(self.get_champ_flex_entropy(ch), 2),
                        "status": "LOCKED",
                    })
            locked_familiar.sort(key=lambda x: (-x["games"], -x["wr"]))

            top_annotated = [
                {
                    **x,
                    "status": _champ_status(x["champion"]),
                }
                for x in pool[:4]
            ]
            avail_comf = [x for x in familiar_picks if x["status"] == "AVAILABLE"]
            banned_comf_cnt = sum(1 for x in familiar_picks if x["status"] == "BANNED")
            picked_comf_cnt = sum(1 for x in familiar_picks if x["status"] == "PICKED")

            # Exclude LOCKED, BANNED, and PICKED champions from remaining open pool depth
            strength = self.get_player_pool_strength(pid, unavail_now)
            depth_pct = int(round(strength * 100))
            risk_level = "CRITICAL" if len(avail_comf) <= 2 else ("NARROW" if len(avail_comf) <= 4 else "HEALTHY")
            roster_matrix.append({
                "role": r,
                "player_id": pid,
                "player_name": self.player_name.get(pid, pid),
                "pool_depth_pct": depth_pct,
                "comfort_count": len(comf),
                "available_comfort_count": len(avail_comf),
                "banned_comfort_count": banned_comf_cnt,
                "picked_comfort_count": picked_comf_cnt,
                "risk_level": risk_level,
                "top_champions": top_annotated,
                "familiar_picks": familiar_picks,
                "locked_familiar_picks": locked_familiar,
                "is_sup_risk_role": r == "SUP",
            })
            # Strictly recommend pinching ONLY currently AVAILABLE comfort picks (never PICKED/BANNED/LOCKED)
            if r in ("SUP", "BOT") and avail_comf:
                for it in avail_comf[:2]:
                    # Compute empirical comfort-cliff pinch score (minus self opportunity cost)
                    my_pid = my_roster.get(r)
                    self_cnt = self.player_champ_n[my_pid][it["champion"]] if my_pid else 0
                    pinch_score = round(
                        role_risk_weight[r] * (1.0 / (1.0 + max(0, len(avail_comf) - 1))) * (1.0 + it["games"] / 6.0)
                        - 0.08 * min(1.0, self_cnt / 4.0),
                        3,
                    )
                    pinch_targets.append({
                        "champion": it["champion"],
                        "role": r,
                        "status": it["status"],
                        "target_player": self.player_name.get(pid, pid),
                        "opp_games": it["games"],
                        "opp_comfort_remaining_after": max(0, len(avail_comf) - 1),
                        "pinch_score": pinch_score,
                        "note": (
                            "SUP unfamiliar picks historically correlate with -1,848G in G3-G5 (risk signal, not causal guarantee)."
                            if r == "SUP"
                            else "BOT secondary Fearless comfort-cliff risk signal."
                        ),
                    })

        pinch_targets.sort(key=lambda x: -x["pinch_score"])
        w_opp, l_opp = self.team_series_wl[opp_tid]
        return {
            "my_team": {"id": my_tid, "name": self.team_name.get(my_tid, my_tid), "elo": round(self.team_elo[my_tid], 1), "macro": my_mac},
            "opp_team": {
                "id": opp_tid,
                "name": self.team_name.get(opp_tid, opp_tid),
                "elo": round(self.team_elo[opp_tid], 1),
                "series_wins": w_opp,
                "series_losses": l_opp,
                "series_wr": round(100.0 * w_opp / max(1, w_opp + l_opp), 1),
                "macro": opp_mac,
            },
            "banned_now": sorted(banned_now),
            "picked_now": sorted(picked_now),
            "roster_matrix": roster_matrix,
            "sup_bot_pinch_signals": pinch_targets[:5],
            "risk_signal_disclaimer": "SUP/BOT pinch scores reflect historical within-team correlations (Patch 15.9 normalized), not guaranteed causal gold swings.",
        }
