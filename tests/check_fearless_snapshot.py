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

import copy
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
DIGITS_ONLY_RE = re.compile(r"^\d+$")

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
        for req_field in (
            "champion", "role", "model_rank", "p_survive", "p_lost", "urgency",
            "delay_risk_ev", "loss_if_lost_ev", "est_bo5_ev", "est_game_wr",
            "my_player", "opp_player", "opp_games",
        ):
            if req_field not in item:
                errors.append(f"[{pid}] what_was_at_risk.{key} missing explicit field '{req_field}'")
        if item["champion"] in rec_by_ch:
            tbl = rec_by_ch[item["champion"]]
            if item["p_survive"] != tbl["p_survive"] or item["p_lost"] != tbl["p_lost"]:
                errors.append(f"[{pid}] what_was_at_risk.{key} survival mismatch with recommendations table")

    # Dynamic post_review_summary check (contains model_top_pick["champion"], never "#1 Bo5 EV")
    for loc_lbl, summary_txt in (
        ("preset.post_review_summary", preset.get("post_review_summary", "")),
        ("review_sequence.post_review_summary", detail["review_sequence"].get("post_review_summary", "")),
    ):
        if mtp and mtp["champion"] not in summary_txt:
            errors.append(f"[{pid}] {loc_lbl} missing model_top_pick '{mtp['champion']}': {summary_txt!r}")
        if "#1 Bo5 EV" in summary_txt:
            errors.append(f"[{pid}] {loc_lbl} contains forbidden '#1 Bo5 EV': {summary_txt!r}")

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
        expected_ps = round(r["est_bo5_ev"] + 3.0 * r["delay_risk_ev"], 3)
        if r.get("priority_score") != expected_ps:
            errors.append(f"[{pid}] {r['champion']} priority_score={r.get('priority_score')} != {expected_ps}")
        if not isinstance(r.get("rank_group"), int) or r["rank_group"] < 1:
            errors.append(f"[{pid}] {r['champion']} invalid rank_group={r.get('rank_group')}")
        if not isinstance(r.get("is_tied"), bool) or not isinstance(r.get("tier_size"), int):
            errors.append(f"[{pid}] {r['champion']} invalid is_tied/tier_size")
        elif r["is_tied"] != (r["tier_size"] >= 2):
            errors.append(f"[{pid}] {r['champion']} is_tied={r['is_tied']} != (tier_size={r['tier_size']} >= 2)")
        else:
            if r["rank_group"] == 1 and not r["is_tied"]:
                exp_lbl = "TOP PICK"
            elif r["is_tied"]:
                exp_lbl = f"SIMILAR · TIED #{r['rank_group']}"
            else:
                exp_lbl = f"#{r['rank_group']}"
            if r.get("rank_label") != exp_lbl:
                errors.append(f"[{pid}] {r['champion']} rank_label={r.get('rank_label')!r} != {exp_lbl!r}")
        if not isinstance(r.get("gap_vs_tier_anchor_pp"), (int, float)):
            errors.append(f"[{pid}] {r['champion']} missing gap_vs_tier_anchor_pp")
        if not isinstance(r.get("sim_margin_95_pp"), (int, float)):
            errors.append(f"[{pid}] {r['champion']} missing sim_margin_95_pp")

    ccs = analysis.get("close_call_summary")
    if not isinstance(ccs, dict):
        errors.append(f"[{pid}] Missing close_call_summary")
    else:
        for req_k in ("is_top_close_call", "tied_top_champions", "top_gap_pp", "top_margin_95_pp", "tier_groups", "explanation"):
            if req_k not in ccs:
                errors.append(f"[{pid}] Missing close_call_summary.{req_k}")
        if "is_top_close_call" in ccs and "tied_top_champions" in ccs:
            if ccs["is_top_close_call"] != (len(ccs["tied_top_champions"]) >= 2):
                errors.append(f"[{pid}] close_call_summary.is_top_close_call inconsistent with tied_top_champions")
            if ccs["is_top_close_call"] != recs[0].get("is_tied"):
                errors.append(f"[{pid}] close_call_summary.is_top_close_call != recs[0].is_tied")
        if "tier_groups" in ccs:
            if sum(len(tg.get("champions", [])) for tg in ccs["tier_groups"]) != len(recs):
                errors.append(f"[{pid}] close_call_summary.tier_groups does not partition recommendations")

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

        bbt = br.get("branch_b_opp_take")
        if bbt is None:
            errors.append(f"[{pid}] {br['id']} missing branch_b_opp_take")
        else:
            if bbt.get("role") in detail["opp_picks_map"]:
                errors.append(
                    f"[{pid}] {br['id']} branch_b_opp_take role {bbt.get('role')} already in opp_picks_map"
                )
            if bbt.get("champion") in unavail:
                errors.append(
                    f"[{pid}] {br['id']} branch_b_opp_take champion {bbt.get('champion')} is unavailable"
                )
            if not isinstance(bbt.get("taken_branch_a"), bool):
                errors.append(f"[{pid}] {br['id']} branch_b_opp_take.taken_branch_a not bool")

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


def check_grid_hygiene(snap: dict[str, Any], raw_text: str, errors: list[str]) -> None:
    """Strict GRID Redistribution Hygiene Assertions on public demoSnapshot.json."""
    if len(snap.get("teams", [])) != 0:
        errors.append(f"[hygiene] Expected len(snapshot['teams']) == 0, got {len(snap.get('teams', []))}")
    if len(snap.get("champions", [])) != 0:
        errors.append(f"[hygiene] Expected len(snapshot['champions']) == 0, got {len(snap.get('champions', []))}")
    if '"champion_id"' in raw_text:
        errors.append("[hygiene] Key 'champion_id' found in demoSnapshot.json")
    if '"actual_draft_remaining"' in raw_text:
        errors.append("[hygiene] Key 'actual_draft_remaining' found in demoSnapshot.json")
    if "LECTest1" in raw_text:
        errors.append("[hygiene] Test roster string 'LECTest1' found in demoSnapshot.json")

    uuid_hits = UUID_RE.findall(raw_text)
    if uuid_hits:
        errors.append(f"[hygiene] Found {len(uuid_hits)} UUID(s) in demoSnapshot.json (e.g. {uuid_hits[0]})")

    def _walk(obj: Any, path: str = "root") -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                cur = f"{path}.{k}"
                if k == "champion_id":
                    errors.append(f"[hygiene] Forbidden key 'champion_id' at {cur}")
                if k in ("player_id", "team_id"):
                    if not isinstance(v, str) or DIGITS_ONLY_RE.match(v):
                        errors.append(f"[hygiene] Raw numeric GRID {k}={v!r} at {cur}")
                _walk(v, cur)
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                _walk(item, f"{path}[{idx}]")

    _walk(snap)

    for pid, detail in snap.get("preset_details", {}).items():
        if "actual_draft_remaining" in detail:
            errors.append(f"[hygiene:{pid}] actual_draft_remaining present in preset_details")
        my_id = str(detail["my_team"]["id"])
        opp_id = str(detail["opp_team"]["id"])
        if not my_id.startswith("demo_") or DIGITS_ONLY_RE.match(my_id):
            errors.append(f"[hygiene:{pid}] Raw/invalid my_team.id={my_id!r}")
        if not opp_id.startswith("demo_") or DIGITS_ONLY_RE.match(opp_id):
            errors.append(f"[hygiene:{pid}] Raw/invalid opp_team.id={opp_id!r}")
        if detail["scouting"]["my_team"]["id"] != my_id:
            errors.append(f"[hygiene:{pid}] scouting.my_team.id != my_team.id")
        if detail["scouting"]["opp_team"]["id"] != opp_id:
            errors.append(f"[hygiene:{pid}] scouting.opp_team.id != opp_team.id")
        for turn in detail.get("review_sequence", {}).get("turns", []):
            expected_tid = my_id if turn["is_my_team"] else opp_id
            if turn.get("team_id") != expected_tid:
                errors.append(f"[hygiene:{pid}] review turn team_id={turn.get('team_id')!r} != {expected_tid!r}")
        for row in detail.get("scouting", {}).get("roster_matrix", []):
            expected_pid = f"{opp_id}_{row['role']}"
            if row.get("player_id") != expected_pid:
                errors.append(f"[hygiene:{pid}] roster player_id={row.get('player_id')!r} != {expected_pid!r}")
        for entry in detail.get("locked_by_game", []):
            if set(entry.keys()) != {"game", "champions", "winner_abbr"}:
                errors.append(f"[hygiene:{pid}] locked_by_game has unexpected keys: {sorted(entry.keys())}")


def check_crn_ranking_stability(errors: list[str]) -> None:
    """Verify unified CRN seeding yields stable top-candidate ordering & consistent paired CRN CIs across N=5000 vs N=10000."""
    for p in api_main.TIME_MACHINE_PRESETS:
        pid = p["id"]
        d5k = api_main.load_preset(pid, n_rollouts=5000)
        d10k = api_main.load_preset(pid, n_rollouts=10000)
        recs5 = d5k["analysis"]["recommendations"]
        recs10 = d10k["analysis"]["recommendations"]

        # 1. Model #1 champion must be identical across 5k and 10k rollouts
        if recs5[0]["champion"] != recs10[0]["champion"]:
            errors.append(
                f"[crn-stability:{pid}] #1 flipped between 5k ({recs5[0]['champion']}) and 10k ({recs10[0]['champion']})"
            )

        # 2. Top-3 candidate set must be identical across 5k and 10k rollouts
        top3_5 = {r["champion"] for r in recs5[:3]}
        top3_10 = {r["champion"] for r in recs10[:3]}
        if top3_5 != top3_10:
            errors.append(f"[crn-stability:{pid}] Top-3 set shifted: 5k={sorted(top3_5)} vs 10k={sorted(top3_10)}")

        # 3. Paired CRN intervals for top-3 candidates must be well-formed, tight, and consistent between 5k and 10k
        rec10_by_ch = {r["champion"]: r for r in recs10}
        for r5 in recs5[:3]:
            ch = r5["champion"]
            r10 = rec10_by_ch.get(ch)
            if not r10:
                errors.append(f"[crn-stability:{pid}] Candidate {ch} missing at N=10000")
                continue
            lo5, hi5 = r5["crn_ci95"]
            lo10, hi10 = r10["crn_ci95"]
            if lo5 > hi5 or lo10 > hi10:
                errors.append(f"[crn-stability:{pid}:{ch}] Inverted crn_ci95: 5k={[lo5, hi5]} 10k={[lo10, hi10]}")
            if r5["crn_paired_se"] >= 0.50 or r10["crn_paired_se"] >= 0.50:
                errors.append(
                    f"[crn-stability:{pid}:{ch}] High paired SE: 5k={r5['crn_paired_se']} 10k={r10['crn_paired_se']}"
                )
            # 95% CRN intervals from N=5000 and N=10000 must overlap
            if hi5 < lo10 or hi10 < lo5:
                errors.append(
                    f"[crn-stability:{pid}:{ch}] Disjoint 5k vs 10k crn_ci95: {[lo5, hi5]} vs {[lo10, hi10]}"
                )

        # 4. Unified branch seed (seed=7777): all 3 response branches share the exact same branch_b_bo5_ev
        for tag, det in (("5k", d5k), ("10k", d10k)):
            brs = det["analysis"]["response_branches"]
            b_evs = {br["branch_b_bo5_ev"] for br in brs}
            if len(b_evs) != 1:
                errors.append(f"[crn-stability:{pid}:{tag}] Non-identical branch_b_bo5_ev across branches: {b_evs}")

        # 5. For branches sharing the same (branch_a_pick, branch_b_pick, opp_response), 5k & 10k CIs must overlap
        br10_by_key = {
            (br["branch_a_pick"], br["branch_b_pick"], tuple(br["opp_response"])): br
            for br in d10k["analysis"]["response_branches"]
        }
        for br5 in d5k["analysis"]["response_branches"]:
            key = (br5["branch_a_pick"], br5["branch_b_pick"], tuple(br5["opp_response"]))
            br10 = br10_by_key.get(key)
            if br10 is not None:
                lo5, hi5 = br5["ci95"]
                lo10, hi10 = br10["ci95"]
                if hi5 < lo10 or hi10 < lo5:
                    errors.append(
                        f"[crn-stability:{pid}:{br5['id']}] Disjoint branch 5k vs 10k ci95: {[lo5, hi5]} vs {[lo10, hi10]}"
                    )


def main() -> int:
    errors: list[str] = []
    skipped: list[str] = []

    # 0. Verify TIME_MACHINE_PRESETS defaults never hardcode '#1 Bo5 EV' or 'Hwei' in post_review_summary
    for p_def in api_main.TIME_MACHINE_PRESETS:
        prs_def = p_def.get("post_review_summary", "")
        if "#1 Bo5 EV" in prs_def or "Hwei" in prs_def:
            errors.append(f"[preset-def:{p_def['id']}] Forbidden hardcoded text in post_review_summary: {prs_def!r}")

    # 1. Verify demoSnapshot.json
    if not SNAPSHOT_PATH.exists():
        print(f"FAIL: Missing snapshot file at {SNAPSHOT_PATH}")
        return 1
    snap_raw = SNAPSHOT_PATH.read_text(encoding="utf-8")
    snap = json.loads(snap_raw)
    check_audit(snap["audit"], errors)
    check_grid_hygiene(snap, snap_raw, errors)
    for p in snap["presets"]:
        pid = p["id"]
        validate_preset_detail(pid, snap["preset_details"][pid], errors)
    print(f"[1/3] Snapshot JSON + GRID hygiene checks ({len(snap['presets'])} presets + audit): {len(errors)} error(s)")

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

        # (a) Branch B Opponent Pick Consistency Test on FLY G4 (series 2796222):
        # FLY already picked Taliyah (MID). Comparing Hwei or Aurora (MID) MUST NOT claim FLY takes MID!
        d_g4 = api_main.load_preset("c9_fly_finals_2796222_g4_s9", n_rollouts=1000)
        g4_unavail = (
            set(d_g4["locked_prior"])
            | set(d_g4["bans_my"])
            | set(d_g4["bans_opp"])
            | set(d_g4["my_picks_map"].values())
            | set(d_g4["opp_picks_map"].values())
        )
        if d_g4["opp_picks_map"].get("MID") != "Taliyah":
            errors.append(f"[live:FLY-G4-branchB] Expected opp MID=Taliyah, got {d_g4['opp_picks_map']}")
        for focus_ch in ("Hwei", "Aurora"):
            g4_req = api_main.DraftAnalyzeRequest(
                my_team_id=d_g4["my_team"]["id"],
                opp_team_id=d_g4["opp_team"]["id"],
                seq=9,
                game_number=4,
                my_wins=2,
                opp_wins=1,
                my_is_blue=(d_g4["my_team"]["side"] == "blue"),
                blue_has_first_pick=d_g4["blue_has_first_pick"],
                locked_prior=d_g4["locked_prior"],
                bans_now=d_g4["bans_my"] + d_g4["bans_opp"],
                my_picks_map=d_g4["my_picks_map"],
                opp_picks_map=d_g4["opp_picks_map"],
                focus_candidate=focus_ch,
                cutoff_date=d_g4["preset"]["date"],
                n_rollouts=1000,
            )
            g4_an = api_main.analyze_draft(g4_req)
            if not g4_an["response_branches"]:
                errors.append(f"[live:FLY-G4-branchB:{focus_ch}] Empty response_branches")
            for br in g4_an["response_branches"]:
                bbt = br.get("branch_b_opp_take")
                if not bbt:
                    errors.append(f"[live:FLY-G4-branchB:{focus_ch}] {br['id']} missing branch_b_opp_take")
                    continue
                if bbt.get("role") == "MID" or bbt.get("role") in d_g4["opp_picks_map"]:
                    errors.append(
                        f"[live:FLY-G4-branchB:{focus_ch}] {br['id']} invalid branch_b_opp_take role={bbt.get('role')} (MID already taken)"
                    )
                if bbt.get("taken_branch_a") is not False:
                    errors.append(
                        f"[live:FLY-G4-branchB:{focus_ch}] {br['id']} expected taken_branch_a=False, got {bbt}"
                    )
                if bbt.get("champion") in g4_unavail or bbt.get("champion") in (focus_ch, br.get("branch_b_pick")):
                    errors.append(
                        f"[live:FLY-G4-branchB:{focus_ch}] {br['id']} branch_b_opp_take champion={bbt.get('champion')} collides with board or branch_b_pick={br.get('branch_b_pick')}"
                    )

        # (b) Out-of-Top-12 _risk_snapshot Fallback Test:
        # Force an unranked champion ("Teemo") through build_preset_payload and assert explicit None keys.
        g4_preset_def = copy.deepcopy(next(p for p in api_main.TIME_MACHINE_PRESETS if p["id"] == "c9_fly_finals_2796222_g4_s9"))
        g4_preset_def["actual_c9_pick"] = "Teemo"
        g4_eng = api_main.get_cutoff_engine(g4_preset_def["date"])
        g4_series = api_main.get_full_engine().series_by_id[g4_preset_def["series_id"]]
        fb_payload = api_main.build_preset_payload(g4_eng, g4_series, g4_preset_def, n_rollouts=500)
        unranked_snap = fb_payload["review_sequence"]["what_was_at_risk"]["actual_c9_pick"]
        if not unranked_snap or unranked_snap.get("champion") != "Teemo":
            errors.append(f"[live:risk-fallback] Unexpected fallback snapshot: {unranked_snap}")
        else:
            for null_k in (
                "model_rank", "delay_risk_ev", "loss_if_lost_ev",
                "est_bo5_ev", "est_game_wr", "my_player", "opp_player", "opp_games",
            ):
                if null_k not in unranked_snap or unranked_snap[null_k] is not None:
                    errors.append(
                        f"[live:risk-fallback] Expected explicit {null_k}=None on unranked fallback, got {unranked_snap.get(null_k)!r}"
                    )

        # (c) Unified CRN Ranking Stability Test (N=5000 vs N=10000 across all 3 presets)
        check_crn_ranking_stability(errors)

        print(f"[2/3] Live GRID API + CRN stability checks: {len(errors)} cumulative error(s)")
    else:
        skipped.append("Live GRID API — no local cache")
        print("[2/3] SKIP: Live GRID API checks skipped (no local cache)")

    # 3. Verify Bug 09 clean-environment snapshot fallback mode
    prev_env = os.environ.get("FC_LOCAL_CACHE")
    try:
        os.environ["FC_LOCAL_CACHE"] = str(REPO_ROOT / "backend" / "cache" / "__nonexistent_test_cache__.json")
        fb_health = api_main.health()
        if fb_health.get("status") != "ok" or fb_health.get("mode") != "snapshot_fallback":
            errors.append(f"[fallback] Unexpected health response: {fb_health}")
        fb_teams = api_main.list_teams()
        if fb_teams.get("teams") != [] or fb_teams.get("champions") != []:
            errors.append(f"[fallback] /api/teams expected minimized empty lists, got {fb_teams}")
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
        # /api/draft/custom must return 503 with clear instructions
        got_custom_503 = False
        try:
            api_main.custom_draft(api_main.CustomDraftRequest(my_team_id="x", opp_team_id="y"))
        except HTTPException as exc:
            got_custom_503 = exc.status_code == 503 and "build_cache.py" in str(exc.detail)
        if not got_custom_503:
            errors.append("[fallback] /api/draft/custom did not raise 503 with build_cache.py guidance")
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

    if skipped:
        print(f"\nPASS (0 errors, {len(skipped)} skipped: {', '.join(skipped)})")
    else:
        print("\nPASS (0 errors, 0 skipped): All snapshot, live API, and clean-environment fallback invariants passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
