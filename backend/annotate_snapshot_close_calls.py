"""
Add close-call fields to the committed public snapshot without needing GRID data.

A normal `export_demo_snapshot.py` run already writes these fields with paired standard errors.
Use this only when the local GRID cache is unavailable: the saved snapshot has no per-rollout
draws, so the error of each gap is estimated from the stored `crn_paired_se` (`method: "estimated_se"`).

Usage: python backend/annotate_snapshot_close_calls.py
"""

import json

from engine import annotate_close_calls
from main import DEMO_SNAPSHOT_PATH, describe_model_lead


def main() -> None:
    snapshot = json.loads(DEMO_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    for pid, detail in snapshot["preset_details"].items():
        analysis = detail["analysis"]
        if analysis.get("close_call", {}).get("method") == "paired_crn":
            print(f"{pid}: already has paired close-call data, left unchanged")
            continue
        analysis["close_call"] = annotate_close_calls(analysis["recommendations"])
        single = f"the model's top priority pick was {analysis['recommendations'][0]['champion']}"
        lead = describe_model_lead(analysis)
        presets = [detail["preset"], detail["review_sequence"], *(p for p in snapshot["presets"] if p["id"] == pid)]
        for holder in presets:
            holder["post_review_summary"] = holder["post_review_summary"].replace(single, lead)
        print(f"{pid}: {analysis['close_call']['champions']}")
    DEMO_SNAPSHOT_PATH.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
