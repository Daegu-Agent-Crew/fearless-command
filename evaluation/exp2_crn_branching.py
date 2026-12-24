"""
Experiment 2: Turn-Exact Opponent-Response Branching + CRN Paired 10,000-Rollout Bo5 Series EV
==============================================================================================
FEARLESS COMMAND Reproducible Evaluation Suite (read-only against local lol_745_extracted.json).

Reproduces:
  - Strictly causal pre-series CalibratedWinModel calibration (< target series date)
  - 3 real Cloud9 Kia Bo5 turning points:
      1. Series 2796222 (2025-06-15, LTA North Split 2 Finals vs FlyQuest, Game 4, seq 9, C9 2-1)
      2. Series 2796218 (2025-06-07, LTA North Split 2 Semis vs FlyQuest, Game 5, seq 9 & seq 12, C9 2-2)
      3. Series 2825047 (2025-09-05, LTA North Split 3 Playoffs vs 100 Thieves, Game 5, seq 9, C9 2-2)
  - CRN Paired vs Independent SE, 95% Paired CI, Variance Reduction Factor (VRF), and wall-clock runtime (ms)

NOTE: Every counterfactual simulation output is explicitly labeled as MODEL-ESTIMATED COUNTERFACTUAL SIMULATION.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.preprocessing import StandardScaler

EVAL_DIR = Path(__file__).resolve().parent
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

from _common import ROLES, StrictCausalEngine, resolve_cache_path, write_optional_json

ROLE_IDX = {r: i for i, r in enumerate(ROLES)}
POOL_WEIGHTS = np.array([0.0, 0.40, 0.28, 0.18, 0.14, 0.0], dtype=np.float64)
FEATURE_NAMES = [
    "elo_diff",
    "player_wr_diff",
    "post_draft_pool_diff",
    "rem_comfort_min_diff",
    "macro_gd_diff",
    "macro_ft_diff",
    "macro_grubs_diff",
    "macro_scut_diff",
]


def compute_pool_strength_scalar(eng: StrictCausalEngine, pid: str, blocked: set[str]) -> float:
    """Continuous remaining comfort depth (0.15..1.0) strictly from past player games."""
    pool = []
    for ch, cnt in eng.player_champ_n[pid].items():
        if cnt >= 1 and ch not in blocked:
            wr, _, _ = eng.get_player_mastery(pid, ch)
            pool.append((cnt, wr))
    if not pool:
        return 0.15
    pool.sort(key=lambda x: (-x[0], -x[1]))
    s = 0.0
    for idx, (cnt, wr) in enumerate(pool[:4]):
        df = min(1.0, math.log1p(cnt) / math.log1p(6))
        s += POOL_WEIGHTS[idx + 1] * df * (0.5 + wr)
    return float(min(1.0, s))


@dataclass
class CalibratedWinModel:
    """Strictly causal game win-probability model calibrated BEFORE cutoff_date."""

    cutoff_date: str
    n_train: int
    n_oos: int
    oos_auc: float
    oos_logloss: float
    oos_brier: float
    raw_weights: np.ndarray
    blue_intercept: float

    def prob_my_team_vec(self, feats_my_minus_opp: np.ndarray, my_is_blue: bool) -> np.ndarray:
        side_term = self.blue_intercept if my_is_blue else -self.blue_intercept
        logits = side_term + feats_my_minus_opp @ self.raw_weights
        return 1.0 / (1.0 + np.exp(-np.clip(logits, -20.0, 20.0)))


def build_all_causal_states(all_series: list[dict[str, Any]], target_sids: list[str], warmup: int = 60) -> dict:
    """Single chronological replay snapshotting StrictCausalEngine & fitting pre-series CalibratedWinModel."""
    valid = [s for s in all_series if s["valid"] and s["games"]]
    valid.sort(key=lambda s: s["scheduled_start"])

    target_set = set(target_sids)
    eng_snapshots = {}
    series_map = {}

    eng_full = StrictCausalEngine()
    records = []

    for s in valid:
        sid = s["series_id"]
        if sid in target_set and sid not in eng_snapshots:
            eng_snapshots[sid] = copy.deepcopy(eng_full)
            series_map[sid] = s

        dt = s["scheduled_start"][:10]
        locked: set[str] = set()
        for g in sorted(s["games"], key=lambda x: x["game_number"]):
            if len(g["teams"]) != 2 or any(len(t["players"]) != 5 for t in g["teams"]):
                continue
            blue = next((t for t in g["teams"] if t["side"] == "blue"), g["teams"][0])
            red = next((t for t in g["teams"] if t["side"] == "red"), g["teams"][1])

            b_pre = eng_full.infer_roles_pregame(blue["players"])
            r_pre = eng_full.infer_roles_pregame(red["players"])
            blocks = eng_full.extract_blocks_pregame(blue, red, b_pre, r_pre, g["game_number"], locked, 1)

            bans = {da["champion"] for da in g["draft"] if da["type"] == "ban"}
            b_picks = {p["champion"] for p in blue["players"]}
            r_picks = {p["champion"] for p in red["players"]}
            b_ps = float(
                np.mean([compute_pool_strength_scalar(eng_full, p["player_id"], locked | bans | r_picks) for p in blue["players"]])
            )
            r_ps = float(
                np.mean([compute_pool_strength_scalar(eng_full, p["player_id"], locked | bans | b_picks) for p in red["players"]])
            )

            x_vec = [
                blocks["elo"][0],
                blocks["player"][0],
                b_ps - r_ps,
                blocks["player"][4],
                blocks["macro"][0],
                blocks["macro"][2],
                blocks["macro"][3],
                blocks["macro"][4],
            ]
            records.append({"date": dt, "series_id": sid, "y": 1 if blue["won"] else 0, "x": x_vec})

            b_post = eng_full.recover_roles_postgame(blue["players"])
            r_post = eng_full.recover_roles_postgame(red["players"])
            eng_full.update_after_game(blue, red, b_post, r_post, g["duration_sec"])
            for t in (blue, red):
                for p in t["players"]:
                    locked.add(p["champion"])

    out = {}
    for sid in target_sids:
        s = series_map[sid]
        cutoff_date = s["scheduled_start"][:10]
        tr = [r for r in records if r["date"] < cutoff_date][warmup:]
        te = [r for r in records if r["date"] >= cutoff_date]
        X_tr = np.array([r["x"] for r in tr], dtype=np.float64)
        y_tr = np.array([r["y"] for r in tr], dtype=np.int64)
        X_te = np.array([r["x"] for r in te], dtype=np.float64)
        y_te = np.array([r["y"] for r in te], dtype=np.int64)

        scaler = StandardScaler()
        clf = LogisticRegression(C=0.05, max_iter=1000)
        clf.fit(scaler.fit_transform(X_tr), y_tr)

        p_te = clf.predict_proba(scaler.transform(X_te))[:, 1]
        raw_w = clf.coef_[0] / scaler.scale_
        raw_b = float(clf.intercept_[0] - np.dot(clf.coef_[0], scaler.mean_ / scaler.scale_))

        model = CalibratedWinModel(
            cutoff_date=cutoff_date,
            n_train=len(tr),
            n_oos=len(te),
            oos_auc=float(roc_auc_score(y_te, p_te)),
            oos_logloss=float(log_loss(y_te, p_te)),
            oos_brier=float(brier_score_loss(y_te, p_te)),
            raw_weights=raw_w.astype(np.float64),
            blue_intercept=raw_b,
        )
        out[sid] = (eng_snapshots[sid], model, s)
    return out


@dataclass
class ResponseBranchSpec:
    label: str
    prior_prob: float
    fixed_picks: list[tuple[str, str, str]] = field(default_factory=list)
    fixed_my_bans: list[str] = field(default_factory=list)
    fixed_opp_bans: list[str] = field(default_factory=list)


class VectorizedCRNDraftSimulator:
    """Vectorized NumPy Turn-Exact Bo5 CRN Simulator."""

    def __init__(
        self,
        eng: StrictCausalEngine,
        model: CalibratedWinModel,
        my_tid: str,
        opp_tid: str,
        my_roster: dict[str, str],
        opp_roster: dict[str, str],
        extra_champs: set[str],
    ):
        self.eng = eng
        self.model = model
        self.my_tid = my_tid
        self.opp_tid = opp_tid
        self.my_roster = my_roster
        self.opp_roster = opp_roster

        self.elo_diff = (eng.team_elo[my_tid] - eng.team_elo[opp_tid]) / 400.0
        my_mac = eng.get_team_macro_vec(my_tid)
        opp_mac = eng.get_team_macro_vec(opp_tid)
        mac_diff = my_mac - opp_mac
        self.macro_vec = np.array([mac_diff[0], mac_diff[2], mac_diff[3], mac_diff[4]], dtype=np.float64)

        champ_set = set(extra_champs)
        for pid in list(my_roster.values()) + list(opp_roster.values()):
            champ_set.update(eng.player_champ_n[pid].keys())
        self.champs = sorted(champ_set)
        self.c2i = {c: i for i, c in enumerate(self.champs)}
        self.unfam_id = len(self.champs)
        self.M = self.unfam_id + 1

        self.p_wr = np.zeros((2, 5, self.M), dtype=np.float64)
        self.p_cnt = np.zeros((2, 5, self.M), dtype=np.int32)

        self.pool_ids: list[list[np.ndarray]] = [[], []]
        self.pool_scores: list[list[np.ndarray]] = [[], []]
        self.pool_ge2_ids: list[list[np.ndarray]] = [[], []]
        self.pick_cands: list[list[np.ndarray]] = [[], []]
        self.pick_weights: list[list[np.ndarray]] = [[], []]

        for s_idx, roster in enumerate((my_roster, opp_roster)):
            for r_idx, r in enumerate(ROLES):
                pid = roster[r]
                for c_idx, ch in enumerate(self.champs):
                    wr, _, _ = eng.get_player_mastery(pid, ch)
                    cnt = eng.player_champ_n[pid][ch]
                    self.p_wr[s_idx, r_idx, c_idx] = wr
                    self.p_cnt[s_idx, r_idx, c_idx] = cnt
                self.p_wr[s_idx, r_idx, self.unfam_id] = 0.50
                self.p_cnt[s_idx, r_idx, self.unfam_id] = 0

                items = []
                for ch, cnt in eng.player_champ_n[pid].items():
                    if cnt >= 1:
                        wr, _, _ = eng.get_player_mastery(pid, ch)
                        items.append((self.c2i[ch], cnt, wr))
                items.sort(key=lambda x: (-x[1], -x[2]))

                ids_arr = np.array([x[0] for x in items], dtype=np.int32)
                scores_arr = np.array(
                    [min(1.0, math.log1p(x[1]) / math.log1p(6)) * (0.5 + x[2]) for x in items],
                    dtype=np.float64,
                )
                ge2_arr = np.array([x[0] for x in items if x[1] >= 2], dtype=np.int32)
                top_k = items[:6]
                cand_ids = np.array([x[0] for x in top_k], dtype=np.int32)
                cand_w = np.array([math.log1p(x[1]) * (0.5 + x[2]) for x in top_k], dtype=np.float64)

                self.pool_ids[s_idx].append(ids_arr)
                self.pool_scores[s_idx].append(scores_arr)
                self.pool_ge2_ids[s_idx].append(ge2_arr)
                self.pick_cands[s_idx].append(cand_ids)
                self.pick_weights[s_idx].append(cand_w)

    def _mask_from_champs(self, N: int, champs: set[str]) -> np.ndarray:
        mask = np.zeros((N, self.M), dtype=bool)
        idxs = [self.c2i[c] for c in champs if c in self.c2i]
        if idxs:
            mask[:, idxs] = True
        return mask

    def _sample_pick_vec(self, s_idx: int, r_idx: int, unavail: np.ndarray, u: np.ndarray) -> np.ndarray:
        N = unavail.shape[0]
        cands = self.pick_cands[s_idx][r_idx]
        if len(cands) == 0:
            return np.full(N, self.unfam_id, dtype=np.int32)
        base_w = self.pick_weights[s_idx][r_idx]
        avail = ~unavail[:, cands]
        w = avail * base_w[None, :]
        w_sum = w.sum(axis=1)
        cdf = np.cumsum(w, axis=1) / np.maximum(w_sum[:, None], 1e-12)
        idx = np.argmax(u[:, None] < cdf, axis=1)
        picked = np.where(w_sum > 0.0, cands[idx], self.unfam_id).astype(np.int32)
        valid_rows = picked != self.unfam_id
        unavail[valid_rows, picked[valid_rows]] = True
        return picked

    def _sample_targeted_ban_vec(
        self, target_side: int, target_roles: list[int], unavail: np.ndarray, u: np.ndarray
    ) -> np.ndarray:
        N = unavail.shape[0]
        cand_list = []
        w_list = []
        seen = set()
        for r_idx in target_roles:
            cands = self.pick_cands[target_side][r_idx][:4]
            ws = self.pick_weights[target_side][r_idx][:4]
            for cid, cw in zip(cands, ws):
                if int(cid) not in seen:
                    seen.add(int(cid))
                    cand_list.append(int(cid))
                    w_list.append(float(cw) ** 1.5)
        if not cand_list:
            return np.full(N, self.unfam_id, dtype=np.int32)
        order = np.argsort(w_list)[::-1][:6]
        cands_arr = np.array([cand_list[i] for i in order], dtype=np.int32)
        base_w = np.array([w_list[i] for i in order], dtype=np.float64)
        avail = ~unavail[:, cands_arr]
        w = avail * base_w[None, :]
        w_sum = w.sum(axis=1)
        cdf = np.cumsum(w, axis=1) / np.maximum(w_sum[:, None], 1e-12)
        idx = np.argmax(u[:, None] < cdf, axis=1)
        banned = np.where(w_sum > 0.0, cands_arr[idx], self.unfam_id).astype(np.int32)
        valid_rows = banned != self.unfam_id
        unavail[valid_rows, banned[valid_rows]] = True
        return banned

    def _team_pool_strength_vec(self, s_idx: int, blocked: np.ndarray) -> np.ndarray:
        N = blocked.shape[0]
        ps_sum = np.zeros(N, dtype=np.float64)
        for r_idx in range(5):
            pids = self.pool_ids[s_idx][r_idx]
            if len(pids) == 0:
                ps_sum += 0.15
                continue
            scores = self.pool_scores[s_idx][r_idx]
            avail = ~blocked[:, pids]
            rank = np.cumsum(avail, axis=1) * avail
            w = POOL_WEIGHTS[np.minimum(rank, 5)]
            ps = np.minimum(1.0, (w * scores[None, :]).sum(axis=1))
            has_any = avail.any(axis=1)
            ps_sum += np.where(has_any, ps, 0.15)
        return ps_sum / 5.0

    def _team_rem_min_vec(self, s_idx: int, locked_only: np.ndarray) -> np.ndarray:
        N = locked_only.shape[0]
        rem_min = np.full(N, 999, dtype=np.int32)
        for r_idx in range(5):
            ge2 = self.pool_ge2_ids[s_idx][r_idx]
            if len(ge2) == 0:
                cnt = np.zeros(N, dtype=np.int32)
            else:
                cnt = (~locked_only[:, ge2]).sum(axis=1).astype(np.int32)
            rem_min = np.minimum(rem_min, cnt)
        return rem_min.astype(np.float64)

    def _score_game_prob_vec(
        self,
        my_picks: np.ndarray,
        opp_picks: np.ndarray,
        locked_before: np.ndarray,
        bans_mask: np.ndarray,
        my_is_blue: bool,
    ) -> np.ndarray:
        N = my_picks.shape[0]
        rows = np.arange(N)

        my_wr = np.zeros(N, dtype=np.float64)
        opp_wr = np.zeros(N, dtype=np.float64)
        for r_idx in range(5):
            my_wr += self.p_wr[0, r_idx, my_picks[:, r_idx]]
            opp_wr += self.p_wr[1, r_idx, opp_picks[:, r_idx]]
        p_wr_diff = (my_wr - opp_wr) / 5.0

        my_blocked = locked_before | bans_mask
        opp_blocked = locked_before | bans_mask
        for r_idx in range(5):
            op = opp_picks[:, r_idx]
            mp = my_picks[:, r_idx]
            v_op = op != self.unfam_id
            v_mp = mp != self.unfam_id
            my_blocked[rows[v_op], op[v_op]] = True
            opp_blocked[rows[v_mp], mp[v_mp]] = True

        my_ps = self._team_pool_strength_vec(0, my_blocked)
        opp_ps = self._team_pool_strength_vec(1, opp_blocked)
        ps_diff = my_ps - opp_ps

        rem_diff = self._team_rem_min_vec(0, locked_before) - self._team_rem_min_vec(1, locked_before)

        feats = np.empty((N, 8), dtype=np.float64)
        feats[:, 0] = self.elo_diff
        feats[:, 1] = p_wr_diff
        feats[:, 2] = ps_diff
        feats[:, 3] = rem_diff
        feats[:, 4] = self.macro_vec[0]
        feats[:, 5] = self.macro_vec[1]
        feats[:, 6] = self.macro_vec[2]
        feats[:, 7] = self.macro_vec[3]

        return self.model.prob_my_team_vec(feats, my_is_blue=my_is_blue)

    def make_crn_bundle(self, N: int, seed: int) -> dict[str, np.ndarray]:
        rng = np.random.default_rng(seed)
        return {
            "u_resp": rng.random(N),
            "u_curr_bans": rng.random((N, 4)),
            "u_curr_picks": rng.random((N, 10)),
            "u_curr_win": rng.random(N),
            "u_g5_bans": rng.random((N, 10)),
            "u_g5_picks": rng.random((N, 10)),
            "u_g5_win": rng.random(N),
        }

    def simulate_single_response_path(
        self,
        N: int,
        my_wins: int,
        opp_wins: int,
        my_is_blue_curr: bool,
        locked_before_curr: set[str],
        r1_bans: set[str],
        committed_my_picks: dict[str, str],
        committed_opp_picks: dict[str, str],
        resp: ResponseBranchSpec,
        crn: dict[str, np.ndarray],
        exact_phase2_override: dict | None = None,
    ) -> dict[str, np.ndarray]:
        rows = np.arange(N)
        locked_curr_mask = self._mask_from_champs(N, locked_before_curr)
        bans_curr_mask = self._mask_from_champs(N, r1_bans | set(resp.fixed_my_bans) | set(resp.fixed_opp_bans))
        unavail = locked_curr_mask | bans_curr_mask

        my_picks_dict = dict(committed_my_picks)
        opp_picks_dict = dict(committed_opp_picks)
        for side_key, role, ch in resp.fixed_picks:
            if side_key == "my":
                my_picks_dict[role] = ch
            else:
                opp_picks_dict[role] = ch

        my_picks = np.full((N, 5), -1, dtype=np.int32)
        opp_picks = np.full((N, 5), -1, dtype=np.int32)
        for r, ch in my_picks_dict.items():
            cid = self.c2i[ch]
            my_picks[:, ROLE_IDX[r]] = cid
            unavail[:, cid] = True
        for r, ch in opp_picks_dict.items():
            cid = self.c2i[ch]
            opp_picks[:, ROLE_IDX[r]] = cid
            unavail[:, cid] = True

        my_open_roles = [ROLE_IDX[r] for r in ROLES if r not in my_picks_dict]
        opp_open_roles = [ROLE_IDX[r] for r in ROLES if r not in opp_picks_dict]

        if exact_phase2_override is not None:
            for ch in exact_phase2_override["bans"]:
                cid = self.c2i[ch]
                bans_curr_mask[:, cid] = True
                unavail[:, cid] = True
            for r, ch in exact_phase2_override["my_picks"].items():
                cid = self.c2i[ch]
                my_picks[:, ROLE_IDX[r]] = cid
                unavail[:, cid] = True
            for r, ch in exact_phase2_override["opp_picks"].items():
                cid = self.c2i[ch]
                opp_picks[:, ROLE_IDX[r]] = cid
                unavail[:, cid] = True
        else:
            my_done = len(resp.fixed_my_bans)
            opp_done = len(resp.fixed_opp_bans)
            turn_b = [0, 1, 0, 1] if not my_is_blue_curr else [1, 0, 1, 0]
            my_seen, opp_seen = 0, 0
            for b_i, banner in enumerate(turn_b):
                if banner == 0:
                    my_seen += 1
                    if my_seen <= my_done:
                        continue
                    if opp_open_roles:
                        b_id = self._sample_targeted_ban_vec(1, opp_open_roles, unavail, crn["u_curr_bans"][:, b_i])
                        v = b_id != self.unfam_id
                        bans_curr_mask[rows[v], b_id[v]] = True
                else:
                    opp_seen += 1
                    if opp_seen <= opp_done:
                        continue
                    if my_open_roles:
                        b_id = self._sample_targeted_ban_vec(0, my_open_roles, unavail, crn["u_curr_bans"][:, b_i])
                        v = b_id != self.unfam_id
                        bans_curr_mask[rows[v], b_id[v]] = True

            if not my_is_blue_curr:
                if len(my_open_roles) >= 1:
                    r0 = my_open_roles[0]
                    my_picks[:, r0] = self._sample_pick_vec(0, r0, unavail, crn["u_curr_picks"][:, r0])
                for r_o in opp_open_roles:
                    opp_picks[:, r_o] = self._sample_pick_vec(1, r_o, unavail, crn["u_curr_picks"][:, 5 + r_o])
                for r_m in my_open_roles[1:]:
                    my_picks[:, r_m] = self._sample_pick_vec(0, r_m, unavail, crn["u_curr_picks"][:, r_m])
            else:
                if len(opp_open_roles) >= 1:
                    r0 = opp_open_roles[0]
                    opp_picks[:, r0] = self._sample_pick_vec(1, r0, unavail, crn["u_curr_picks"][:, 5 + r0])
                for r_m in my_open_roles:
                    my_picks[:, r_m] = self._sample_pick_vec(0, r_m, unavail, crn["u_curr_picks"][:, r_m])
                for r_o in opp_open_roles[1:]:
                    opp_picks[:, r_o] = self._sample_pick_vec(1, r_o, unavail, crn["u_curr_picks"][:, 5 + r_o])

        p_curr = self._score_game_prob_vec(my_picks, opp_picks, locked_curr_mask, bans_curr_mask, my_is_blue_curr)
        curr_won = (crn["u_curr_win"] < p_curr).astype(np.int8)

        if my_wins == 2 and opp_wins == 2:
            return {
                "p_curr": p_curr,
                "curr_won": curr_won,
                "bo5_won": curr_won.copy(),
                "p_g5_cond": np.full(N, np.nan),
            }

        locked_g5 = locked_curr_mask.copy()
        for r_idx in range(5):
            mp = my_picks[:, r_idx]
            op = opp_picks[:, r_idx]
            v_mp = mp != self.unfam_id
            v_op = op != self.unfam_id
            locked_g5[rows[v_mp], mp[v_mp]] = True
            locked_g5[rows[v_op], op[v_op]] = True

        g5_my_blue = True if (my_wins == 2 and opp_wins == 1) else False
        g5_bans_mask = np.zeros((N, self.M), dtype=bool)
        g5_unavail = locked_g5.copy()
        all_roles = [0, 1, 2, 3, 4]

        for b_i in range(6):
            target_side = (1 if g5_my_blue else 0) if (b_i % 2 == 0) else (0 if g5_my_blue else 1)
            b_id = self._sample_targeted_ban_vec(target_side, all_roles, g5_unavail, crn["u_g5_bans"][:, b_i])
            v = b_id != self.unfam_id
            g5_bans_mask[rows[v], b_id[v]] = True

        g5_my_picks = np.full((N, 5), -1, dtype=np.int32)
        g5_opp_picks = np.full((N, 5), -1, dtype=np.int32)
        g5_my_picks[:, 2] = self._sample_pick_vec(0, 2, g5_unavail, crn["u_g5_picks"][:, 2])
        g5_opp_picks[:, 1] = self._sample_pick_vec(1, 1, g5_unavail, crn["u_g5_picks"][:, 5 + 1])
        g5_opp_picks[:, 3] = self._sample_pick_vec(1, 3, g5_unavail, crn["u_g5_picks"][:, 5 + 3])
        g5_my_picks[:, 1] = self._sample_pick_vec(0, 1, g5_unavail, crn["u_g5_picks"][:, 1])
        g5_my_picks[:, 3] = self._sample_pick_vec(0, 3, g5_unavail, crn["u_g5_picks"][:, 3])
        g5_opp_picks[:, 2] = self._sample_pick_vec(1, 2, g5_unavail, crn["u_g5_picks"][:, 5 + 2])

        open_r2 = [0, 4]
        for b_i in range(6, 10):
            target_side = (0 if g5_my_blue else 1) if (b_i % 2 == 0) else (1 if g5_my_blue else 0)
            b_id = self._sample_targeted_ban_vec(target_side, open_r2, g5_unavail, crn["u_g5_bans"][:, b_i])
            v = b_id != self.unfam_id
            g5_bans_mask[rows[v], b_id[v]] = True

        g5_opp_picks[:, 4] = self._sample_pick_vec(1, 4, g5_unavail, crn["u_g5_picks"][:, 5 + 4])
        g5_my_picks[:, 4] = self._sample_pick_vec(0, 4, g5_unavail, crn["u_g5_picks"][:, 4])
        g5_my_picks[:, 0] = self._sample_pick_vec(0, 0, g5_unavail, crn["u_g5_picks"][:, 0])
        g5_opp_picks[:, 0] = self._sample_pick_vec(1, 0, g5_unavail, crn["u_g5_picks"][:, 5 + 0])

        p_g5 = self._score_game_prob_vec(g5_my_picks, g5_opp_picks, locked_g5, g5_bans_mask, my_is_blue=g5_my_blue)
        g5_won = (crn["u_g5_win"] < p_g5).astype(np.int8)

        if my_wins == 2 and opp_wins == 1:
            bo5_won = np.where(curr_won == 1, 1, g5_won).astype(np.int8)
        elif my_wins == 1 and opp_wins == 2:
            bo5_won = np.where(curr_won == 1, g5_won, 0).astype(np.int8)
        else:
            raise ValueError(f"Unsupported Bo5 score state ({my_wins}, {opp_wins})")

        return {
            "p_curr": p_curr,
            "curr_won": curr_won,
            "bo5_won": bo5_won,
            "p_g5_cond": p_g5,
        }

    def simulate_mixture_branch(
        self,
        N: int,
        my_wins: int,
        opp_wins: int,
        my_is_blue_curr: bool,
        locked_before_curr: set[str],
        r1_bans: set[str],
        committed_my_picks: dict[str, str],
        committed_opp_picks: dict[str, str],
        responses: list[ResponseBranchSpec],
        crn: dict[str, np.ndarray],
        exact_phase2_override: dict | None = None,
    ) -> dict[str, Any]:
        probs = np.array([r.prior_prob for r in responses], dtype=np.float64)
        probs = probs / probs.sum()
        cdf = np.cumsum(probs)
        resp_choice = np.argmax(crn["u_resp"][:, None] < cdf[None, :], axis=1)

        per_resp = []
        for resp in responses:
            res = self.simulate_single_response_path(
                N=N,
                my_wins=my_wins,
                opp_wins=opp_wins,
                my_is_blue_curr=my_is_blue_curr,
                locked_before_curr=locked_before_curr,
                r1_bans=r1_bans,
                committed_my_picks=committed_my_picks,
                committed_opp_picks=committed_opp_picks,
                resp=resp,
                crn=crn,
                exact_phase2_override=exact_phase2_override,
            )
            per_resp.append((resp, res))

        mix_curr = np.zeros(N, dtype=np.int8)
        mix_bo5 = np.zeros(N, dtype=np.int8)
        mix_p_curr = np.zeros(N, dtype=np.float64)
        mix_p_g5 = np.zeros(N, dtype=np.float64)
        for idx, (_, res) in enumerate(per_resp):
            m = resp_choice == idx
            mix_curr[m] = res["curr_won"][m]
            mix_bo5[m] = res["bo5_won"][m]
            mix_p_curr[m] = res["p_curr"][m]
            mix_p_g5[m] = res["p_g5_cond"][m]

        return {
            "curr_won": mix_curr,
            "bo5_won": mix_bo5,
            "p_curr": mix_p_curr,
            "p_g5_cond": mix_p_g5,
            "per_resp": per_resp,
        }


def compute_paired_stats(bo5_a: np.ndarray, bo5_b: np.ndarray, bo5_a_ind: np.ndarray, bo5_b_ind: np.ndarray) -> dict[str, Any]:
    N = len(bo5_a)
    d = bo5_a.astype(np.float64) - bo5_b.astype(np.float64)
    delta_ev = float(d.mean())
    se_paired = float(d.std(ddof=1) / math.sqrt(N))
    ci_lo = delta_ev - 1.96 * se_paired
    ci_hi = delta_ev + 1.96 * se_paired

    se_ind = float(math.sqrt(bo5_a_ind.var(ddof=1) / N + bo5_b_ind.var(ddof=1) / N))
    se_reduction = se_ind / max(se_paired, 1e-12)
    vrf = se_reduction ** 2
    rho = float(np.corrcoef(bo5_a, bo5_b)[0, 1]) if (bo5_a.std() > 0 and bo5_b.std() > 0) else 1.0
    z_stat = delta_ev / max(se_paired, 1e-12)
    p_val = math.erfc(abs(z_stat) / math.sqrt(2.0))

    return {
        "N": N,
        "ev_a": float(bo5_a.mean()),
        "ev_b": float(bo5_b.mean()),
        "delta_ev": delta_ev,
        "se_paired": se_paired,
        "ci95_lo": ci_lo,
        "ci95_hi": ci_hi,
        "se_indep": se_ind,
        "se_reduction": se_reduction,
        "vrf": vrf,
        "corr_rho": rho,
        "z_stat": z_stat,
        "p_val": p_val,
    }


def compute_data_driven_resp_weights(
    sim: VectorizedCRNDraftSimulator,
    opp_roster: dict[str, str],
    candidates: list[tuple[str, list[tuple[str, str]]]],
    temp: float = 1.6,
) -> list[float]:
    scores = []
    for _, pairs in candidates:
        s = 0.0
        for role, ch in pairs:
            pid = opp_roster[role]
            cnt = sim.eng.player_champ_n[pid][ch]
            wr, _, _ = sim.eng.get_player_mastery(pid, ch)
            s += min(1.0, math.log1p(cnt) / math.log1p(6)) * (0.5 + wr) + 0.15 * (wr - 0.5)
        scores.append(s)
    arr = np.array(scores, dtype=np.float64) * temp
    arr -= arr.max()
    ex = np.exp(arr)
    return (ex / ex.sum()).tolist()


def extract_case_setup(eng: StrictCausalEngine, series: dict[str, Any], game_num: int, seq_decision: int) -> dict[str, Any]:
    games = sorted(series["games"], key=lambda x: x["game_number"])
    c9_w, opp_w = 0, 0
    locked_before: set[str] = set()
    for g in games[: game_num - 1]:
        c9 = next(t for t in g["teams"] if "cloud9" in t["name"].lower())
        if c9["won"]:
            c9_w += 1
        else:
            opp_w += 1
        for t in g["teams"]:
            for p in t["players"]:
                locked_before.add(p["champion"])

    g_t = games[game_num - 1]
    c9_t = next(t for t in g_t["teams"] if "cloud9" in t["name"].lower())
    opp_t = next(t for t in g_t["teams"] if "cloud9" not in t["name"].lower())
    c9_roles = eng.infer_roles_pregame(c9_t["players"])
    opp_roles = eng.infer_roles_pregame(opp_t["players"])
    c9_roster = {r: p["player_id"] for p, r in zip(c9_t["players"], c9_roles)}
    opp_roster = {r: p["player_id"] for p, r in zip(opp_t["players"], opp_roles)}

    r1_bans = {da["champion"] for da in g_t["draft"][:6] if da["type"] == "ban"}
    p2_bans = [da["champion"] for da in g_t["draft"][12:16] if da["type"] == "ban"]

    return {
        "series_id": series["series_id"],
        "date": series["scheduled_start"][:10],
        "event": series["event"],
        "opp_name": opp_t["name"],
        "c9_tid": c9_t["team_id"],
        "opp_tid": opp_t["team_id"],
        "c9_is_blue": c9_t["side"] == "blue",
        "c9_wins": c9_w,
        "opp_wins": opp_w,
        "game_num": game_num,
        "seq_decision": seq_decision,
        "locked_before": locked_before,
        "r1_bans": r1_bans,
        "p2_bans_actual": p2_bans,
        "c9_roster": c9_roster,
        "opp_roster": opp_roster,
        "c9_actual_won": bool(c9_t["won"]),
    }


def run_case_1_2796222(eng: StrictCausalEngine, model: CalibratedWinModel, s: dict[str, Any], rollout_grid: list[int]) -> dict[str, Any]:
    ctx = extract_case_setup(eng, s, game_num=4, seq_decision=9)
    n_max = max(rollout_grid)

    print("=" * 108)
    print("CASE 1 (PRIMARY): SERIES 2796222 — 2025-06-15 LTA North Split 2 Finals: Cloud9 Kia vs FlyQuest (Game 4)")
    print("  [MODEL-ESTIMATED COUNTERFACTUAL SIMULATION | STRICTLY CAUSAL PRE-2025-06-15 CALIBRATION]")
    print("=" * 108)
    print(f"Calibration Audit (trained strictly < {model.cutoff_date}, n_train={model.n_train}, n_oos={model.n_oos}):")
    print(f"  OOS AUC = {model.oos_auc:.4f} | OOS LogLoss = {model.oos_logloss:.4f} | OOS Brier = {model.oos_brier:.4f}")
    print(f"  Blue Side Intercept = {model.blue_intercept:+.4f} (equal-team Blue WR = {100/(1+math.exp(-model.blue_intercept)):.1f}%)")

    extra_champs = {
        "Corki", "Aurora", "Jhin", "Nautilus", "Ashe", "Hwei", "Jayce", "Braum",
        "Tristana", "Ziggs", "Nocturne", "Cho'Gath", "Taliyah", "Pantheon",
        "Ornn", "Leona", "Gragas", "Bard", "Gwen", "Vi", "Sivir", "Kalista", "Ahri", "Yorick",
    }
    sim = VectorizedCRNDraftSimulator(eng, model, ctx["c9_tid"], ctx["opp_tid"], ctx["c9_roster"], ctx["opp_roster"], extra_champs)

    crn_check = sim.make_crn_bundle(n_max, seed=777)
    r2_hwei = sim.simulate_single_response_path(
        n_max, 2, 1, False, ctx["locked_before"], ctx["r1_bans"],
        {"JGL": "Pantheon", "BOT": "Corki"}, {"MID": "Taliyah"},
        ResponseBranchSpec("R2_Hwei", 1.0, [("opp", "TOP", "Aurora"), ("opp", "BOT", "Jhin"), ("my", "MID", "Hwei")]),
        crn_check,
    )
    r2_jayce = sim.simulate_single_response_path(
        n_max, 2, 1, False, ctx["locked_before"], ctx["r1_bans"],
        {"JGL": "Pantheon", "BOT": "Corki"}, {"MID": "Taliyah"},
        ResponseBranchSpec("R2_Jayce", 1.0, [("opp", "TOP", "Aurora"), ("opp", "BOT", "Jhin"), ("my", "TOP", "Jayce")]),
        crn_check,
    )
    best_r2_pick = ("MID", "Hwei") if r2_hwei["bo5_won"].mean() >= r2_jayce["bo5_won"].mean() else ("TOP", "Jayce")

    w_fly = compute_data_driven_resp_weights(
        sim,
        ctx["opp_roster"],
        [
            ("Resp 1: Jhin + Nautilus", [("BOT", "Jhin"), ("SUP", "Nautilus")]),
            ("Resp 2: Aurora(Top) + Jhin", [("TOP", "Aurora"), ("BOT", "Jhin")]),
            ("Resp 3: Ashe + Nautilus", [("BOT", "Ashe"), ("SUP", "Nautilus")]),
        ],
        temp=1.6,
    )
    branch_a_resps = [
        ResponseBranchSpec(
            label="Resp 1: FLY Jhin(BOT)+Nautilus(SUP) -> C9 Aurora(MID) [open!]",
            prior_prob=w_fly[0],
            fixed_picks=[("opp", "BOT", "Jhin"), ("opp", "SUP", "Nautilus"), ("my", "MID", "Aurora")],
        ),
        ResponseBranchSpec(
            label=f"Resp 2: FLY Aurora(TOP)+Jhin(BOT) [deny!] -> C9 {best_r2_pick[1]}({best_r2_pick[0]})",
            prior_prob=w_fly[1],
            fixed_picks=[("opp", "TOP", "Aurora"), ("opp", "BOT", "Jhin"), ("my", best_r2_pick[0], best_r2_pick[1])],
        ),
        ResponseBranchSpec(
            label="Resp 3: FLY Ashe(BOT)+Nautilus(SUP) -> C9 Aurora(MID) [open!]",
            prior_prob=w_fly[2],
            fixed_picks=[("opp", "BOT", "Ashe"), ("opp", "SUP", "Nautilus"), ("my", "MID", "Aurora")],
        ),
    ]
    branch_b_resps = [
        ResponseBranchSpec(
            label="Actual FLY Corki(BOT)+Nautilus(SUP) -> C9 Jayce(TOP)",
            prior_prob=1.0,
            fixed_picks=[("opp", "BOT", "Corki"), ("opp", "SUP", "Nautilus"), ("my", "TOP", "Jayce")],
        )
    ]
    hist_b_override = {
        "bans": ctx["p2_bans_actual"],
        "my_picks": {"SUP": "Braum", "BOT": "Tristana"},
        "opp_picks": {"JGL": "Nocturne", "TOP": "Cho'Gath"},
    }

    print("\n--- CRN PAIRED vs INDEPENDENT BENCHMARK (MODEL-ESTIMATED COUNTERFACTUAL SIMULATION) ---")
    results_by_n = {}
    json_runs = {}
    for N in rollout_grid:
        t0 = time.perf_counter()
        crn_shared = sim.make_crn_bundle(N, seed=42)
        res_a = sim.simulate_mixture_branch(
            N, 2, 1, False, ctx["locked_before"], ctx["r1_bans"],
            {"JGL": "Pantheon", "BOT": "Corki"}, {"MID": "Taliyah"},
            branch_a_resps, crn_shared,
        )
        res_b = sim.simulate_mixture_branch(
            N, 2, 1, False, ctx["locked_before"], ctx["r1_bans"],
            {"JGL": "Pantheon", "MID": "Aurora"}, {"MID": "Taliyah"},
            branch_b_resps, crn_shared,
        )
        t_ms = (time.perf_counter() - t0) * 1000.0

        res_a_ind = sim.simulate_mixture_branch(
            N, 2, 1, False, ctx["locked_before"], ctx["r1_bans"],
            {"JGL": "Pantheon", "BOT": "Corki"}, {"MID": "Taliyah"},
            branch_a_resps, sim.make_crn_bundle(N, seed=101),
        )
        res_b_ind = sim.simulate_mixture_branch(
            N, 2, 1, False, ctx["locked_before"], ctx["r1_bans"],
            {"JGL": "Pantheon", "MID": "Aurora"}, {"MID": "Taliyah"},
            branch_b_resps, sim.make_crn_bundle(N, seed=202),
        )
        stats = compute_paired_stats(res_a["bo5_won"], res_b["bo5_won"], res_a_ind["bo5_won"], res_b_ind["bo5_won"])
        stats_g4 = compute_paired_stats(res_a["curr_won"], res_b["curr_won"], res_a_ind["curr_won"], res_b_ind["curr_won"])

        res_b_hist = sim.simulate_mixture_branch(
            N, 2, 1, False, ctx["locked_before"], ctx["r1_bans"],
            {"JGL": "Pantheon", "MID": "Aurora"}, {"MID": "Taliyah"},
            branch_b_resps, crn_shared, exact_phase2_override=hist_b_override,
        )
        stats_vs_hist = compute_paired_stats(res_a["bo5_won"], res_b_hist["bo5_won"], res_a_ind["bo5_won"], res_b_ind["bo5_won"])

        results_by_n[N] = (res_a, res_b, res_b_hist, stats, stats_g4, stats_vs_hist, t_ms)
        json_runs[str(N)] = {"runtime_ms": round(t_ms, 2), **stats}
        print(
            f"  N={N:6,d} | Runtime: {t_ms:6.2f} ms | "
            f"Branch A (Corki) Bo5 EV: {100*stats['ev_a']:5.2f}% (G4: {100*stats_g4['ev_a']:5.2f}%) | "
            f"Branch B (Aurora) Bo5 EV: {100*stats['ev_b']:5.2f}% (G4: {100*stats_g4['ev_b']:5.2f}%)"
        )
        print(
            f"           | Delta Bo5 EV (A-B): {100*stats['delta_ev']:+5.2f}% | "
            f"Paired SE: {100*stats['se_paired']:.3f}% vs Indep SE: {100*stats['se_indep']:.3f}% "
            f"(SE Red: {stats['se_reduction']:.2f}x, VRF: {stats['vrf']:.1f}x, rho={stats['corr_rho']:.3f})"
        )
        print(
            f"           | 95% Paired CI: [{100*stats['ci95_lo']:+.2f}%, {100*stats['ci95_hi']:+.2f}%] "
            f"(z={stats['z_stat']:+.2f}, p={stats['p_val']:.4g})"
        )

    res_a10, res_b10, res_b_hist10, _, _, _, _ = results_by_n[n_max]
    print(f"\n--- INTERACTIVE COACH OVERRIDE TABLE (N = {n_max:,d} CRN Paired Rollouts, MODEL-ESTIMATED) ---")
    print(f"  {'Scenario / Coach Override':66s} | {'Prior':6s} | {'G4 WR':6s} | {'G5|L4':6s} | {'Bo5 EV':6s} | {'dBo5 vs B':9s} | {'95% Paired CI':17s}")
    print("  " + "-" * 131)
    b_bo5 = res_b10["bo5_won"]
    for resp, r_out in res_a10["per_resp"]:
        d = r_out["bo5_won"].astype(np.float64) - b_bo5.astype(np.float64)
        de = float(d.mean())
        se = float(d.std(ddof=1) / math.sqrt(n_max))
        lo, hi = de - 1.96 * se, de + 1.96 * se
        print(
            f"  {resp.label:66s} | {100*resp.prior_prob:5.1f}% | {100*r_out['curr_won'].mean():5.2f}% | "
            f"{100*r_out['p_g5_cond'].mean():5.2f}% | {100*r_out['bo5_won'].mean():5.2f}% | "
            f"{100*de:+8.2f}% | [{100*lo:+6.2f}%, {100*hi:+6.2f}%]"
        )
    return {"series_id": "2796222", "game": 4, "seq": 9, "runs": json_runs}


def run_case_2_2796218(eng: StrictCausalEngine, model: CalibratedWinModel, s: dict[str, Any], rollout_grid: list[int]) -> dict[str, Any]:
    ctx = extract_case_setup(eng, s, game_num=5, seq_decision=9)
    n_max = max(rollout_grid)

    print("\n" + "=" * 108)
    print("CASE 2 (GENERALIZATION): SERIES 2796218 — 2025-06-07 LTA North Split 2 Semis: FlyQuest vs Cloud9 Kia (Game 5)")
    print("  [MODEL-ESTIMATED COUNTERFACTUAL SIMULATION | STRICTLY CAUSAL PRE-2025-06-07 CALIBRATION]")
    print("=" * 108)
    print(f"Calibration Audit (< {model.cutoff_date}, n_train={model.n_train}): OOS AUC={model.oos_auc:.4f} | LogLoss={model.oos_logloss:.4f}")

    extra_champs = {
        "Jayce", "Vi", "Yone", "Neeko", "Rumble", "Sion", "Leona", "Gnar", "Sejuani",
        "Ziggs", "Tristana", "Akali", "Aurora", "Hwei", "Jhin", "Miss Fortune", "Ashe",
        "Zeri", "Lulu", "Lee Sin", "Gragas", "Ivern", "Lillia", "K'Sante", "Volibear", "Orianna",
    }
    sim = VectorizedCRNDraftSimulator(eng, model, ctx["c9_tid"], ctx["opp_tid"], ctx["c9_roster"], ctx["opp_roster"], extra_champs)

    w_fly_a = compute_data_driven_resp_weights(
        sim, ctx["opp_roster"],
        [
            ("Resp A1: FLY Jhin(BOT)+Hwei(MID)", [("BOT", "Jhin"), ("MID", "Hwei")]),
            ("Resp A2: FLY Jhin(BOT)+K'Sante(TOP)", [("BOT", "Jhin"), ("TOP", "K'Sante")]),
            ("Resp A3: FLY Ziggs(BOT)+Tristana(MID)", [("BOT", "Ziggs"), ("MID", "Tristana")]),
        ],
        temp=1.4,
    )
    branch_a_resps = [
        ResponseBranchSpec("Resp A1: FLY Jhin+Hwei -> C9 Aurora", w_fly_a[0], [("opp", "BOT", "Jhin"), ("opp", "MID", "Hwei"), ("my", "MID", "Aurora")]),
        ResponseBranchSpec("Resp A2: FLY Jhin+K'Sante -> C9 Aurora", w_fly_a[1], [("opp", "BOT", "Jhin"), ("opp", "TOP", "K'Sante"), ("my", "MID", "Aurora")]),
        ResponseBranchSpec("Resp A3: FLY Ziggs+Tristana -> C9 Aurora", w_fly_a[2], [("opp", "BOT", "Ziggs"), ("opp", "MID", "Tristana"), ("my", "MID", "Aurora")]),
    ]

    w_fly_b = compute_data_driven_resp_weights(
        sim, ctx["opp_roster"],
        [
            ("Resp B1: FLY Sejuani+Jhin", [("JGL", "Sejuani"), ("BOT", "Jhin")]),
            ("Resp B2: FLY Sejuani+Hwei", [("JGL", "Sejuani"), ("MID", "Hwei")]),
            ("Resp B3: FLY Sejuani+K'Sante", [("JGL", "Sejuani"), ("TOP", "K'Sante")]),
        ],
        temp=1.4,
    )
    branch_b_resps = [
        ResponseBranchSpec("Resp B1: FLY Sejuani+Jhin -> C9 Lillia", w_fly_b[0], [("opp", "JGL", "Sejuani"), ("opp", "BOT", "Jhin"), ("my", "JGL", "Lillia")]),
        ResponseBranchSpec("Resp B2: FLY Sejuani+Hwei -> C9 Lillia", w_fly_b[1], [("opp", "JGL", "Sejuani"), ("opp", "MID", "Hwei"), ("my", "JGL", "Lillia")]),
        ResponseBranchSpec("Resp B3: FLY Sejuani+K'Sante -> C9 Lillia", w_fly_b[2], [("opp", "JGL", "Sejuani"), ("opp", "TOP", "K'Sante"), ("my", "JGL", "Lillia")]),
    ]

    print("\n--- [2A] seq 9 DENIAL VALIDATION: Actual Lock Sejuani vs Pass Sejuani (Lock Aurora) ---")
    json_runs = {}
    for N in rollout_grid:
        t0 = time.perf_counter()
        crn = sim.make_crn_bundle(N, seed=42)
        res_a = sim.simulate_mixture_branch(N, 2, 2, False, ctx["locked_before"], ctx["r1_bans"], {"TOP": "Gnar", "JGL": "Sejuani"}, {"SUP": "Leona"}, branch_a_resps, crn)
        res_b = sim.simulate_mixture_branch(N, 2, 2, False, ctx["locked_before"], ctx["r1_bans"], {"TOP": "Gnar", "MID": "Aurora"}, {"SUP": "Leona"}, branch_b_resps, crn)
        t_ms = (time.perf_counter() - t0) * 1000.0

        res_a_ind = sim.simulate_mixture_branch(N, 2, 2, False, ctx["locked_before"], ctx["r1_bans"], {"TOP": "Gnar", "JGL": "Sejuani"}, {"SUP": "Leona"}, branch_a_resps, sim.make_crn_bundle(N, seed=101))
        res_b_ind = sim.simulate_mixture_branch(N, 2, 2, False, ctx["locked_before"], ctx["r1_bans"], {"TOP": "Gnar", "MID": "Aurora"}, {"SUP": "Leona"}, branch_b_resps, sim.make_crn_bundle(N, seed=202))
        st = compute_paired_stats(res_a["bo5_won"], res_b["bo5_won"], res_a_ind["bo5_won"], res_b_ind["bo5_won"])
        json_runs[str(N)] = {"runtime_ms": round(t_ms, 2), **st}
        print(
            f"  N={N:6,d} | Runtime: {t_ms:6.2f} ms | "
            f"Branch A (Sejuani) Bo5 EV: {100*st['ev_a']:5.2f}% | Branch B (Aurora) Bo5 EV: {100*st['ev_b']:5.2f}%"
        )
        print(
            f"           | Delta Bo5 EV (A-B): {100*st['delta_ev']:+5.2f}% | "
            f"Paired SE: {100*st['se_paired']:.3f}% vs Indep SE: {100*st['se_indep']:.3f}% "
            f"(SE Red: {st['se_reduction']:.2f}x, VRF: {st['vrf']:.1f}x, rho={st['corr_rho']:.3f})"
        )
        print(
            f"           | 95% Paired CI: [{100*st['ci95_lo']:+.2f}%, {100*st['ci95_hi']:+.2f}%] "
            f"(z={st['z_stat']:+.2f}, p={st['p_val']:.4g})"
        )

    w_p2 = compute_data_driven_resp_weights(
        sim, ctx["opp_roster"],
        [
            ("FLY Ivern+K'Sante", [("JGL", "Ivern"), ("TOP", "K'Sante")]),
            ("FLY Lillia+K'Sante", [("JGL", "Lillia"), ("TOP", "K'Sante")]),
            ("FLY Lee Sin+Gragas", [("JGL", "Lee Sin"), ("TOP", "Gragas")]),
        ],
        temp=1.4,
    )
    shared_p2 = [
        ResponseBranchSpec("FLY Ban Jhin+MF, Pick Ivern+K'Sante", w_p2[0], [("opp", "JGL", "Ivern"), ("opp", "TOP", "K'Sante")], fixed_opp_bans=["Jhin", "Miss Fortune"]),
        ResponseBranchSpec("FLY Ban Jhin+Ashe, Pick Lillia+K'Sante", w_p2[1], [("opp", "JGL", "Lillia"), ("opp", "TOP", "K'Sante")], fixed_opp_bans=["Jhin", "Ashe"]),
        ResponseBranchSpec("FLY Ban Jhin+MF, Pick Lee Sin+Gragas", w_p2[2], [("opp", "JGL", "Lee Sin"), ("opp", "TOP", "Gragas")], fixed_opp_bans=["Jhin", "Miss Fortune"]),
    ]
    crn10 = sim.make_crn_bundle(n_max, seed=42)
    ra12 = sim.simulate_mixture_branch(n_max, 2, 2, False, ctx["locked_before"], ctx["r1_bans"], {"TOP": "Gnar", "JGL": "Sejuani", "MID": "Aurora"}, {"SUP": "Leona", "BOT": "Ziggs", "MID": "Tristana"}, shared_p2, crn10)
    rb12 = sim.simulate_mixture_branch(n_max, 2, 2, False, ctx["locked_before"], ctx["r1_bans"], {"TOP": "Gnar", "JGL": "Sejuani", "MID": "Akali"}, {"SUP": "Leona", "BOT": "Ziggs", "MID": "Tristana"}, shared_p2, crn10)
    ra12_i = sim.simulate_mixture_branch(n_max, 2, 2, False, ctx["locked_before"], ctx["r1_bans"], {"TOP": "Gnar", "JGL": "Sejuani", "MID": "Aurora"}, {"SUP": "Leona", "BOT": "Ziggs", "MID": "Tristana"}, shared_p2, sim.make_crn_bundle(n_max, seed=101))
    rb12_i = sim.simulate_mixture_branch(n_max, 2, 2, False, ctx["locked_before"], ctx["r1_bans"], {"TOP": "Gnar", "JGL": "Sejuani", "MID": "Akali"}, {"SUP": "Leona", "BOT": "Ziggs", "MID": "Tristana"}, shared_p2, sim.make_crn_bundle(n_max, seed=202))
    st12 = compute_paired_stats(ra12["bo5_won"], rb12["bo5_won"], ra12_i["bo5_won"], rb12_i["bo5_won"])
    print("\n--- [2B] seq 12 NON-DENIAL COMFORT CHECK: Lock Aurora vs Actual Akali ---")
    print(
        f"  N={n_max:,d} | Aurora Bo5 EV: {100*st12['ev_a']:5.2f}% vs Actual Akali: {100*st12['ev_b']:5.2f}% | "
        f"Delta: {100*st12['delta_ev']:+.2f}% [{100*st12['ci95_lo']:+.2f}%, {100*st12['ci95_hi']:+.2f}%] (VRF={st12['vrf']:.1f}x)"
    )
    return {"series_id": "2796218", "game": 5, "seq9_runs": json_runs, "seq12_stats": st12}


def run_case_3_2825047(eng: StrictCausalEngine, model: CalibratedWinModel, s: dict[str, Any], rollout_grid: list[int]) -> dict[str, Any]:
    ctx = extract_case_setup(eng, s, game_num=5, seq_decision=9)
    n_max = max(rollout_grid)

    print("\n" + "=" * 108)
    print("CASE 3 (GENERALIZATION): SERIES 2825047 — 2025-09-05 LTA North Split 3 Playoffs: 100 Thieves vs Cloud9 Kia (Game 5)")
    print("  [MODEL-ESTIMATED COUNTERFACTUAL SIMULATION | STRICTLY CAUSAL PRE-2025-09-05 CALIBRATION]")
    print("=" * 108)
    print(f"Calibration Audit (< {model.cutoff_date}, n_train={model.n_train}): OOS AUC={model.oos_auc:.4f} | LogLoss={model.oos_logloss:.4f}")

    extra_champs = {
        "Zeri", "Azir", "Maokai", "Annie", "Zyra", "Yorick", "Pantheon", "Trundle",
        "Leona", "Yone", "Gwen", "Vladimir", "Ziggs", "Ahri", "Shen", "Jhin",
        "Senna", "Smolder", "Taric", "Twisted Fate", "Miss Fortune", "Jayce", "Camille", "Hwei", "Karma",
    }
    sim = VectorizedCRNDraftSimulator(eng, model, ctx["c9_tid"], ctx["opp_tid"], ctx["c9_roster"], ctx["opp_roster"], extra_champs)

    w_100t = compute_data_driven_resp_weights(
        sim, ctx["opp_roster"],
        [
            ("Resp 1: 100T Gwen+Leona", [("TOP", "Gwen"), ("SUP", "Leona")]),
            ("Resp 2: 100T Ahri+Gwen", [("MID", "Ahri"), ("TOP", "Gwen")]),
            ("Resp 3: 100T MF+Leona", [("BOT", "Miss Fortune"), ("SUP", "Leona")]),
        ],
        temp=1.6,
    )
    branch_a_resps = [
        ResponseBranchSpec("Resp 1: 100T Gwen(TOP)+Leona(SUP) -> C9 Senna(BOT)", w_100t[0], [("opp", "TOP", "Gwen"), ("opp", "SUP", "Leona"), ("my", "BOT", "Senna")]),
        ResponseBranchSpec("Resp 2: 100T Ahri(MID)+Gwen(TOP) -> C9 Senna(BOT)", w_100t[1], [("opp", "MID", "Ahri"), ("opp", "TOP", "Gwen"), ("my", "BOT", "Senna")]),
        ResponseBranchSpec("Resp 3: 100T MF(BOT)+Leona(SUP) -> C9 Gwen(TOP)", w_100t[2], [("opp", "BOT", "Miss Fortune"), ("opp", "SUP", "Leona"), ("my", "TOP", "Gwen")]),
    ]
    branch_b_resps = [
        ResponseBranchSpec("Actual 100T Yone(MID)+Gwen(TOP) -> C9 Vladimir(TOP)", 1.0, [("opp", "MID", "Yone"), ("opp", "TOP", "Gwen"), ("my", "TOP", "Vladimir")])
    ]

    json_runs = {}
    last_res_a = None
    last_res_b = None
    for N in rollout_grid:
        t0 = time.perf_counter()
        crn = sim.make_crn_bundle(N, seed=42)
        res_a = sim.simulate_mixture_branch(N, 2, 2, False, ctx["locked_before"], ctx["r1_bans"], {"JGL": "Trundle", "MID": "Yone"}, {"JGL": "Pantheon"}, branch_a_resps, crn)
        res_b = sim.simulate_mixture_branch(N, 2, 2, False, ctx["locked_before"], ctx["r1_bans"], {"JGL": "Trundle", "SUP": "Leona"}, {"JGL": "Pantheon"}, branch_b_resps, crn)
        t_ms = (time.perf_counter() - t0) * 1000.0

        res_a_ind = sim.simulate_mixture_branch(N, 2, 2, False, ctx["locked_before"], ctx["r1_bans"], {"JGL": "Trundle", "MID": "Yone"}, {"JGL": "Pantheon"}, branch_a_resps, sim.make_crn_bundle(N, seed=101))
        res_b_ind = sim.simulate_mixture_branch(N, 2, 2, False, ctx["locked_before"], ctx["r1_bans"], {"JGL": "Trundle", "SUP": "Leona"}, {"JGL": "Pantheon"}, branch_b_resps, sim.make_crn_bundle(N, seed=202))
        st = compute_paired_stats(res_a["bo5_won"], res_b["bo5_won"], res_a_ind["bo5_won"], res_b_ind["bo5_won"])
        json_runs[str(N)] = {"runtime_ms": round(t_ms, 2), **st}
        last_res_a, last_res_b = res_a, res_b
        print(
            f"  N={N:6,d} | Runtime: {t_ms:6.2f} ms | "
            f"Branch A (Yone) Bo5 EV: {100*st['ev_a']:5.2f}% | Branch B (Leona -> Vlad) Bo5 EV: {100*st['ev_b']:5.2f}%"
        )
        print(
            f"           | Delta Bo5 EV (A-B): {100*st['delta_ev']:+5.2f}% | "
            f"Paired SE: {100*st['se_paired']:.3f}% vs Indep SE: {100*st['se_indep']:.3f}% "
            f"(SE Red: {st['se_reduction']:.2f}x, VRF: {st['vrf']:.1f}x, rho={st['corr_rho']:.3f})"
        )
        print(
            f"           | 95% Paired CI: [{100*st['ci95_lo']:+.2f}%, {100*st['ci95_hi']:+.2f}%] "
            f"(z={st['z_stat']:+.2f}, p={st['p_val']:.4g})"
        )

    if last_res_a is not None and last_res_b is not None:
        print(f"\n  [Case 3 Interactive Coach Override — 100T seq 10-11 Responses (N={n_max:,d} CRN, MODEL-ESTIMATED)]:")
        b_bo5 = last_res_b["bo5_won"]
        for resp, r_out in last_res_a["per_resp"]:
            d = r_out["bo5_won"].astype(np.float64) - b_bo5.astype(np.float64)
            se = float(d.std(ddof=1) / math.sqrt(n_max))
            print(
                f"    {resp.label:58s} | Prior={100*resp.prior_prob:4.1f}% | Bo5 EV={100*r_out['bo5_won'].mean():5.2f}% | "
                f"dBo5 vs B={100*d.mean():+6.2f}% [{100*(d.mean()-1.96*se):+.2f}%, {100*(d.mean()+1.96*se):+.2f}%]"
            )
    return {"series_id": "2825047", "game": 5, "seq": 9, "runs": json_runs}


def main() -> None:
    parser = argparse.ArgumentParser(description="Experiment 2: CRN Paired Bo5 Opponent-Response Branching Audit")
    parser.add_argument("--cache", type=str, default=None, help="Path to lol_745_extracted.json")
    parser.add_argument(
        "--rollouts",
        type=str,
        default="1000,10000",
        help="Comma-separated rollout counts to benchmark (default: 1000,10000)",
    )
    parser.add_argument("--out-json", type=str, default=None, help="Optional path to save structured JSON summary")
    args = parser.parse_args()

    rollout_grid = [int(x.strip()) for x in args.rollouts.split(",") if x.strip()]
    cache_path = resolve_cache_path(args.cache)
    all_series = json.loads(cache_path.read_text(encoding="utf-8"))
    states = build_all_causal_states(all_series, ["2796222", "2796218", "2825047"])

    c1 = run_case_1_2796222(*states["2796222"], rollout_grid=rollout_grid)
    c2 = run_case_2_2796218(*states["2796218"], rollout_grid=rollout_grid)
    c3 = run_case_3_2825047(*states["2825047"], rollout_grid=rollout_grid)

    write_optional_json(
        args.out_json,
        {"rollouts": rollout_grid, "cases": {"2796222": c1, "2796218": c2, "2825047": c3}},
    )


if __name__ == "__main__":
    main()
