"""
Export a GRID-compliant, aggregated Public Demo Snapshot JSON for static/fallback frontend viewing.
Contains ONLY high-level aggregated statistics and 3 Time-Machine simulation snapshots
(ZERO raw GRID event feeds, ZERO reconstructable match telemetry).
"""

import json
from pathlib import Path
from main import AUDIT_SUMMARY, list_presets, list_teams, load_preset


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
    out_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote safe public demo snapshot: {out_path} ({out_path.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
