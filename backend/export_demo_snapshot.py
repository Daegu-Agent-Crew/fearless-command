"""
Export a GRID-compliant, aggregated Public Demo Snapshot JSON for static/fallback frontend viewing.
Contains ONLY high-level aggregated statistics and 3 Time-Machine simulation snapshots
(ZERO raw GRID event feeds, ZERO reconstructable match telemetry).
"""

import json
from pathlib import Path
from main import AUDIT_SUMMARY, list_presets, list_teams, load_preset


def _verify_snapshot(snapshot: dict) -> None:
    """Assert single-source survival consistency and zero pre-decision spoilers."""
    for preset in snapshot["presets"]:
        pid = preset["id"]
        assert "98.4%" not in preset["headline"], f"Hardcoded 98.4% still in headline for {pid}"
        assert "98.4%" not in preset["practice_prompt"], f"Hardcoded 98.4% in practice_prompt for {pid}"
        assert preset.get("post_review_summary"), f"Missing post_review_summary for {pid}"
        assert preset.get("featured_champ"), f"Missing featured_champ for {pid}"
        assert preset.get("revisit_champion"), f"Missing revisit_champion for {pid}"

        detail = snapshot["preset_details"][pid]
        analysis = detail["analysis"]
        rec_by_ch = {r["champion"]: r for r in analysis["recommendations"]}

        # 1. Single-source revisit_info matches recommendations table to exact 0.1%
        rev = analysis.get("revisit_info")
        assert rev is not None, f"Missing revisit_info for {pid}"
        if rev["champion"] in rec_by_ch:
            tbl = rec_by_ch[rev["champion"]]
            assert rev["p_survive"] == tbl["p_survive"], f"revisit p_survive mismatch for {pid}: {rev} vs {tbl}"
            assert rev["p_lost"] == tbl["p_lost"], f"revisit p_lost mismatch for {pid}: {rev} vs {tbl}"
        assert round(rev["p_survive"] + rev["p_lost"], 1) == 100.0, f"revisit sum != 100 for {pid}"

        # 2. Every recommendation has p_survive + p_lost == 100.0
        for r in analysis["recommendations"]:
            assert round(r["p_survive"] + r["p_lost"], 1) == 100.0, f"Sum != 100 for {pid} {r['champion']}"

        # 3. review_sequence what_was_at_risk matches recommendations table identically
        war = detail["review_sequence"]["what_was_at_risk"]
        for key in ("recommended_pick", "actual_c9_pick"):
            item = war[key]
            assert item is not None, f"Missing what_was_at_risk.{key} for {pid}"
            if item["champion"] in rec_by_ch:
                tbl = rec_by_ch[item["champion"]]
                assert item["p_survive"] == tbl["p_survive"], f"review {key} p_survive mismatch in {pid}"
                assert item["p_lost"] == tbl["p_lost"], f"review {key} p_lost mismatch in {pid}"

        # 4. turn_timeline has 5 zero-spoiler steps
        assert len(detail["turn_timeline"]) == 5, f"turn_timeline != 5 steps for {pid}"
        assert detail["turn_timeline"][2]["detail"] == "PREVIEW", f"Step 3 not PREVIEW for {pid}"
        assert detail["turn_timeline"][2]["champion"] is None, f"Spoiler in turn_timeline for {pid}"

        # 5. scouting familiar_picks annotated with AVAILABLE/BANNED
        for rm in detail["scouting"]["roster_matrix"]:
            assert "familiar_picks" in rm, f"Missing familiar_picks for {pid} {rm['player_name']}"
            for fp in rm["familiar_picks"]:
                assert fp["status"] in ("AVAILABLE", "BANNED"), f"Bad status {fp['status']} in {pid}"


def main():
    out_path = Path(__file__).resolve().parents[1] / "frontend" / "src" / "data" / "demoSnapshot.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    teams_resp = list_teams()
    presets_resp = list_presets()
    preset_payloads = {}
    for p in presets_resp["presets"]:
        preset_payloads[p["id"]] = load_preset(p["id"], n_rollouts=5000)

    snapshot = {
        "mode": "public_demo_snapshot",
        "license_notice": "Aggregated hackathon demo outputs derived from official GRID data for Cloud9 x JetBrains Hackathon 2026 judging only. Contains no raw GRID feeds.",
        "teams": teams_resp["teams"][:24],
        "champions": teams_resp["champions"][:120],
        "presets": presets_resp["presets"],
        "preset_details": preset_payloads,
        "audit": AUDIT_SUMMARY,
    }
    _verify_snapshot(snapshot)
    out_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote verified public demo snapshot: {out_path} ({out_path.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
