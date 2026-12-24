"""
Deterministic synthetic match cache in the `backend/build_cache.py` output shape.

Lets the live engine and API be tested without GRID data. Teams, players and results are invented;
nothing here is derived from GRID. Two copies of a player's record can be made identical on purpose.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

ROLES = ["TOP", "JGL", "MID", "BOT", "SUP"]
POOLS = {role: [f"{role.title()}champ {i:02d}" for i in range(18)] for role in ROLES}
TEAMS = [("t1", "Alpha Test"), ("t2", "Bravo Test"), ("t3", "Carol Test"), ("t4", "Delta Test")]
# Same 20-step order the engine uses; F = first-pick team, S = the other team.
ORDER = "FSFSFSFSSFFSSFSFSFFS"
PICK_STEPS = {7, 8, 9, 10, 11, 12, 17, 18, 19, 20}
STATS = {  # role -> (lane cs, jungle cs, vision per minute); keeps post-game role recovery unambiguous
    "TOP": (240, 10, 0.8), "JGL": (40, 170, 1.2), "MID": (260, 12, 0.9), "BOT": (290, 14, 0.7), "SUP": (25, 0, 3.0),
}


def _player(tid: str, role: str, champ: str, slot: int) -> dict:
    cs, jg_cs, vpm = STATS[role]
    return {
        "slot": slot, "player_id": f"{tid}_{role}", "name": f"{tid}-{role}", "champion": champ,
        "kills": 2, "deaths": 2, "assists": 5, "kda": 3.5, "kp": 60.0, "dmg": 15000, "dmg_pct": 20.0,
        "dmg_taken": 20000, "dmg_per_gold": 1.0, "gold": 12000, "vision": 40.0, "vpm": vpm,
        "cs": cs, "jg_cs": jg_cs, "wards": 10, "first_kill": False,
    }


def _game(rng: random.Random, number: int, blue: tuple, red: tuple, locked: set[str]) -> dict:
    free = {r: [c for c in POOLS[r] if c not in locked] for r in ROLES}
    # Low indexes are more popular, so players build recognisable pools.
    ranked = {r: sorted(free[r], key=lambda c: POOLS[r].index(c) + rng.random() * 9) for r in ROLES}
    picks = {blue[0]: {r: ranked[r][0] for r in ROLES}, red[0]: {r: ranked[r][1] for r in ROLES}}
    bans = [c for r in ROLES for c in ranked[r][2:4]]
    rng.shuffle(bans)
    first, second = (blue, red) if rng.random() < 0.6 else (red, blue)
    queues = {t[0]: rng.sample(ROLES, 5) for t in (blue, red)}
    draft = []
    for seq, actor in enumerate(ORDER, 1):
        tid = (first if actor == "F" else second)[0]
        if seq in PICK_STEPS:
            champ, kind = picks[tid][queues[tid].pop()], "pick"
        else:
            champ, kind = bans.pop(), "ban"
        draft.append({"seq": seq, "type": kind, "team_id": tid, "champion": champ, "champion_id": champ})

    strength = {"t1": 0.3, "t2": 0.2, "t3": -0.1, "t4": -0.4}
    blue_won = rng.random() < 0.54 + 0.4 * (strength[blue[0]] - strength[red[0]])
    teams = []
    for team, side, won in ((blue, "blue", blue_won), (red, "red", not blue_won)):
        teams.append({
            "team_id": team[0], "name": team[1], "side": side, "won": won,
            "first_kill": won, "first_tower": won, "void_grubs": 2 if won else 1,
            "scuttler_top": 1, "scuttler_bot": 1, "gold_diff": 4000 if won else -4000,
            "players": [_player(team[0], r, picks[team[0]][r], i) for i, r in enumerate(ROLES)],
        })
    return {"game_id": f"g{number}", "game_number": number, "duration_sec": 1700 + rng.random() * 600,
            "draft": draft, "teams": teams}


def build_series(n_series: int = 70, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for i in range(n_series):
        a, b = rng.sample(TEAMS, 2)
        locked: set[str] = set()
        wins = {a[0]: 0, b[0]: 0}
        games = []
        while max(wins.values()) < 3 and len(games) < 5:
            blue, red = (a, b) if rng.random() < 0.5 else (b, a)
            g = _game(rng, len(games) + 1, blue, red, locked)
            games.append(g)
            wins[next(t["team_id"] for t in g["teams"] if t["won"])] += 1
            locked |= {p["champion"] for t in g["teams"] for p in t["players"]}
        out.append({
            "series_id": f"syn{i}", "valid": True, "games": games,
            "scheduled_start": f"2025-{1 + i // 28:02d}-{1 + i % 28:02d}T12:00:00Z",
        })
    return out


def write_cache(path: Path) -> Path:
    path.write_text(json.dumps(build_series()), encoding="utf-8")
    return path
