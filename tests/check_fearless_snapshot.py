"""
FEARLESS COMMAND — Snapshot & Live API Invariant Verification Suite

Validates:
  - Bug 01: Every ResponseBranch.next_my_option is non-null, not in opp_response, not branch_a_pick, not unavailable
  - Bug 02: Dynamic Model #1 top pick matches recommendations[0] and review_sequence.what_was_at_risk
  - Bug 04: Scouting marks PICKED champions, excludes them from available_comfort_count & sup_bot_pinch_signals
  - Bug 07: Zero pre-decision spoilers in turn_timeline & preset prompts
  - Bug 08: Audit calibration bins sum to 30,488 (incl. 0.2-0.3 bin) + deployed_service_model + eval_meta present
  - Bug 09: Clean-environment snapshot fallback mode serves 200 OK on /api/health, /api/teams, /api/presets, /api/preset/{id}, /api/audit
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
SNAPSHOT_PATH = REPO_ROOT / "frontend" / "src" / "data" / "demoSnapshot.json"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi import HTTPException
import main as api_main


def _extract_champ(label: str) -> str:
    return label.split(" (")[0].strip()


def validate_preset_detail(pid: str, detail: dict, errors: list[str]) -> None:
    preset = detail["preset"]
    analysis = detail["analysis"]
    recs = analysis["recommendations"]
    if not recs:
        errors.append(f"[{pid}] Empty recommendations")
        return

    rec_by_ch = {r["champion"]: r for r in recs}
    top_rec = recs[0]

    # Zero hardcoded 98.4% spoilers
    for fld in ("headline", "practice_prompt"):
        val = preset.get(fld, "") or ""
        if "98.4%" in val:
            errors.append(f"[{pid}] Hardcoded 98.4% found in preset.{fld}")

    # Bug 02: Dynamic Model #1 matches preset.recommended_pick and review_sequence.what_was_at_risk
    if preset.get("recommended_pick") != top_rec["champion"]:
        errors.append(
            f"[{pid}] preset.recommended_pick={preset.get('recommended_pick')} != Model #1 {top_rec['champion']}"
        )

    war = detail["review_sequence"]["what_was_at_risk"]
    mtp = war.get("model_top_pick")
    rp = war.get("recommended_pick")
    ap = war.get("actual_c9_pick")
    if not mtp or mtp["champion"] != top_rec["champion"]:
        errors.append(f"[{pid}] model_top_pick != recommendations[0]: {mtp} vs {top_rec['champion']}")
    if mtp and mtp.get("model_rank") != 1:
        errors.append(f"[{pid}] model_top_pick.model_rank={mtp.get('model_rank')} != 1")
    if not rp or rp["champion"] != top_rec["champion"]:
        errors.append(f"[{pid}] review recommended_pick != recommendations[0]")
    expected_match = top_rec["champion"] == preset["actual_c9_pick"]
    if war.get("model_matches_recorded") != expected_match:
        errors.append(f"[{pid}] model_matches_recorded={war.get('model_matches_recorded')} != {expected_match}")
    if war.get("is_validation_case") != expected_match:
        errors.append(f"[{pid}] is_validation_case={war.get('is_validation_case')} != {expected_match}")

    for key, item in (("recommended_pick", rp), ("model_top_pick", mtp), ("actual_c9_pick", ap)):
        if item is None:
            errors.append(f"[{pid}] Missing what_was_at_risk.{key}")
            continue
        if item["champion"] in rec_by_ch:
            tbl = rec_by_ch[item["champion"]]
            if item["p_survive"] != tbl["p_survive"] or item["p_lost"] != tbl["p_lost"]:
                errors.append(f"[{pid}] what_was_at_risk.{key} survival mismatch with recommendations table")

    # Single-source revisit_info + probability sum == 100.0
    rev = analysis.get("revisit_info")
    if not rev:
        errors.append(f"[{pid}] Missing revisit_info")
    else:
        if round(rev["p_survive"] + rev["p_lost"], 1) != 100.0:
            errors.append(f"[{pid}] revisit_info p_survive+p_lost != 100.0")
        if rev["champion"] in rec_by_ch:
            tbl = rec_by_ch[rev["champion"]]
            if rev["p_survive"] != tbl["p_survive"] or rev["p_lost"] != tbl["p_lost"]:
                errors.append(f"[{pid}] revisit_info mismatch with recommendations table")

    for r in recs:
        if round(r["p_survive"] + r["p_lost"], 1) != 100.0:
            errors.append(f"[{pid}] {r['champion']} p_survive + p_lost != 100.0")

    # Bug 01: next_my_option per ResponseBranch
    unavail = (
        set(detail["locked_prior"])
        | set(detail["bans_my"])
        | set(detail["bans_opp"])
        | set(detail["my_picks_map"].values())
        | set(detail["opp_picks_map"].values())
    )
    for br in analysis["response_branches"]:
        nmo = br.get("next_my_option")
        if nmo is None:
            errors.append(f"[{pid}] Missing next_my_option on {br['id']}")
            continue
        opp_champs = {_extract_champ(x) for x in br["opp_response"]}
        branch_a_champ = _extract_champ(br["branch_a_pick"])
        if nmo["champion"] in opp_champs:
            errors.append(
                f"[{pid}] {br['id']} next_my_option {nmo['champion']} collides with opp_response {opp_champs}"
            )
        if nmo["champion"] == branch_a_champ:
            errors.append(f"[{pid}] {br['id']} next_my_option == branch_a_pick ({branch_a_champ})")
        if nmo["champion"] in unavail:
            errors.append(f"[{pid}] {br['id']} next_my_option {nmo['champion']} is already unavailable")

    # 5-step zero-spoiler turn_timeline
    tl = detail.get("turn_timeline", [])
    if len(tl) != 5 or tl[2].get("detail") != "PREVIEW" or tl[2].get("champion") is not None:
        errors.append(f"[{pid}] Invalid or spoiler-containing turn_timeline")

    # Bug 04: Scouting PICKED status
    scouting = detail["scouting"]
    picked_now = set(detail["my_picks_map"].values()) | set(detail["opp_picks_map"].values())
    banned_now = set(detail["bans_my"]) | set(detail["bans_opp"])
    locked_prior = set(detail["locked_prior"])
    if set(scouting.get("picked_now", [])) != picked_now:
        errors.append(f"[{pid}] scouting.picked_now={scouting.get('picked_now')} != {sorted(picked_now)}")

    for rm in scouting["roster_matrix"]:
        if "picked_comfort_count" not in rm:
            errors.append(f"[{pid}] Missing picked_comfort_count on {rm['player_name']}")
        avail_cnt = 0
        banned_cnt = 0
        picked_cnt = 0
        for fp in rm.get("familiar_picks", []):
            st = fp.get("status")
            if st not in ("AVAILABLE", "BANNED", "PICKED"):
                errors.append(f"[{pid}] Bad status {st} on {fp['champion']}")
            if fp["champion"] in picked_now and st != "PICKED":
                errors.append(f"[{pid}] {fp['champion']} is picked_now but marked {st}")
            if st == "AVAILABLE":
                avail_cnt += 1
            elif st == "BANNED":
                banned_cnt += 1
            elif st == "PICKED":
                picked_cnt += 1
        if rm.get("available_comfort_count") != avail_cnt:
            errors.append(f"[{pid}] available_comfort_count mismatch on {rm['player_name']}")
        if rm.get("banned_comfort_count") != banned_cnt:
            errors.append(f"[{pid}] banned_comfort_count mismatch on {rm['player_name']}")
        if rm.get("picked_comfort_count") != picked_cnt:
            errors.append(f"[{pid}] picked_comfort_count mismatch on {rm['player_name']}")

    for sig in scouting.get("sup_bot_pinch_signals", []):
        ch = sig["champion"]
        if sig.get("status") != "AVAILABLE" or ch in picked_now or ch in banned_now or ch in locked_prior:
            errors.append(f"[{pid}] Pinch signal recommends unavailable champion {ch} (status={sig.get('status')})")


def check_audit(audit: dict, errors: list[str]) -> None:
    if "eval_meta" not in audit:
        errors.append("[audit] Missing top-level eval_meta")
    ps = audit.get("pick_survival", {})
    dsm = ps.get("deployed_service_model")
    if not dsm:
        errors.append("[audit] Missing pick_survival.deployed_service_model")
    else:
        for req_k in ("name", "oos_2026_auc", "delta_auc", "brier", "logloss", "train_split", "eval_split", "evaluated_at", "note"):
            if req_k not in dsm:
                errors.append(f"[audit] Missing deployed_service_model.{req_k}")
    bins = ps.get("calibration_bins", [])
    bin_names = [b["bin"] for b in bins]
    if "0.2-0.3" not in bin_names:
        errors.append("[audit] Missing 0.2-0.3 calibration bin")
    total_n = sum(b["n"] for b in bins)
    if total_n != 30488:
        errors.append(f"[audit] Calibration bin sum {total_n} != 30488")


def main() -> int:
    errors: list[str] = []

    # 1. Verify demoSnapshot.json
    if not SNAPSHOT_PATH.exists():
        print(f"FAIL: Missing snapshot file at {SNAPSHOT_PATH}")
        return 1
    snap = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    check_audit(snap["audit"], errors)
    for p in snap["presets"]:
        pid = p["id"]
        validate_preset_detail(pid, snap["preset_details"][pid], errors)
    print(f"[1/3] Snapshot JSON checks ({len(snap['presets'])} presets + audit): {len(errors)} error(s)")

    # 2. Verify live API endpoints (when local GRID cache is available)
    if api_main.resolve_local_cache_path() is not None:
        h = api_main.health()
        if h.get("mode") != "local_full_grid":
            errors.append(f"[live] Unexpected health mode: {h}")
        check_audit(api_main.audit(), errors)
        for p in api_main.list_presets()["presets"]:
            pid = p["id"]
            detail = api_main.load_preset(pid, n_rollouts=2000)
            validate_preset_detail(f"live:{pid}", detail, errors)

        # Explicitly verify Bug 04 on FLY G5 (Busio picked Leona at seq 7 -> PICKED, avail=0, not in pinch signals)
        d_g5 = api_main.load_preset("c9_fly_playoffs_2796218_g5_s9", n_rollouts=5000)
        busio_row = next(r for r in d_g5["scouting"]["roster_matrix"] if r["role"] == "SUP")
        busio_leona = next((x for x in busio_row["familiar_picks"] if x["champion"] == "Leona"), None)
        if not busio_leona or busio_leona["status"] != "PICKED":
            errors.append(f"[live:preset-g5] Expected Busio Leona status=PICKED, got {busio_leona}")
        if busio_row.get("picked_comfort_count", 0) < 1:
            errors.append(f"[live:preset-g5] Expected Busio picked_comfort_count >= 1, got {busio_row}")
        for sig in d_g5["scouting"]["sup_bot_pinch_signals"]:
            if sig["champion"] in ("Leona", "Gnar"):
                errors.append(f"[live:preset-g5] Pinch signal included PICKED champ {sig['champion']}")

        # Explicitly test /api/scouting query param `picked=...` flips an available SUP comfort pick -> PICKED
        sc_base = api_main.scouting(
            my_team_id=d_g5["my_team"]["id"],
            opp_team_id=d_g5["opp_team"]["id"],
        )
        sup_base = next(r for r in sc_base["roster_matrix"] if r["role"] == "SUP")
        sample_sup_ch = sup_base["familiar_picks"][0]["champion"]
        sc_picked = api_main.scouting(
            my_team_id=d_g5["my_team"]["id"],
            opp_team_id=d_g5["opp_team"]["id"],
            picked=sample_sup_ch,
        )
        if sc_picked.get("picked_now") != [sample_sup_ch]:
            errors.append(f"[live:/api/scouting] picked_now mismatch: {sc_picked.get('picked_now')}")
        sup_after = next(r for r in sc_picked["roster_matrix"] if r["role"] == "SUP")
        ch_after = next((x for x in sup_after["familiar_picks"] if x["champion"] == sample_sup_ch), None)
        if not ch_after or ch_after["status"] != "PICKED":
            errors.append(f"[live:/api/scouting] Expected {sample_sup_ch} status=PICKED, got {ch_after}")
        if sup_after["available_comfort_count"] != sup_base["available_comfort_count"] - 1:
            errors.append("[live:/api/scouting] available_comfort_count did not decrement when picked")
        if sup_after["picked_comfort_count"] != 1:
            errors.append(f"[live:/api/scouting] picked_comfort_count={sup_after['picked_comfort_count']} != 1")
        for sig in sc_picked["sup_bot_pinch_signals"]:
            if sig["champion"] == sample_sup_ch:
                errors.append(f"[live:/api/scouting] Pinch signal included PICKED champ {sample_sup_ch}")

        # Explicitly test /api/draft/analyze with revisit_champion="Leona" in 100T G5 (Bug 01 stress test!)
        d_100t = api_main.load_preset("c9_100t_playoffs_2825047_g5_s9", n_rollouts=1000)
        req = api_main.DraftAnalyzeRequest(
            my_team_id=d_100t["my_team"]["id"],
            opp_team_id=d_100t["opp_team"]["id"],
            seq=9,
            game_number=5,
            my_wins=2,
            opp_wins=2,
            my_is_blue=(d_100t["my_team"]["side"] == "blue"),
            blue_has_first_pick=d_100t["blue_has_first_pick"],
            locked_prior=d_100t["locked_prior"],
            bans_now=d_100t["bans_my"] + d_100t["bans_opp"],
            my_picks_map=d_100t["my_picks_map"],
            opp_picks_map=d_100t["opp_picks_map"],
            revisit_champion="Leona",
            cutoff_date=d_100t["preset"]["date"],
            n_rollouts=1000,
        )
        live_an = api_main.analyze_draft(req)
        for br in live_an["response_branches"]:
            opp_champs = {_extract_champ(x) for x in br["opp_response"]}
            nmo = br.get("next_my_option")
            if not nmo or nmo["champion"] in opp_champs:
                errors.append(f"[live:100T-Leona-stress] {br['id']} next_my_option={nmo} collides with {opp_champs}")
        print(f"[2/3] Live GRID API endpoint checks: {len(errors)} cumulative error(s)")
    else:
        print("[2/3] Live GRID cache absent; skipping live GRID API checks")

    # 3. Verify Bug 09 clean-environment snapshot fallback mode
    prev_env = os.environ.get("FC_LOCAL_CACHE")
    try:
        os.environ["FC_LOCAL_CACHE"] = str(REPO_ROOT / "backend" / "cache" / "__nonexistent_test_cache__.json")
        fb_health = api_main.health()
        if fb_health.get("status") != "ok" or fb_health.get("mode") != "snapshot_fallback":
            errors.append(f"[fallback] Unexpected health response: {fb_health}")
        fb_teams = api_main.list_teams()
        if not fb_teams.get("teams"):
            errors.append("[fallback] /api/teams returned empty teams")
        fb_presets = api_main.list_presets()
        if len(fb_presets.get("presets", [])) != 3:
            errors.append(f"[fallback] /api/presets returned {len(fb_presets.get('presets', []))} presets")
        fb_detail = api_main.load_preset(fb_presets["presets"][0]["id"])
        if "analysis" not in fb_detail:
            errors.append("[fallback] /api/preset/{id} missing analysis")
        fb_audit = api_main.audit()
        check_audit(fb_audit, errors)
        # /api/draft/analyze must return 503 with clear instructions
        got_503 = False
        try:
            api_main.analyze_draft(api_main.DraftAnalyzeRequest(my_team_id="x", opp_team_id="y"))
        except HTTPException as exc:
            got_503 = exc.status_code == 503 and "build_cache.py" in str(exc.detail)
        if not got_503:
            errors.append("[fallback] /api/draft/analyze did not raise 503 with build_cache.py guidance")
    finally:
        if prev_env is None:
            os.environ.pop("FC_LOCAL_CACHE", None)
        else:
            os.environ["FC_LOCAL_CACHE"] = prev_env
    print(f"[3/3] Snapshot fallback mode checks (Bug 09): {len(errors)} cumulative error(s)")

    if errors:
        print("\nERRORS FOUND:")
        for e in errors:
            print("  -", e)
        return 1

    print("\nPASS: All snapshot, live API, and clean-environment fallback invariants passed with 0 errors.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
