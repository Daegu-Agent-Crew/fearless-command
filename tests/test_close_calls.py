"""Close-call grouping tests. Runs without GRID data: python tests/test_close_calls.py"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent
sys.path[:0] = [str(REPO_ROOT / "backend"), str(TESTS_DIR)]

from engine import CLOSE_CALL_MARGIN_PP, ROLES, FearlessCommandEngine, annotate_close_calls  # noqa: E402
from synthetic_cache import write_cache  # noqa: E402

_ENGINE: FearlessCommandEngine | None = None


def engine() -> FearlessCommandEngine:
    global _ENGINE
    if _ENGINE is None:
        with tempfile.TemporaryDirectory() as tmp:
            _ENGINE = FearlessCommandEngine()
            _ENGINE.fit_from_cache(write_cache(Path(tmp) / "cache.json"))
    return _ENGINE


def analyze(eng: FearlessCommandEngine, **kw) -> dict:
    args = dict(
        my_tid="t1", opp_tid="t2",
        my_roster={r: f"t1_{r}" for r in ROLES}, opp_roster={r: f"t2_{r}" for r in ROLES},
        seq=9, game_number=1, my_wins=0, opp_wins=0, my_is_blue=False, blue_has_first_pick=True,
        locked_prior=set(), bans_now=set(), my_picks_map={}, opp_picks_map={}, n_rollouts=2000,
    )
    return eng.analyze_decision_turn(**{**args, **kw})


def _recs(*scores: float) -> list[dict]:
    return [{"champion": f"C{i}", "est_bo5_ev": s, "delay_risk_ev": 0.0, "crn_paired_se": 0.2} for i, s in enumerate(scores)]


def test_margin_boundary():
    lead = 60.0
    recs = _recs(lead, lead - CLOSE_CALL_MARGIN_PP, lead - CLOSE_CALL_MARGIN_PP - 0.001)
    out = annotate_close_calls(recs, {r["champion"]: 0.0 for r in recs})
    assert out["champions"] == ["C0", "C1"], out
    assert [r["is_close_call"] for r in recs] == [True, True, False]


def test_standard_error_widens_the_group():
    recs = _recs(60.0, 58.8)
    assert not annotate_close_calls(recs, {"C0": 0.0, "C1": 0.1})["is_close"]
    assert annotate_close_calls(recs, {"C0": 0.0, "C1": 0.11})["is_close"]


def test_compares_with_leader_only():
    recs = _recs(60.0, 59.2, 58.4)  # C1~C0 and C2~C1, but C2 is 1.6 behind the leader
    assert annotate_close_calls(recs, {r["champion"]: 0.0 for r in recs})["champions"] == ["C0", "C1"]


def test_lone_leader_and_empty():
    recs = _recs(60.0, 50.0)
    out = annotate_close_calls(recs)
    assert out["is_close"] is False and out["champions"] == ["C0"] and not recs[0]["is_close_call"]
    assert annotate_close_calls([])["champions"] == []


def test_identical_champions_tie():
    eng = engine()
    # Give two unseen champions exactly the same history on the same player.
    for ch in ("Twin A", "Twin B"):
        eng.hist_champ_role[ch][ROLES.index("MID")] = 30
        eng.champ_games[ch], eng.champ_wins[ch] = 30, 24
        eng.player_champ_n["t1_MID"][ch], eng.player_champ_w["t1_MID"][ch] = 40, 34
    out = analyze(eng)
    twins = [r for r in out["recommendations"] if r["champion"].startswith("Twin")]
    assert len(twins) == 2, [r["champion"] for r in out["recommendations"]]
    assert twins[0]["ranking_score"] == twins[1]["ranking_score"]
    assert twins[0]["is_close_call"] == twins[1]["is_close_call"]
    # Drafting one twin leaves the other in the pool, so neither can be a clear favourite over the other.
    if out["recommendations"][0]["champion"].startswith("Twin"):
        assert {"Twin A", "Twin B"} <= set(out["close_call"]["champions"])


def test_live_output_is_consistent_repeatable_and_serializable():
    a, b = analyze(engine()), analyze(engine())
    strip = lambda recs: [{k: v for k, v in r.items() if k != "runtime_ms"} for r in recs]  # noqa: E731
    assert strip(a["recommendations"]) == strip(b["recommendations"])
    json.dumps(a)
    recs, cc = a["recommendations"], a["close_call"]
    assert cc["method"] == "paired_crn"
    assert recs[0]["gap_pp"] == 0 and all(r["gap_pp"] >= 0 for r in recs)
    assert [r["champion"] for r in recs if r["is_close_call"]] == (cc["champions"] if cc["is_close"] else [])
    assert any(r["gap_se_pp"] > 0 for r in recs[1:])


def test_snapshot_has_close_calls():
    snap = json.loads((REPO_ROOT / "frontend/src/data/demoSnapshot.json").read_text(encoding="utf-8"))
    for pid, detail in snap["preset_details"].items():
        an = detail["analysis"]
        saved = [dict(r) for r in an["recommendations"]]
        assert an["close_call"]["champions"][0] == saved[0]["champion"], pid
        if an["close_call"]["method"] == "estimated_se":
            assert annotate_close_calls(saved) == an["close_call"], pid
            assert saved == an["recommendations"], pid


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
