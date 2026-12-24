"""
FEARLESS COMMAND — Close-Call Equivalence Tiering & Custom Live Draft API Test Suite

Verifies:
  1. Exact Paired-CRN equivalence tiering math across all 3 Time-Machine presets:
     - Priority score consistency: priority_score == round(est_bo5_ev + 3.0 * delay_risk_ev, 3)
     - Independent recomputation of per-rollout paired CRN differences confirms:
         gap <= margin_95 => tied in anchor's tier (is_tied=True)
         gap >  margin_95 => starts a new tier
     - FLY G5 top close call: is_top_close_call=True, rank_label="SIMILAR · TIED #1"
     - FLY G4 clear Corki lead: is_top_close_call=False, rank_label="TOP PICK"
     - Competition ranking invariants (e.g., 1, 1, 3, ...) and close_call_summary consistency
  2. POST /api/draft/custom:
     - Arbitrary non-C9 matchup in Game 3 with Fearless locks, bans, picks, and flipped 2026
       First Selection (my_is_blue=False, blue_has_first_pick=False -> Red First Pick)
     - Returns valid analysis (close_call_summary, recommendations, response_branches) +
       scouting with all 4 statuses (PICKED, BANNED, LOCKED, AVAILABLE)
     - Rejects duplicate champion across locked_prior & my_picks_map with HTTP 422
     - Rejects same team vs same team with HTTP 422
     - Rejects invalid Bo5 score / invalid role / 5 filled picks with HTTP 422
     - Returns HTTP 503 with clear build_cache.py guidance when local GRID cache is missing
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import numpy as np
from fastapi import HTTPException

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from engine import ROLES, TIME_MACHINE_PRESETS
import main as api_main


def _recompute_score_vectors(eng, detail: dict, n_rollouts: int = 5000) -> dict[str, np.ndarray]:
    """Independently recompute exact per-rollout priority score vectors using simulate_crn_branch_pair."""
    preset = detail["preset"]
    full_eng = api_main.get_full_engine()
    series = full_eng.series_by_id[preset["series_id"]]
    games = sorted(series["games"], key=lambda x: x["game_number"])
    target_g = next(g for g in games if g["game_number"] == preset["game_number"])
    c9_t = next(t for t in target_g["teams"] if "cloud9" in t["name"].lower())
    opp_t = next(t for t in target_g["teams"] if "cloud9" not in t["name"].lower())

    c9_players_pre = [{"player_id": p["player_id"], "name": p["name"], "champion": ""} for p in c9_t["players"]]
    opp_players_pre = [{"player_id": p["player_id"], "name": p["name"], "champion": ""} for p in opp_t["players"]]
    c9_roles = eng.infer_roles_pregame(c9_players_pre)
    opp_roles = eng.infer_roles_pregame(opp_players_pre)
    my_roster = {r: p["player_id"] for p, r in zip(c9_players_pre, c9_roles)}
    opp_roster = {r: p["player_id"] for p, r in zip(opp_players_pre, opp_roles)}

    locked_prior = set(detail["locked_prior"])
    bans_now = set(detail["bans_my"]) | set(detail["bans_opp"])
    my_picks_map = dict(detail["my_picks_map"])
    opp_picks_map = dict(detail["opp_picks_map"])
    unavail = locked_prior | bans_now | set(my_picks_map.values()) | set(opp_picks_map.values())
    open_opp_roles = [r for r in ROLES if r not in opp_picks_map]
    my_is_blue = detail["my_team"]["side"] == "blue"
    blue_has_fp = detail["blue_has_first_pick"]

    vecs: dict[str, np.ndarray] = {}
    for rec in detail["analysis"]["recommendations"]:
        ch = rec["champion"]
        role = rec["role"]
        sf = eng.extract_survival_features(
            ch, preset["decision_seq"], c9_t["team_id"], opp_t["team_id"],
            my_roster, opp_roster, list(my_picks_map.values()), list(opp_picks_map.values()),
            unavail, preset["game_number"], int(blue_has_fp),
        )
        p_lost = 1.0 - eng.predict_survival_prob(sf)

        my_if_lock = dict(my_picks_map)
        my_if_lock[role] = ch
        opp_if_lock = dict(opp_picks_map)

        opp_if_stolen = dict(opp_picks_map)
        opp_steal_role = role if role in open_opp_roles else (open_opp_roles[0] if open_opp_roles else role)
        opp_if_stolen[opp_steal_role] = ch
        my_if_stolen = dict(my_picks_map)
        fb_champ = eng._fast_pool_metrics(my_roster[role], unavail | {ch})[0]
        if fb_champ:
            my_if_stolen[role] = fb_champ

        crn = eng.simulate_crn_branch_pair(
            c9_t["team_id"], opp_t["team_id"], my_roster, opp_roster,
            preset["c9_wins"], preset["opp_wins"], my_is_blue,
            locked_prior, bans_now,
            my_if_lock, opp_if_lock,
            my_if_stolen, opp_if_stolen,
            n_rollouts=n_rollouts,
            seed=2026,
            return_vectors=True,
        )
        assert "_s_a" in crn and "_s_diff" in crn, "return_vectors=True did not return _s_a/_s_diff"
        loss_if_lost = max(0.0, crn["delta_bo5_ev"])
        ev_vec = 100.0 * crn["_s_a"]
        dr_vec = (3.0 * p_lost * 100.0 * crn["_s_diff"]) if loss_if_lost > 0.0 else np.zeros_like(ev_vec)
        vecs[ch] = ev_vec + dr_vec
    return vecs


def test_close_call_presets(errors: list[str]) -> None:
    print("=== [1/3] Close-Call Equivalence Tiering on All 3 Presets ===")
    for preset in TIME_MACHINE_PRESETS:
        pid = preset["id"]
        eng = api_main.get_cutoff_engine(preset["date"])
        detail = api_main.load_preset(pid, n_rollouts=5000)
        analysis = detail["analysis"]
        recs = analysis["recommendations"]
        ccs = analysis.get("close_call_summary")

        if not isinstance(ccs, dict):
            errors.append(f"[{pid}] Missing close_call_summary")
            continue

        # Verify no internal vector keys leaked into recommendations or analysis
        for r in recs:
            if "_s_a" in r or "_s_diff" in r:
                errors.append(f"[{pid}] Internal vector key leaked into recommendation {r['champion']}")

        # Verify sorting & priority_score formula
        for idx, r in enumerate(recs):
            expected_ps = round(r["est_bo5_ev"] + 3.0 * r["delay_risk_ev"], 3)
            if r.get("priority_score") != expected_ps:
                errors.append(f"[{pid}] {r['champion']} priority_score={r.get('priority_score')} != {expected_ps}")
            if idx > 0 and recs[idx - 1]["priority_score"] < r["priority_score"]:
                errors.append(f"[{pid}] recommendations not sorted descending by priority_score at idx={idx}")

        # Independently recompute exact paired CRN margins and verify tier sweep
        score_vecs = _recompute_score_vectors(eng, detail, n_rollouts=5000)

        def _margin(ch_a: str, ch_b: str) -> float:
            d = score_vecs[ch_a] - score_vecs[ch_b]
            return 1.96 * float(np.std(d, ddof=1) / math.sqrt(len(d)))

        anchor_idx = 0
        expected_tiers: list[list[int]] = [[0]]
        for k in range(1, len(recs)):
            a = recs[anchor_idx]
            b = recs[k]
            gap = float(a["priority_score"] - b["priority_score"])
            m95 = _margin(a["champion"], b["champion"])
            if gap <= m95:
                expected_tiers[-1].append(k)
            else:
                anchor_idx = k
                expected_tiers.append([k])

        for tier in expected_tiers:
            a_idx = tier[0]
            exp_rg = a_idx + 1
            exp_size = len(tier)
            exp_tied = exp_size >= 2
            if exp_rg == 1 and not exp_tied:
                exp_label = "TOP PICK"
            elif exp_tied:
                exp_label = f"SIMILAR · TIED #{exp_rg}"
            else:
                exp_label = f"#{exp_rg}"

            for idx in tier:
                r = recs[idx]
                if r["rank_group"] != exp_rg:
                    errors.append(f"[{pid}] {r['champion']} rank_group={r['rank_group']} != {exp_rg}")
                if r["is_tied"] != exp_tied:
                    errors.append(f"[{pid}] {r['champion']} is_tied={r['is_tied']} != {exp_tied}")
                if r["tier_size"] != exp_size:
                    errors.append(f"[{pid}] {r['champion']} tier_size={r['tier_size']} != {exp_size}")
                if r["rank_label"] != exp_label:
                    errors.append(f"[{pid}] {r['champion']} rank_label={r['rank_label']!r} != {exp_label!r}")
                exp_gap = 0.0 if idx == a_idx else round(float(recs[a_idx]["priority_score"] - r["priority_score"]), 2)
                if r["gap_vs_tier_anchor_pp"] != exp_gap:
                    errors.append(f"[{pid}] {r['champion']} gap_vs_tier_anchor_pp={r['gap_vs_tier_anchor_pp']} != {exp_gap}")
                if idx == a_idx:
                    exp_m = round(_margin(r["champion"], recs[idx + 1]["champion"]), 2) if idx + 1 < len(recs) else 0.0
                else:
                    exp_m = round(_margin(recs[a_idx]["champion"], r["champion"]), 2)
                if r["sim_margin_95_pp"] != exp_m:
                    errors.append(f"[{pid}] {r['champion']} sim_margin_95_pp={r['sim_margin_95_pp']} != {exp_m}")

        # Verify exact gap <= margin_95 equivalence on top pair (#1 vs #2)
        top_gap_raw = float(recs[0]["priority_score"] - recs[1]["priority_score"])
        top_margin_raw = _margin(recs[0]["champion"], recs[1]["champion"])
        expected_top_close = top_gap_raw <= top_margin_raw
        if ccs["is_top_close_call"] != expected_top_close:
            errors.append(
                f"[{pid}] is_top_close_call={ccs['is_top_close_call']} != {expected_top_close} "
                f"(gap={top_gap_raw:.4f}, margin95={top_margin_raw:.4f})"
            )
        if ccs["top_gap_pp"] != round(top_gap_raw, 2):
            errors.append(f"[{pid}] top_gap_pp={ccs['top_gap_pp']} != {round(top_gap_raw, 2)}")
        if ccs["top_margin_95_pp"] != round(top_margin_raw, 2):
            errors.append(f"[{pid}] top_margin_95_pp={ccs['top_margin_95_pp']} != {round(top_margin_raw, 2)}")

        # Specific scenario checks:
        # FLY G5: Hwei vs Jhin is within 95% CRN error -> is_top_close_call=True, "SIMILAR · TIED #1"
        if pid == "c9_fly_playoffs_2796218_g5_s9":
            if ccs["is_top_close_call"] is not True:
                errors.append(f"[{pid}] Expected is_top_close_call=True on FLY G5, got {ccs}")
            if recs[0]["rank_label"] != "SIMILAR · TIED #1" or recs[1]["rank_label"] != "SIMILAR · TIED #1":
                errors.append(f"[{pid}] Expected top 2 rank_label='SIMILAR · TIED #1', got {recs[0]['rank_label']!r}, {recs[1]['rank_label']!r}")
            if len(ccs["tied_top_champions"]) < 2:
                errors.append(f"[{pid}] Expected >= 2 tied_top_champions on FLY G5, got {ccs['tied_top_champions']}")

        # FLY G4: Corki leads clearly outside 95% CRN error -> is_top_close_call=False, "TOP PICK"
        if pid == "c9_fly_finals_2796222_g4_s9":
            if ccs["is_top_close_call"] is not False:
                errors.append(f"[{pid}] Expected is_top_close_call=False on FLY G4, got {ccs}")
            if recs[0]["champion"] != "Corki" or recs[0]["rank_label"] != "TOP PICK":
                errors.append(f"[{pid}] Expected Corki TOP PICK on FLY G4, got {recs[0]['champion']} / {recs[0]['rank_label']!r}")

        print(
            f"  {pid}: close_call={ccs['is_top_close_call']} | top={ccs['tied_top_champions']} | "
            f"gap={ccs['top_gap_pp']} pp vs ±{ccs['top_margin_95_pp']} pp | tiers={len(ccs['tier_groups'])}"
        )


def test_custom_draft_endpoint(errors: list[str]) -> None:
    print("=== [2/3] POST /api/draft/custom Live Matchup & Validation ===")
    teams_resp = api_main.list_teams()
    teams = teams_resp["teams"]
    non_c9 = [t for t in teams if "cloud9" not in t["name"].lower() and len(t.get("roster", {})) == 5]

    # Prefer T1 vs Gen.G if present in local cache, else TL vs FLY, else first two non-C9 teams
    def _find_team(substr: str):
        return next((t for t in non_c9 if substr in t["name"].lower()), None)

    t_my = _find_team("t1") or _find_team("team liquid") or non_c9[0]
    t_opp = _find_team("gen.g") or _find_team("flyquest") or next(t for t in non_c9 if t["id"] != t_my["id"])

    # Fetch base scouting for opp_team so we can deliberately place opp's familiar picks into LOCKED, BANNED, PICKED, AVAILABLE
    base_sc = api_main.scouting(my_team_id=t_my["id"], opp_team_id=t_opp["id"])
    opp_familiar_all: list[tuple[str, str]] = []  # (role, champion)
    for row in base_sc["roster_matrix"]:
        for fp in row["familiar_picks"]:
            opp_familiar_all.append((row["role"], fp["champion"]))

    # Choose distinct champions from opp's familiar pool for each of the 4 states
    used: set[str] = set()

    def _take_champ(prefer_role: str | None = None) -> tuple[str, str]:
        for r, ch in opp_familiar_all:
            if ch not in used and (prefer_role is None or r == prefer_role):
                used.add(ch)
                return r, ch
        for r, ch in opp_familiar_all:
            if ch not in used:
                used.add(ch)
                return r, ch
        raise RuntimeError("Not enough familiar picks to construct 4-state scouting test")

    # 1. Picked by opp (1 role), 2. Banned, 3. Locked prior (Fearless), plus leave others AVAILABLE
    opp_pick_role, opp_pick_ch = _take_champ("MID")
    _, ban_my_ch = _take_champ("SUP")
    _, ban_opp_ch = _take_champ("BOT")
    _, locked_ch_1 = _take_champ("TOP")
    _, locked_ch_2 = _take_champ("JGL")

    # Pick one champion for my_team in a different slot/champ
    my_pick_role = "TOP"
    my_pick_ch = next(
        ch for ch in teams_resp["champions"]
        if ch not in used
    )
    used.add(my_pick_ch)

    # Extra prior-game Fearless locks (Game 3 => e.g. 20 prior champions realistic, use a clean subset)
    extra_locks = []
    for ch in teams_resp["champions"]:
        if ch not in used and ch not in {c for _, c in opp_familiar_all}:
            extra_locks.append(ch)
            used.add(ch)
        if len(extra_locks) >= 8:
            break
    locked_prior = [locked_ch_1, locked_ch_2, *extra_locks]

    # Flipped 2026 First Selection: Red side has First Pick (my_is_blue=False, blue_has_first_pick=False)!
    req = api_main.CustomDraftRequest(
        my_team_id=t_my["id"],
        opp_team_id=t_opp["id"],
        seq=9,
        game_number=3,
        my_wins=1,
        opp_wins=1,
        my_is_blue=False,
        blue_has_first_pick=False,
        locked_prior=locked_prior,
        bans_my=[ban_my_ch],
        bans_opp=[ban_opp_ch],
        my_picks_map={my_pick_role: my_pick_ch},
        opp_picks_map={opp_pick_role: opp_pick_ch},
        n_rollouts=2000,
    )
    res = api_main.custom_draft(req)

    if res.get("mode") != "custom_live":
        errors.append(f"[custom] Expected mode='custom_live', got {res.get('mode')!r}")
    if res["my_team"]["side"] != "red" or res["opp_team"]["side"] != "blue":
        errors.append(f"[custom] Side mismatch for my_is_blue=False: my={res['my_team']['side']}, opp={res['opp_team']['side']}")
    if res["blue_has_first_pick"] is not False:
        errors.append(f"[custom] Expected blue_has_first_pick=False, got {res['blue_has_first_pick']}")
    if res["game_number"] != 3 or res["my_wins"] != 1 or res["opp_wins"] != 1:
        errors.append("[custom] Game/score metadata mismatch")

    an = res["analysis"]
    if not an.get("recommendations"):
        errors.append("[custom] Empty recommendations")
    if not an.get("response_branches"):
        errors.append("[custom] Empty response_branches")
    ccs = an.get("close_call_summary")
    if not isinstance(ccs, dict) or "is_top_close_call" not in ccs or "tier_groups" not in ccs:
        errors.append(f"[custom] Invalid close_call_summary: {ccs}")
    if an.get("my_is_blue") is not False or an.get("blue_has_first_pick") is not False:
        errors.append("[custom] analysis did not preserve my_is_blue=False, blue_has_first_pick=False")

    unavail_all = set(locked_prior) | {ban_my_ch, ban_opp_ch, my_pick_ch, opp_pick_ch}
    for rec in an["recommendations"]:
        if rec["champion"] in unavail_all:
            errors.append(f"[custom] Recommended unavailable champion {rec['champion']}")
        for fld in ("priority_score", "rank_group", "is_tied", "tier_size", "rank_label", "gap_vs_tier_anchor_pp", "sim_margin_95_pp"):
            if fld not in rec:
                errors.append(f"[custom] Recommendation {rec['champion']} missing {fld}")

    # Verify 4-state scouting (PICKED, BANNED, LOCKED, AVAILABLE)
    sc = res["scouting"]
    seen_statuses: set[str] = set()
    for row in sc["roster_matrix"]:
        for fp in row["familiar_picks"]:
            seen_statuses.add(fp["status"])
        for lfp in row.get("locked_familiar_picks", []):
            seen_statuses.add(lfp["status"])
    for req_st in ("PICKED", "BANNED", "LOCKED", "AVAILABLE"):
        if req_st not in seen_statuses:
            errors.append(f"[custom] Scouting missing expected status '{req_st}' (saw {sorted(seen_statuses)})")

    print(
        f"  Custom matchup OK: {res['my_team']['name']} (Red, First Pick) vs {res['opp_team']['name']} (Blue) | "
        f"G3 1-1 | #1={an['recommendations'][0]['champion']} ({an['recommendations'][0]['rank_label']}) | "
        f"scouting_states={sorted(seen_statuses)}"
    )

    # Validation Error Tests (HTTP 422)
    # 1. Duplicate champion across locked_prior & my_picks_map -> HTTP 422
    dup_422 = False
    try:
        api_main.custom_draft(api_main.CustomDraftRequest(
            my_team_id=t_my["id"],
            opp_team_id=t_opp["id"],
            game_number=2,
            my_wins=1,
            opp_wins=0,
            locked_prior=["Orianna"],
            my_picks_map={"MID": "Orianna"},
        ))
    except HTTPException as exc:
        dup_422 = exc.status_code == 422 and "Duplicate" in str(exc.detail)
    if not dup_422:
        errors.append("[custom-422] Duplicate champion across locked_prior & my_picks_map did not raise HTTP 422")

    # 2. Same team vs same team -> HTTP 422
    same_422 = False
    try:
        api_main.custom_draft(api_main.CustomDraftRequest(
            my_team_id=t_my["id"],
            opp_team_id=t_my["id"],
        ))
    except HTTPException as exc:
        same_422 = exc.status_code == 422
    if not same_422:
        errors.append("[custom-422] Same team vs same team did not raise HTTP 422")

    # 3. Invalid Bo5 score for Game 1 (1-0 in Game 1) -> HTTP 422
    score_422 = False
    try:
        api_main.custom_draft(api_main.CustomDraftRequest(
            my_team_id=t_my["id"],
            opp_team_id=t_opp["id"],
            game_number=1,
            my_wins=1,
            opp_wins=0,
        ))
    except HTTPException as exc:
        score_422 = exc.status_code == 422
    if not score_422:
        errors.append("[custom-422] Invalid Game 1 score (1-0) did not raise HTTP 422")

    # 4. Invalid role key in my_picks_map -> HTTP 422
    role_422 = False
    try:
        api_main.custom_draft(api_main.CustomDraftRequest(
            my_team_id=t_my["id"],
            opp_team_id=t_opp["id"],
            my_picks_map={"FLEX": "Orianna"},
        ))
    except HTTPException as exc:
        role_422 = exc.status_code == 422
    if not role_422:
        errors.append("[custom-422] Invalid role key 'FLEX' did not raise HTTP 422")

    # 5. All 5 my_picks_map slots already filled (0 open slots) -> HTTP 422
    full_422 = False
    try:
        api_main.custom_draft(api_main.CustomDraftRequest(
            my_team_id=t_my["id"],
            opp_team_id=t_opp["id"],
            my_picks_map={"TOP": "Gnar", "JGL": "Vi", "MID": "Orianna", "BOT": "Jinx", "SUP": "Nautilus"},
        ))
    except HTTPException as exc:
        full_422 = exc.status_code == 422
    if not full_422:
        errors.append("[custom-422] 5 filled my_picks_map slots did not raise HTTP 422")

    print("  Validation 422 checks OK (duplicate champ, same team, invalid score, invalid role, 5 filled slots)")


def test_custom_draft_missing_cache_503(errors: list[str]) -> None:
    print("=== [3/3] POST /api/draft/custom Missing Cache (503 Fallback) ===")
    prev_env = os.environ.get("FC_LOCAL_CACHE")
    try:
        os.environ["FC_LOCAL_CACHE"] = str(REPO_ROOT / "backend" / "cache" / "__nonexistent_custom_cache__.json")
        got_503 = False
        detail_msg = ""
        try:
            api_main.custom_draft(api_main.CustomDraftRequest(my_team_id="t1", opp_team_id="geng"))
        except HTTPException as exc:
            detail_msg = str(exc.detail)
            got_503 = (
                exc.status_code == 503
                and "Custom live draft analysis requires local GRID cache" in detail_msg
                and "build_cache.py" in detail_msg
            )
        if not got_503:
            errors.append(f"[custom-503] Expected HTTP 503 with cache guidance, got detail={detail_msg!r}")
        else:
            print(f"  503 fallback OK: {detail_msg}")
    finally:
        if prev_env is None:
            os.environ.pop("FC_LOCAL_CACHE", None)
        else:
            os.environ["FC_LOCAL_CACHE"] = prev_env


def main() -> int:
    if api_main.resolve_local_cache_path() is None:
        print("FAIL: Local GRID cache required to run test_close_call_and_custom_draft.py")
        return 1

    errors: list[str] = []
    test_close_call_presets(errors)
    test_custom_draft_endpoint(errors)
    test_custom_draft_missing_cache_503(errors)

    if errors:
        print("\nERRORS FOUND:")
        for e in errors:
            print("  -", e)
        return 1

    print("\nPASS (0 errors): All Close-Call Paired-CRN & Custom Live Draft API tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
