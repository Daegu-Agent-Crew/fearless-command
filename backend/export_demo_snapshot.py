"""
Export a GRID-compliant, minimized Public Demo Snapshot JSON for static/fallback frontend viewing.
Contains ONLY high-level aggregated statistics and 3 Time-Machine simulation snapshots
(ZERO raw GRID event feeds, ZERO raw draftAction logs, ZERO GRID internal IDs/UUIDs).
"""

import copy
import json
import re
from pathlib import Path
from typing import Any
from main import AUDIT_SUMMARY, list_presets, load_preset

UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
DIGITS_ONLY_RE = re.compile(r"^\d+$")
MINIMIZED_LICENSE_NOTICE = (
    "Minimized, aggregated hackathon demo outputs "
    "(3 scenarios, zero raw GRID feeds, zero raw draftAction logs, zero GRID internal IDs/UUIDs)."
)


def _extract_champ_from_resp_label(label: str) -> str:
    return label.split(" (")[0].strip()


def _team_demo_slug(team_obj: dict[str, Any]) -> str:
    raw = str(team_obj.get("abbr") or team_obj.get("name") or "team").lower()
    clean = re.sub(r"[^a-z0-9]+", "_", raw).strip("_")
    return f"demo_{clean}"


def _strip_key_recursive(obj: Any, key_to_remove: str) -> Any:
    if isinstance(obj, dict):
        return {
            k: _strip_key_recursive(v, key_to_remove)
            for k, v in obj.items()
            if k != key_to_remove
        }
    if isinstance(obj, list):
        return [_strip_key_recursive(item, key_to_remove) for item in obj]
    return obj


def _sanitize_public_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """
    Sanitize and minimize public demoSnapshot.json for strict GRID compliance:
      1. Drop unused bulk teams & champions lists.
      2. Remove actual_draft_remaining and any champion_id keys recursively.
      3. Consistently remap raw numeric GRID team_id and player_id to clean demo_* slugs.
      4. Trim locked_by_game entries to only UI-rendered fields (game, champions, winner_abbr).
      5. Set minimized license_notice.
    """
    sanitized = copy.deepcopy(snapshot)
    sanitized = _strip_key_recursive(sanitized, "champion_id")
    sanitized["license_notice"] = MINIMIZED_LICENSE_NOTICE
    sanitized["teams"] = []
    sanitized["champions"] = []

    for pid, detail in sanitized.get("preset_details", {}).items():
        detail.pop("actual_draft_remaining", None)

        my_team = detail["my_team"]
        opp_team = detail["opp_team"]
        raw_my_tid = str(my_team["id"])
        raw_opp_tid = str(opp_team["id"])
        my_slug = _team_demo_slug(my_team)
        opp_slug = _team_demo_slug(opp_team)
        tid_map = {raw_my_tid: my_slug, raw_opp_tid: opp_slug}

        my_team["id"] = my_slug
        opp_team["id"] = opp_slug

        scouting = detail.get("scouting")
        if isinstance(scouting, dict):
            if isinstance(scouting.get("my_team"), dict):
                scouting["my_team"]["id"] = tid_map.get(str(scouting["my_team"].get("id")), my_slug)
            if isinstance(scouting.get("opp_team"), dict):
                scouting["opp_team"]["id"] = tid_map.get(str(scouting["opp_team"].get("id")), opp_slug)
            for row in scouting.get("roster_matrix", []):
                role = str(row.get("role", "UNK")).upper()
                row["player_id"] = f"{opp_slug}_{role}"

        review_seq = detail.get("review_sequence")
        if isinstance(review_seq, dict):
            for turn in review_seq.get("turns", []):
                raw_tid = str(turn.get("team_id", ""))
                fallback_slug = my_slug if turn.get("is_my_team") else opp_slug
                turn["team_id"] = tid_map.get(raw_tid, fallback_slug)

        # Keep only the fields actually rendered by FearlessPool.tsx
        detail["locked_by_game"] = [
            {
                "game": entry["game"],
                "champions": list(entry["champions"]),
                "winner_abbr": entry.get("winner_abbr"),
            }
            for entry in detail.get("locked_by_game", [])
        ]

    return sanitized


def _assert_grid_hygiene(snapshot: dict[str, Any]) -> None:
    """Assert strict GRID redistribution hygiene on the sanitized public snapshot."""
    assert len(snapshot.get("teams", [])) == 0, f"Public snapshot must have empty teams list, got {len(snapshot.get('teams', []))}"
    assert len(snapshot.get("champions", [])) == 0, f"Public snapshot must have empty champions list, got {len(snapshot.get('champions', []))}"

    serialized = json.dumps(snapshot, ensure_ascii=False)
    assert '"champion_id"' not in serialized, "Raw GRID key 'champion_id' found in public snapshot"
    assert '"actual_draft_remaining"' not in serialized, "Raw 'actual_draft_remaining' found in public snapshot"
    assert not UUID_RE.search(serialized), f"UUID pattern leaked in public snapshot: {UUID_RE.findall(serialized)[:3]}"

    def _walk_ids(obj: Any, path: str = "root") -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                cur = f"{path}.{k}"
                assert k != "champion_id", f"Forbidden key champion_id at {cur}"
                if k in ("player_id", "team_id"):
                    assert isinstance(v, str) and not DIGITS_ONLY_RE.match(v), (
                        f"Raw numeric GRID {k}={v!r} leaked at {cur}"
                    )
                _walk_ids(v, cur)
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                _walk_ids(item, f"{path}[{idx}]")

    _walk_ids(snapshot)

    for pid, detail in snapshot.get("preset_details", {}).items():
        assert "actual_draft_remaining" not in detail, f"actual_draft_remaining present in {pid}"
        my_id = str(detail["my_team"]["id"])
        opp_id = str(detail["opp_team"]["id"])
        assert my_id.startswith("demo_") and not DIGITS_ONLY_RE.match(my_id), f"Invalid my_team.id={my_id!r} in {pid}"
        assert opp_id.startswith("demo_") and not DIGITS_ONLY_RE.match(opp_id), f"Invalid opp_team.id={opp_id!r} in {pid}"
        assert detail["scouting"]["my_team"]["id"] == my_id, f"scouting.my_team.id mismatch in {pid}"
        assert detail["scouting"]["opp_team"]["id"] == opp_id, f"scouting.opp_team.id mismatch in {pid}"
        for turn in detail["review_sequence"]["turns"]:
            expected_tid = my_id if turn["is_my_team"] else opp_id
            assert turn["team_id"] == expected_tid, f"review turn team_id={turn['team_id']!r} != {expected_tid!r} in {pid}"
        for row in detail["scouting"]["roster_matrix"]:
            expected_pid = f"{opp_id}_{row['role']}"
            assert row["player_id"] == expected_pid, f"roster player_id={row['player_id']!r} != {expected_pid!r} in {pid}"
        for entry in detail.get("locked_by_game", []):
            assert set(entry.keys()) == {"game", "champions", "winner_abbr"}, (
                f"Unexpected locked_by_game keys {set(entry.keys())} in {pid}"
            )


def _verify_snapshot(snapshot: dict) -> None:
    """Assert single-source survival consistency, Bug 01/02/04/07/08 invariants, and zero pre-decision spoilers."""
    # Audit calibration bin sum == 30,488 & deployed_service_model + eval_meta present
    audit = snapshot["audit"]
    assert "eval_meta" in audit, "Missing audit.eval_meta"
    ps = audit["pick_survival"]
    assert "deployed_service_model" in ps, "Missing audit.pick_survival.deployed_service_model"
    bin_sum = sum(b["n"] for b in ps["calibration_bins"])
    assert bin_sum == ps["n_test_rows"] == 30488, f"Calibration bin sum {bin_sum} != 30488"

    for preset in snapshot["presets"]:
        pid = preset["id"]
        assert "98.4%" not in preset["headline"], f"Hardcoded 98.4% still in headline for {pid}"
        assert "98.4%" not in preset["practice_prompt"], f"Hardcoded 98.4% in practice_prompt for {pid}"
        assert preset.get("post_review_summary"), f"Missing post_review_summary for {pid}"
        assert preset.get("featured_champ"), f"Missing featured_champ for {pid}"
        assert preset.get("revisit_champion"), f"Missing revisit_champion for {pid}"

        detail = snapshot["preset_details"][pid]
        analysis = detail["analysis"]
        recs = analysis["recommendations"]
        assert recs, f"Empty recommendations for {pid}"
        rec_by_ch = {r["champion"]: r for r in recs}
        top_rec = recs[0]

        # Preset metadata recommended_pick agrees with dynamic Model #1
        assert detail["preset"]["recommended_pick"] == top_rec["champion"], (
            f"preset.recommended_pick {detail['preset']['recommended_pick']} != Model #1 {top_rec['champion']} in {pid}"
        )

        # 1. Single-source revisit_info matches recommendations table to exact 0.1%
        rev = analysis.get("revisit_info")
        assert rev is not None, f"Missing revisit_info for {pid}"
        if rev["champion"] in rec_by_ch:
            tbl = rec_by_ch[rev["champion"]]
            assert rev["p_survive"] == tbl["p_survive"], f"revisit p_survive mismatch for {pid}: {rev} vs {tbl}"
            assert rev["p_lost"] == tbl["p_lost"], f"revisit p_lost mismatch for {pid}: {rev} vs {tbl}"
        assert round(rev["p_survive"] + rev["p_lost"], 1) == 100.0, f"revisit sum != 100 for {pid}"

        # 2. Every recommendation has p_survive + p_lost == 100.0 and valid Close-Call tier metadata
        for r in recs:
            assert round(r["p_survive"] + r["p_lost"], 1) == 100.0, f"Sum != 100 for {pid} {r['champion']}"
            expected_ps = round(r["est_bo5_ev"] + 3.0 * r["delay_risk_ev"], 3)
            assert r.get("priority_score") == expected_ps, (
                f"priority_score mismatch for {pid} {r['champion']}: {r.get('priority_score')} != {expected_ps}"
            )
            assert isinstance(r.get("rank_group"), int) and r["rank_group"] >= 1, f"Bad rank_group for {pid} {r['champion']}"
            assert isinstance(r.get("is_tied"), bool), f"Bad is_tied for {pid} {r['champion']}"
            assert isinstance(r.get("tier_size"), int) and r["tier_size"] >= 1, f"Bad tier_size for {pid} {r['champion']}"
            assert r["is_tied"] == (r["tier_size"] >= 2), f"is_tied/tier_size mismatch for {pid} {r['champion']}"
            if r["rank_group"] == 1 and not r["is_tied"]:
                exp_lbl = "TOP PICK"
            elif r["is_tied"]:
                exp_lbl = f"SIMILAR · TIED #{r['rank_group']}"
            else:
                exp_lbl = f"#{r['rank_group']}"
            assert r.get("rank_label") == exp_lbl, f"Bad rank_label for {pid} {r['champion']}: {r.get('rank_label')!r} != {exp_lbl!r}"
            assert isinstance(r.get("gap_vs_tier_anchor_pp"), (int, float)), f"Missing gap_vs_tier_anchor_pp for {pid} {r['champion']}"
            assert isinstance(r.get("sim_margin_95_pp"), (int, float)), f"Missing sim_margin_95_pp for {pid} {r['champion']}"

        ccs = analysis.get("close_call_summary")
        assert isinstance(ccs, dict), f"Missing close_call_summary for {pid}"
        for req_k in ("is_top_close_call", "tied_top_champions", "top_gap_pp", "top_margin_95_pp", "tier_groups", "explanation"):
            assert req_k in ccs, f"Missing close_call_summary.{req_k} for {pid}"
        assert ccs["is_top_close_call"] == (len(ccs["tied_top_champions"]) >= 2), f"is_top_close_call mismatch for {pid}"
        assert ccs["is_top_close_call"] == recs[0]["is_tied"], f"close_call_summary vs recs[0].is_tied mismatch for {pid}"
        assert sum(len(tg["champions"]) for tg in ccs["tier_groups"]) == len(recs), f"tier_groups coverage mismatch for {pid}"
        assert isinstance(ccs["explanation"], str) and len(ccs["explanation"]) > 10, f"Empty close_call_summary.explanation for {pid}"

        # 3. Bug 01: Every response branch next_my_option is NOT in opp_response, NOT branch_a_pick, NOT unavailable
        unavail = (
            set(detail["locked_prior"])
            | set(detail["bans_my"])
            | set(detail["bans_opp"])
            | set(detail["my_picks_map"].values())
            | set(detail["opp_picks_map"].values())
        )
        for br in analysis["response_branches"]:
            nmo = br.get("next_my_option")
            assert nmo is not None, f"Missing next_my_option on branch {br['id']} in {pid}"
            opp_resp_champs = {_extract_champ_from_resp_label(x) for x in br["opp_response"]}
            branch_a_champ = _extract_champ_from_resp_label(br["branch_a_pick"])
            assert nmo["champion"] not in opp_resp_champs, (
                f"Bug 01 violation in {pid} {br['id']}: next_my_option {nmo['champion']} in opp_response {opp_resp_champs}"
            )
            assert nmo["champion"] != branch_a_champ, (
                f"next_my_option {nmo['champion']} == branch_a_pick {branch_a_champ} in {pid} {br['id']}"
            )
            assert nmo["champion"] not in unavail, (
                f"next_my_option {nmo['champion']} already unavailable in {pid} {br['id']}"
            )
            bbt = br.get("branch_b_opp_take")
            assert bbt is not None, f"Missing branch_b_opp_take on branch {br['id']} in {pid}"
            assert bbt["role"] not in detail["opp_picks_map"], (
                f"branch_b_opp_take role {bbt['role']} already taken in opp_picks_map {detail['opp_picks_map']} ({pid} {br['id']})"
            )
            assert bbt["champion"] not in unavail, (
                f"branch_b_opp_take champion {bbt['champion']} is unavailable ({pid} {br['id']})"
            )
            assert isinstance(bbt.get("taken_branch_a"), bool), (
                f"branch_b_opp_take.taken_branch_a must be bool ({pid} {br['id']})"
            )

        # 4. Bug 02: review_sequence what_was_at_risk has model_top_pick == recommendations[0] and matches table identically
        prs = detail["review_sequence"]["post_review_summary"]
        assert top_rec["champion"] in prs, f"post_review_summary missing Model #1 {top_rec['champion']} in {pid}: {prs}"
        assert "#1 Bo5 EV" not in prs, f"Forbidden '#1 Bo5 EV' wording in post_review_summary for {pid}: {prs}"
        war = detail["review_sequence"]["what_was_at_risk"]
        assert war["model_top_pick"]["champion"] == top_rec["champion"], (
            f"Bug 02 violation in {pid}: model_top_pick {war['model_top_pick']['champion']} != Model #1 {top_rec['champion']}"
        )
        assert war["recommended_pick"]["champion"] == top_rec["champion"], (
            f"review recommended_pick != Model #1 in {pid}"
        )
        assert war["model_matches_recorded"] == (top_rec["champion"] == detail["preset"]["actual_c9_pick"]), (
            f"model_matches_recorded mismatch in {pid}"
        )
        for key in ("recommended_pick", "model_top_pick", "actual_c9_pick"):
            item = war[key]
            assert item is not None, f"Missing what_was_at_risk.{key} for {pid}"
            if item["champion"] in rec_by_ch:
                tbl = rec_by_ch[item["champion"]]
                assert item["p_survive"] == tbl["p_survive"], f"review {key} p_survive mismatch in {pid}"
                assert item["p_lost"] == tbl["p_lost"], f"review {key} p_lost mismatch in {pid}"

        # 5. turn_timeline has 5 zero-spoiler steps
        assert len(detail["turn_timeline"]) == 5, f"turn_timeline != 5 steps for {pid}"
        assert detail["turn_timeline"][2]["detail"] == "PREVIEW", f"Step 3 not PREVIEW for {pid}"
        assert detail["turn_timeline"][2]["champion"] is None, f"Spoiler in turn_timeline for {pid}"

        # 6. Bug 04: scouting familiar_picks annotated with AVAILABLE/BANNED/PICKED; picked_now present; no PICKED/BANNED in pinch signals
        scouting = detail["scouting"]
        picked_now = set(detail["my_picks_map"].values()) | set(detail["opp_picks_map"].values())
        assert set(scouting.get("picked_now", [])) == picked_now, f"scouting.picked_now mismatch in {pid}"
        for rm in scouting["roster_matrix"]:
            assert "familiar_picks" in rm, f"Missing familiar_picks for {pid} {rm['player_name']}"
            assert "picked_comfort_count" in rm, f"Missing picked_comfort_count for {pid} {rm['player_name']}"
            for fp in rm["familiar_picks"]:
                assert fp["status"] in ("AVAILABLE", "BANNED", "PICKED"), f"Bad status {fp['status']} in {pid}"
                if fp["champion"] in picked_now:
                    assert fp["status"] == "PICKED", (
                        f"Bug 04 violation in {pid}: {fp['champion']} is picked_now but status={fp['status']}"
                    )
        for sig in scouting["sup_bot_pinch_signals"]:
            assert sig["status"] == "AVAILABLE", f"Pinch signal {sig['champion']} not AVAILABLE in {pid}"
            assert sig["champion"] not in picked_now, f"Pinch signal {sig['champion']} already PICKED in {pid}"

    # 7. Strict GRID redistribution hygiene checks
    _assert_grid_hygiene(snapshot)


def main():
    out_path = Path(__file__).resolve().parents[1] / "frontend" / "src" / "data" / "demoSnapshot.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    presets_resp = list_presets()
    preset_payloads = {}
    updated_presets = []
    for p in presets_resp["presets"]:
        detail = load_preset(p["id"], n_rollouts=5000)
        preset_payloads[p["id"]] = detail
        updated_presets.append(detail["preset"])

    raw_snapshot = {
        "mode": "public_demo_snapshot",
        "license_notice": MINIMIZED_LICENSE_NOTICE,
        "teams": [],
        "champions": [],
        "presets": updated_presets,
        "preset_details": preset_payloads,
        "audit": AUDIT_SUMMARY,
    }
    snapshot = _sanitize_public_snapshot(raw_snapshot)
    _verify_snapshot(snapshot)
    out_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote verified public demo snapshot: {out_path} ({out_path.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
