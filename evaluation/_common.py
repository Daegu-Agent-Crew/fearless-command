"""
Shared strictly causal evaluation primitives and cache resolution for FEARLESS COMMAND.

Zero external references outside the `fearless-command` repository.
Reads local GRID cache ONLY from:
  1. Explicit `--cache` CLI argument
  2. `FC_LOCAL_CACHE` environment variable
  3. `<repo>/backend/cache/lol_745_extracted.json`
  4. `<repo>/../data/lol_745_extracted.json`
"""

from __future__ import annotations

import json
import math
import os
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import linear_sum_assignment
from sklearn.metrics import log_loss, roc_auc_score

REPO_ROOT = Path(__file__).resolve().parent.parent
ROLES = ["TOP", "JGL", "MID", "BOT", "SUP"]


def resolve_cache_path(override: str | Path | None = None) -> Path:
    """Resolve the local extracted GRID LoL JSON cache or raise an actionable error."""
    candidates: list[Path] = []
    if override:
        candidates.append(Path(override).expanduser())
    env_cache = os.environ.get("FC_LOCAL_CACHE")
    if env_cache:
        candidates.append(Path(env_cache).expanduser())
    candidates.append(REPO_ROOT / "backend" / "cache" / "lol_745_extracted.json")
    candidates.append(REPO_ROOT.parent / "data" / "lol_745_extracted.json")

    for path in candidates:
        if path.is_file():
            return path.resolve()

    searched = "\n  - ".join(str(p) for p in candidates)
    raise FileNotFoundError(
        "Local GRID LoL cache (lol_745_extracted.json) was not found.\n"
        f"Searched:\n  - {searched}\n\n"
        "Build the gitignored local cache from the official hackathon starter data repository:\n"
        "  python backend/build_cache.py --data-dir ../stl-hackathon-2026-grid-starter\n"
        "Or point directly to an existing cache via --cache / FC_LOCAL_CACHE."
    )


def write_optional_json(out_path: str | Path | None, payload: dict[str, Any]) -> None:
    """Write structured audit JSON ONLY when --out-json is explicitly provided."""
    if not out_path:
        return
    target = Path(out_path).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\n[Saved JSON report] {target}")


def postgame_stat_matrix(players: list[dict[str, Any]]) -> np.ndarray:
    """Post-game in-game stat likelihood (USED STRICTLY AFTER A GAME FINISHES to record historical ground truth)."""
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
        laner_pen = -6.0 * (1.0 if p["jg_cs"] > 75 else 0.0) - 6.0 * (
            1.0 if (p["cs"] < 90 and vpm_r > 0.75) else 0.0
        )
        mat[i, 0] = laner_pen
        mat[i, 2] = laner_pen
        mat[i, 3] = laner_pen
    return mat


def is_canonical_postgame(players: list[dict[str, Any]]) -> bool:
    if len(players) != 5:
        return False
    jg_idx = max(range(5), key=lambda i: players[i]["jg_cs"])
    sup_cs = min(range(5), key=lambda i: players[i]["cs"])
    sup_v = max(range(5), key=lambda i: players[i]["vpm"])
    return jg_idx == 1 and players[1]["jg_cs"] >= 60 and sup_cs == 4 and sup_v == 4


class StrictCausalEngine:
    """
    100% Strictly Causal Engine:
    - ZERO future data
    - Pre-game role inference uses ONLY past player role counts + past champion role counts
    - Post-game stats (jg_cs, cs, vpm, gold, objectives) are touched ONLY inside update_after_game()
    """

    def __init__(self):
        # Historical role counters (updated strictly post-game)
        self.hist_player_role = defaultdict(Counter)
        self.hist_champ_role = defaultdict(Counter)

        # Team strength & .zst macro
        self.team_elo = defaultdict(lambda: 1500.0)
        self.team_macro = defaultdict(lambda: defaultdict(list))

        # Champion stats & 8D structural embeddings
        self.champ_games = Counter()
        self.champ_wins = Counter()
        self.champ_struct = defaultdict(lambda: defaultdict(list))

        # Synergy & lane matchups
        self.synergy_w = Counter()
        self.synergy_n = Counter()
        self.lane_w = Counter()
        self.lane_n = Counter()

        # Player-aware pools
        self.player_champ_n = defaultdict(Counter)
        self.player_champ_w = defaultdict(Counter)
        self.player_champ_kda = defaultdict(lambda: defaultdict(list))
        self.player_kda_all = defaultdict(list)

    def infer_roles_pregame(self, players: list[dict[str, Any]]) -> list[str]:
        """STRICTLY PRE-GAME: uses ONLY past player & past champion priors (zero post-game stats)."""
        score = np.zeros((5, 5), dtype=np.float64)
        for i, p in enumerate(players):
            pid = p["player_id"]
            ch = p["champion"]
            p_tot = sum(self.hist_player_role[pid].values())
            c_tot = sum(self.hist_champ_role[ch].values())
            for r in range(5):
                p_prob = (self.hist_player_role[pid][r] + 0.15) / (p_tot + 0.75)
                c_prob = (self.hist_champ_role[ch][r] + 0.25) / (c_tot + 1.25)
                w_p = 5.0 if p_tot >= 2 else (2.5 if p_tot == 1 else 0.0)
                w_c = 2.5 if c_tot >= 2 else 0.8
                score[i, r] = w_p * math.log(p_prob) + w_c * math.log(c_prob)
        _, col_ind = linear_sum_assignment(-score)
        return [ROLES[c] for c in col_ind]

    def recover_roles_postgame(self, players: list[dict[str, Any]]) -> list[str]:
        """POST-GAME ONLY: uses realized jg_cs/cs/vpm + past priors to record true roles for future games."""
        score = postgame_stat_matrix(players)
        canon = is_canonical_postgame(players)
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

    def get_player_mastery(self, pid: str, ch: str) -> tuple[float, float, float]:
        n = self.player_champ_n[pid][ch]
        w = self.player_champ_w[pid][ch]
        prior_wr = self.get_champ_wr(ch)
        wr = (w + 3.0 * prior_wr) / (n + 3.0)
        fam = math.log1p(n)
        p_base = float(np.mean(self.player_kda_all[pid][-25:])) if self.player_kda_all[pid] else 4.0
        if n > 0:
            kd = (float(np.mean(self.player_champ_kda[pid][ch])) - p_base) * (n / (n + 2.0))
        else:
            kd = -0.35
        return wr, fam, kd

    def get_champ_embedding(self, ch: str) -> np.ndarray:
        st = self.champ_struct[ch]
        if not st["dmg_pct"]:
            return np.array([20.0, 20.0, 20.0, 1.3, 60.0, 1.5, 0.0, 0.0], dtype=np.float64)
        swr = (sum(st["short_w"]) + 1.0) / (len(st["short_w"]) + 2.0)
        lwr = (sum(st["long_w"]) + 1.0) / (len(st["long_w"]) + 2.0)
        rc = self.hist_champ_role[ch]
        rtot = sum(rc.values()) or 1
        ent = -sum((c / rtot) * math.log2(c / rtot) for c in rc.values() if c > 0)
        return np.array(
            [
                float(np.mean(st["dmg_pct"])),
                float(np.mean(st["tank_pct"])),
                float(np.mean(st["gold_pct"])),
                float(np.mean(st["vpm"])),
                float(np.mean(st["kp"])),
                float(np.mean(st["grubs"])),
                lwr - swr,
                ent,
            ],
            dtype=np.float64,
        )

    def get_team_macro_vec(self, tid: str) -> np.ndarray:
        tm = self.team_macro[tid]
        if not tm["gd"]:
            return np.array([0.0, 0.5, 0.5, 1.5, 0.0, 0.5], dtype=np.float64)
        return np.array(
            [
                float(np.mean(tm["gd"][-20:])) / 1000.0,
                float(np.mean(tm["fb"][-20:])),
                float(np.mean(tm["ft"][-20:])),
                float(np.mean(tm["grubs"][-20:])),
                float(np.mean(tm["scuttler_diff"][-20:])),
                float(np.mean(tm["win"][-20:])),
            ],
            dtype=np.float64,
        )

    def count_rem_comfort(self, pid: str, locked: set[str]) -> int:
        return sum(1 for ch, cnt in self.player_champ_n[pid].items() if cnt >= 2 and ch not in locked)

    def extract_blocks_pregame(
        self,
        blue: dict[str, Any],
        red: dict[str, Any],
        b_roles: list[str],
        r_roles: list[str],
        game_num: int,
        locked_before: set[str],
        blue_has_first_pick: int,
    ) -> dict[str, list[float]]:
        b_tid, r_tid = blue["team_id"], red["team_id"]
        b_by_r = {r: p for p, r in zip(blue["players"], b_roles)}
        r_by_r = {r: p for p, r in zip(red["players"], r_roles)}
        b_ord = [b_by_r[r] for r in ROLES]
        r_ord = [r_by_r[r] for r in ROLES]

        # Block 0: Pure Elo
        elo_diff = (self.team_elo[b_tid] - self.team_elo[r_tid]) / 400.0
        blk_elo = [elo_diff]

        # Block 1: First Selection / Side
        blk_first = [float(blue_has_first_pick)]

        # Block 2: Pure Draft (Champ WR + Synergy + Lane Matchup)
        b_cwr = float(np.mean([self.get_champ_wr(p["champion"]) for p in b_ord]))
        r_cwr = float(np.mean([self.get_champ_wr(p["champion"]) for p in r_ord]))
        b_syn = np.mean(
            [
                (self.synergy_w[tuple(sorted([b_ord[i]["champion"], b_ord[j]["champion"]]))] + 2.0)
                / (self.synergy_n[tuple(sorted([b_ord[i]["champion"], b_ord[j]["champion"]]))] + 4.0)
                for i in range(5)
                for j in range(i + 1, 5)
            ]
        )
        r_syn = np.mean(
            [
                (self.synergy_w[tuple(sorted([r_ord[i]["champion"], r_ord[j]["champion"]]))] + 2.0)
                / (self.synergy_n[tuple(sorted([r_ord[i]["champion"], r_ord[j]["champion"]]))] + 4.0)
                for i in range(5)
                for j in range(i + 1, 5)
            ]
        )
        lane_adv = float(
            np.mean(
                [
                    (self.lane_w[(b_ord[i]["champion"], r_ord[i]["champion"])] + 2.0)
                    / (self.lane_n[(b_ord[i]["champion"], r_ord[i]["champion"])] + 4.0)
                    - 0.5
                    for i in range(5)
                ]
            )
        )
        blk_draft = [b_cwr - r_cwr, float(b_syn - r_syn), lane_adv]

        # Block 3: Player-Aware + Fearless Comfort
        b_m = [self.get_player_mastery(p["player_id"], p["champion"]) for p in b_ord]
        r_m = [self.get_player_mastery(p["player_id"], p["champion"]) for p in r_ord]
        b_unfam = sum(1 for p in b_ord if self.player_champ_n[p["player_id"]][p["champion"]] <= 1)
        r_unfam = sum(1 for p in r_ord if self.player_champ_n[p["player_id"]][p["champion"]] <= 1)
        b_rem = min(self.count_rem_comfort(p["player_id"], locked_before) for p in b_ord)
        r_rem = min(self.count_rem_comfort(p["player_id"], locked_before) for p in r_ord)
        blk_player = [
            float(np.mean([x[0] for x in b_m]) - np.mean([x[0] for x in r_m])),
            float(np.mean([x[1] for x in b_m]) - np.mean([x[1] for x in r_m])),
            float(np.mean([x[2] for x in b_m]) - np.mean([x[2] for x in r_m])),
            float(r_unfam - b_unfam),
            float(b_rem - r_rem),
        ]

        # Block 4: 8D Structural Composition Embeddings
        b_embs = np.stack([self.get_champ_embedding(p["champion"]) for p in b_ord])
        r_embs = np.stack([self.get_champ_embedding(p["champion"]) for p in r_ord])
        blk_struct = [
            float(np.std(b_embs[:, 0]) - np.std(r_embs[:, 0])),
            float(np.max(b_embs[:, 1]) - np.max(r_embs[:, 1])),
            float(np.mean(b_embs[:, 5]) - np.mean(r_embs[:, 5])),
            float(np.mean(b_embs[:, 6]) - np.mean(r_embs[:, 6])),
            float(np.sum(b_embs[:, 7]) - np.sum(r_embs[:, 7])),
        ]

        # Block 5: .zst Team Macro Identity (pre-game team macro averages)
        b_mac = self.get_team_macro_vec(b_tid)
        r_mac = self.get_team_macro_vec(r_tid)
        blk_macro = (b_mac - r_mac).tolist()

        return {
            "elo": blk_elo,
            "first": blk_first,
            "draft": blk_draft,
            "player": blk_player,
            "struct": blk_struct,
            "macro": blk_macro,
        }

    def update_after_game(
        self,
        blue: dict[str, Any],
        red: dict[str, Any],
        b_true_roles: list[str],
        r_true_roles: list[str],
        duration_sec: float,
    ) -> None:
        b_tid, r_tid = blue["team_id"], red["team_id"]
        b_won = 1.0 if blue["won"] else 0.0
        ea = 1.0 / (1.0 + 10.0 ** ((self.team_elo[r_tid] - self.team_elo[b_tid]) / 400.0))
        self.team_elo[b_tid] += 24.0 * (b_won - ea)
        self.team_elo[r_tid] += 24.0 * ((1.0 - b_won) - (1.0 - ea))

        for t, opp, roles in ((blue, red, b_true_roles), (red, blue, r_true_roles)):
            tid = t["team_id"]
            won = 1 if t["won"] else 0
            tm = self.team_macro[tid]
            tm["gd"].append(t["gold_diff"])
            tm["fb"].append(1 if t["first_kill"] else 0)
            tm["ft"].append(1 if t["first_tower"] else 0)
            tm["grubs"].append(t["void_grubs"])
            tm["scuttler_diff"].append(
                (t["scuttler_top"] + t["scuttler_bot"]) - (opp["scuttler_top"] + opp["scuttler_bot"])
            )
            tm["win"].append(won)

            tot_dt = sum(p["dmg_taken"] for p in t["players"]) or 1.0
            tot_g = sum(p["gold"] for p in t["players"]) or 1.0
            for p, role in zip(t["players"], roles):
                ch, pid = p["champion"], p["player_id"]
                r_idx = ROLES.index(role)
                self.hist_player_role[pid][r_idx] += 1
                self.hist_champ_role[ch][r_idx] += 1
                self.champ_games[ch] += 1
                self.champ_wins[ch] += won
                self.player_champ_n[pid][ch] += 1
                self.player_champ_w[pid][ch] += won
                self.player_champ_kda[pid][ch].append(p["kda"])
                self.player_kda_all[pid].append(p["kda"])

                st = self.champ_struct[ch]
                st["dmg_pct"].append(p["dmg_pct"])
                st["tank_pct"].append(100.0 * p["dmg_taken"] / tot_dt)
                st["gold_pct"].append(100.0 * p["gold"] / tot_g)
                st["vpm"].append(p["vpm"])
                st["kp"].append(p["kp"])
                st["grubs"].append(t["void_grubs"])
                if duration_sec > 0:
                    if duration_sec < 1860:
                        st["short_w"].append(won)
                    elif duration_sec >= 2040:
                        st["long_w"].append(won)

            ps = t["players"]
            for i in range(len(ps)):
                for j in range(i + 1, len(ps)):
                    k = tuple(sorted([ps[i]["champion"], ps[j]["champion"]]))
                    self.synergy_n[k] += 1
                    self.synergy_w[k] += won

        b_by_r = {r: p["champion"] for p, r in zip(blue["players"], b_true_roles)}
        r_by_r = {r: p["champion"] for p, r in zip(red["players"], r_true_roles)}
        for r in ROLES:
            bc, rc = b_by_r[r], r_by_r[r]
            self.lane_n[(bc, rc)] += 1
            self.lane_n[(rc, bc)] += 1
            if blue["won"]:
                self.lane_w[(bc, rc)] += 1
            else:
                self.lane_w[(rc, bc)] += 1


def series_bootstrap_diff(
    y_true: np.ndarray,
    p_model: np.ndarray,
    p_base: np.ndarray,
    series_ids: list[str],
    metric: str = "auc",
    n_boot: int = 2000,
    seed: int = 42,
) -> tuple[float, float, float]:
    """Clustered bootstrap by series_id for Delta metric (p_model - p_base)."""
    rng = np.random.default_rng(seed)
    by_s = defaultdict(list)
    for idx, sid in enumerate(series_ids):
        by_s[sid].append(idx)
    uniq_s = list(by_s.keys())
    n_s = len(uniq_s)
    diffs = []
    for _ in range(n_boot):
        sampled = rng.choice(uniq_s, size=n_s, replace=True)
        idxs = [i for sid in sampled for i in by_s[sid]]
        yt = y_true[idxs]
        if len(np.unique(yt)) < 2:
            continue
        if metric == "auc":
            d = roc_auc_score(yt, p_model[idxs]) - roc_auc_score(yt, p_base[idxs])
        elif metric == "logloss":
            d = log_loss(yt, p_model[idxs]) - log_loss(yt, p_base[idxs])
        else:
            raise ValueError(f"Unsupported metric: {metric}")
        diffs.append(d)
    arr = np.array(diffs, dtype=np.float64)
    return float(np.mean(arr)), float(np.percentile(arr, 2.5)), float(np.percentile(arr, 97.5))
