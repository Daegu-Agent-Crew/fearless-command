"""
Export a GRID-compliant, aggregated Public Demo Snapshot JSON for static/fallback frontend viewing.
Contains ONLY high-level aggregated statistics and 3 Time-Machine simulation snapshots
(ZERO raw GRID event feeds, ZERO reconstructable match telemetry).
"""

import json
from pathlib import Path
from main import AUDIT_SUMMARY, list_presets, list_teams, load_preset


def _extract_champ_from_resp_label(label: str) -> str:
    return label.split(" (")[0].strip()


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

        # 2. Every recommendation has p_survive + p_lost == 100.0
        for r in recs:
            assert round(r["p_survive"] + r["p_lost"], 1) == 100.0, f"Sum != 100 for {pid} {r['champion']}"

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


def main():
    out_path = Path(__file__).resolve().parents[1] / "frontend" / "src" / "data" / "demoSnapshot.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    teams_resp = list_teams()
    presets_resp = list_presets()
    preset_payloads = {}
    updated_presets = []
    for p in presets_resp["presets"]:
        detail = load_preset(p["id"], n_rollouts=5000)
        preset_payloads[p["id"]] = detail
        updated_presets.append(detail["preset"])

    snapshot = {
        "mode": "public_demo_snapshot",
        "license_notice": "Aggregated hackathon demo outputs derived from official GRID data for Cloud9 x JetBrains Hackathon 2026 judging only. Contains no raw GRID feeds.",
        "teams": teams_resp["teams"][:24],
        "champions": teams_resp["champions"][:120],
        "presets": updated_presets,
        "preset_details": preset_payloads,
        "audit": AUDIT_SUMMARY,
    }
    _verify_snapshot(snapshot)
    out_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote verified public demo snapshot: {out_path} ({out_path.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
