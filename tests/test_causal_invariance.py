"""
FEARLESS COMMAND — Strict Turn-seq Causal Invariance Verification (Bug 07)

Proves empirically that for ALL 3 Time-Machine presets, the entire pre-decision pipeline
(inferred roles, my_picks_map, opp_picks_map, candidate pool, ordering, p_survive,
delay_risk_ev, est_bo5_ev, response_branches, and scouting) is 100% BITWISE-INVARIANT
to arbitrary mutations of:
  1. Every draft action at seq >= decision_seq (champion names and team IDs)
  2. Every player's post-game champion and post-game box-score stats in the target game
  3. Any subsequent games in the series (game_number > target game_number)
  4. Preset metadata fields actual_c9_pick, recommended_pick, revisit_champion
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from engine import TIME_MACHINE_PRESETS
import main as api_main


def _strip_runtime_ms(obj: Any) -> Any:
    """Recursively remove wall-clock timing fields so deterministic numerical outputs compare bitwise."""
    if isinstance(obj, dict):
        return {
            k: _strip_runtime_ms(v)
            for k, v in obj.items()
            if k not in ("runtime_ms", "branches_runtime_ms")
        }
    if isinstance(obj, list):
        return [_strip_runtime_ms(v) for v in obj]
    return obj


def _mutate_post_decision(series: dict, preset: dict) -> tuple[dict, dict]:
    mut_series = copy.deepcopy(series)
    dec_seq = preset["decision_seq"]
    target_gnum = preset["game_number"]

    fake_post_champs = [
        "Teemo", "Shaco", "Singed", "Master Yi", "Tryndamere",
        "Heimerdinger", "Yorick", "Fizz", "Katarina", "Evelynn",
        "Warwick", "Amumu", "Rammus", "Garen", "Lux",
    ]

    for g in mut_series["games"]:
        if g["game_number"] == target_gnum:
            # 1. Mutate EVERY draft action at seq >= decision_seq
            for idx, act in enumerate(g.get("draft", [])):
                if act["seq"] >= dec_seq:
                    act["champion"] = fake_post_champs[idx % len(fake_post_champs)]
                    act["champion_id"] = f"MUTATED_{idx}"
            # 2. Scramble EVERY player's post-game champion and post-game stats in target game!
            fake_i = 0
            for t in g["teams"]:
                t["won"] = not bool(t.get("won"))
                t["gold_diff"] = -int(t.get("gold_diff", 0))
                for p in t["players"]:
                    p["champion"] = f"POSTGAME_SCRAMBLED_{fake_i}"
                    p["kills"] = 99 - fake_i
                    p["deaths"] = fake_i
                    p["cs"] = 10 + fake_i
                    p["jg_cs"] = 250 - 20 * fake_i
                    p["vpm"] = 0.1 * (fake_i + 1)
                    fake_i += 1
        elif g["game_number"] > target_gnum:
            # 3. Mutate any future games in the series
            for t in g["teams"]:
                for idx, p in enumerate(t["players"]):
                    p["champion"] = f"FUTURE_GAME_{g['game_number']}_{idx}"

    # 4. Mutate post-decision preset metadata fields to ensure none leak into pre-decision analysis
    mut_preset = copy.deepcopy(preset)
    mut_preset["actual_c9_pick"] = "Teemo"
    mut_preset["recommended_pick"] = "Singed"
    mut_preset["revisit_champion"] = "Shaco"
    mut_preset["featured_champ"] = "Master Yi"

    return mut_series, mut_preset


def main() -> int:
    if api_main.resolve_local_cache_path() is None:
        print("FAIL: Local GRID cache required for causal invariance test.")
        return 1

    full_eng = api_main.get_full_engine()
    checked_fields = [
        ("my_team.roster_names", lambda d: d["my_team"]["roster_names"]),
        ("opp_team.roster_names", lambda d: d["opp_team"]["roster_names"]),
        ("my_picks_map", lambda d: d["my_picks_map"]),
        ("opp_picks_map", lambda d: d["opp_picks_map"]),
        ("bans_my", lambda d: d["bans_my"]),
        ("bans_opp", lambda d: d["bans_opp"]),
        ("locked_prior", lambda d: d["locked_prior"]),
        ("turn_timeline", lambda d: d["turn_timeline"]),
        ("analysis.recommendations", lambda d: _strip_runtime_ms(d["analysis"]["recommendations"])),
        ("analysis.revisit_info", lambda d: _strip_runtime_ms(d["analysis"]["revisit_info"])),
        ("analysis.response_branches", lambda d: _strip_runtime_ms(d["analysis"]["response_branches"])),
        ("analysis.focus_candidate", lambda d: d["analysis"]["focus_candidate"]),
        ("analysis.compare_candidate", lambda d: d["analysis"]["compare_candidate"]),
        ("scouting", lambda d: d["scouting"]),
    ]

    failures: list[str] = []
    for preset in TIME_MACHINE_PRESETS:
        pid = preset["id"]
        eng = api_main.get_cutoff_engine(preset["date"])
        orig_series = full_eng.series_by_id[preset["series_id"]]
        mut_series, mut_preset = _mutate_post_decision(orig_series, preset)

        orig_out = api_main.build_preset_payload(eng, orig_series, preset, n_rollouts=5000)
        mut_out = api_main.build_preset_payload(eng, mut_series, mut_preset, n_rollouts=5000)

        preset_ok = True
        for label, getter in checked_fields:
            v_orig = getter(orig_out)
            v_mut = getter(mut_out)
            if v_orig != v_mut:
                preset_ok = False
                failures.append(f"[{pid}] CAUSAL LEAKAGE DETECTED in {label}:\n  orig={v_orig}\n  mut ={v_mut}")

        top = orig_out["analysis"]["recommendations"][0]
        rev = orig_out["analysis"]["revisit_info"]
        status = "PASS (100% bitwise-invariant)" if preset_ok else "FAIL"
        print(
            f"{status} | {pid} | Model #1={top['champion']} ({top['role']}, p_surv={top['p_survive']}%, "
            f"EV={top['est_bo5_ev']}%) | Revisit={rev['champion']} ({rev['role']}, p_surv={rev['p_survive']}%)"
        )

    if failures:
        print("\nCAUSAL INVARIANCE FAILURES:")
        for f in failures:
            print(f)
        return 1

    print("\nPASS: All 3 presets are 100% bitwise causally invariant to post-decision & post-game mutations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
