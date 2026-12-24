"""Custom draft API tests on synthetic matches. Runs without GRID data: python tests/test_custom_draft.py"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR.parent / "backend"), str(TESTS_DIR)]

from fastapi import HTTPException  # noqa: E402

import main as api  # noqa: E402
from custom_draft import CustomDraftRequest  # noqa: E402
from synthetic_cache import ORDER, PICK_STEPS, POOLS, ROLES, write_cache  # noqa: E402

_TMP = tempfile.TemporaryDirectory()
CACHE = str(write_cache(Path(_TMP.name) / "cache.json"))
FILLER = [f"Filler {i}" for i in range(20)]
MODEL_TURNS = {7, 9, 11, 12, 17}


def run(**kw) -> dict:
    os.environ["FC_LOCAL_CACHE"] = CACHE
    args = dict(my_team_id="t1", opp_team_id="t2", my_side="blue", first_pick_side="blue", n_rollouts=500)
    return api.analyze_custom_draft(CustomDraftRequest(**{**args, **kw}))


def fails(status: int, text: str, **kw) -> None:
    try:
        run(**kw)
    except HTTPException as exc:
        assert exc.status_code == status and text in str(exc.detail), (exc.status_code, exc.detail)
        return
    raise AssertionError(f"expected {status}: {text}")


def board(steps: int) -> list[str]:
    """A legal draft of `steps` steps: known champions for picks, one per role per team."""
    pick_no = {"F": 0, "S": 0}
    out = []
    for seq in range(1, steps + 1):
        actor = ORDER[seq - 1]
        if seq in PICK_STEPS:
            out.append(POOLS[ROLES[pick_no[actor]]][0 if actor == "F" else 1])
            pick_no[actor] += 1
        else:
            out.append(FILLER[seq])
    return out


def test_every_pick_turn_for_both_first_pick_sides():
    for my_side in ("blue", "red"):
        for first in ("blue", "red"):
            for seq in sorted(PICK_STEPS):
                mine = (ORDER[seq - 1] == "F") == (my_side == first)
                kw = dict(my_side=my_side, first_pick_side=first, actions=board(seq - 1))
                if not mine:
                    fails(422, "the opponent's pick", **kw)
                    continue
                out = run(**kw)
                an = out["analysis"]
                want = "model" if seq in MODEL_TURNS else "last_pick" if seq >= 19 else "no_opponent_action"
                assert an["seq"] == seq and an["survival_basis"] == want, (seq, an["survival_basis"])
                if want != "model":
                    assert all(r["p_survive"] == 100.0 and r["delay_risk_ev"] == 0 for r in an["recommendations"])
                used = set(kw["actions"])
                assert an["recommendations"] and not used & {r["champion"] for r in an["recommendations"]}
                assert set(out["my_picks_map"].values()) | set(out["opp_picks_map"].values()) <= used
                current = [t for t in out["turn_timeline"] if t["status"] == "current"]
                assert len(current) == 1 and current[0]["slot_label"][0] == my_side[0].upper()
                if seq == 20:
                    assert an["response_branches"] == []
                if want == "no_opponent_action":
                    assert not any((b["branch_b_opp_take"] or {}).get("taken_branch_a") for b in an["response_branches"])


def test_rejects_bad_input():
    six = board(6)
    fails(404, "Unknown team", my_team_id="nope", actions=six)
    fails(422, "two different teams", opp_team_id="t1", actions=six)
    fails(422, "used twice", actions=[*six[:5], six[0].upper()])
    fails(422, "used twice", my_wins=1, locked_prior=[six[0]], actions=six)
    fails(422, "cannot be skipped", actions=[*six, None])
    fails(422, "your ban", actions=[])
    fails(422, "complete", actions=board(20))
    fails(422, "at most 0", locked_prior=["Corki"], actions=six)
    fails(422, "not been picked", role_overrides={"Corki": "MID"}, actions=six)
    fails(422, "no longer available", focus_candidate=six[0], actions=six)
    fails(422, "Invalid champion name", actions=[*six[:5], "  "])
    nine = board(9)
    fails(422, "share a role", role_overrides={nine[7]: "TOP", nine[8]: "TOP"}, actions=nine)
    for bad in ({"my_wins": 3}, {"my_side": "green"}, {"role_overrides": {"x": "ADC"}}, {"n_rollouts": 10}):
        try:
            CustomDraftRequest(**{**dict(my_team_id="a", opp_team_id="b", my_side="blue", first_pick_side="blue"), **bad})
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")


def test_skipped_bans_warnings_and_name_case():
    out = run(actions=[None, None, "topchamp 05", None, None, "Brand New"], my_wins=1)
    assert out["bans_my"] == ["Topchamp 05"] and out["bans_opp"] == ["Brand New"]
    assert any("normally has 10" in w for w in out["warnings"])
    assert any("Brand New" in w and "Topchamp" not in w for w in out["warnings"])


def test_role_override_moves_the_pick():
    ten = board(9)
    mid_pick = ten[6]
    auto = run(actions=ten)
    role = next(r for r, c in auto["my_picks_map"].items() if c == mid_pick)
    other = next(r for r in ROLES if r not in auto["my_picks_map"])
    moved = run(actions=ten, role_overrides={mid_pick: other})
    assert role != other and moved["my_picks_map"][other] == mid_pick


def test_game_five_with_forty_locks():
    locked = [c for role in ROLES for c in POOLS[role][2:10]]
    out = run(my_wins=2, opp_wins=2, locked_prior=locked, actions=board(6))
    assert out["analysis"]["game_number"] == 5
    assert not any("normally has" in w for w in out["warnings"])  # only the made-up bans are flagged
    assert not set(locked) & {r["champion"] for r in out["analysis"]["recommendations"]}


def test_focus_candidate_is_scored():
    out = run(actions=board(6), focus_candidate="Midchamp 09")
    assert out["analysis"]["focus_candidate"] == "Midchamp 09"


def test_without_cache_returns_503():
    os.environ["FC_LOCAL_CACHE"] = CACHE + ".missing"
    req = CustomDraftRequest(my_team_id="t1", opp_team_id="t2", my_side="blue", first_pick_side="blue")
    try:
        api.analyze_custom_draft(req)
    except HTTPException as exc:
        assert exc.status_code == 503 and "build_cache.py" in exc.detail
        return
    raise AssertionError("expected 503")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
