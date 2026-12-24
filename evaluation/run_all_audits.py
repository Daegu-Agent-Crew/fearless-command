"""
Unified CLI runner for the FEARLESS COMMAND Reproducible Evaluation Suite.

Runs all 4 strictly causal audit scripts (stage0, exp1, exp2, exp3) by default,
or a comma-separated subset via `--only stage0,exp1,exp2,exp3`.
Writes zero files unless `--out-dir` is explicitly provided.
Exits non-zero if any selected audit fails.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent

AUDITS = [
    ("stage0", "stage0_pruned_audit.py", "Stage 0: 1,741->1,602 Reconciliation, 2026 OOS Win-Prob Ablation & Series T0..T2"),
    ("exp1", "exp1_pick_survival.py", "Exp 1: 2026 OOS Pick Survival (58-feat Research Ensemble + 18-feat Deployed Service LR)"),
    ("exp2", "exp2_crn_branching.py", "Exp 2: 10,000-Rollout CRN Paired Bo5 Counterfactuals & VRF Verification"),
    ("exp3", "exp3_macro_breakpoint.py", "Exp 3: Patch 15.9 Grubs, 0/1,148 BH-FDR Null Test & SUP Comfort-Cliff Audit"),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run all FEARLESS COMMAND reproducible empirical audits")
    parser.add_argument(
        "--only",
        type=str,
        default="stage0,exp1,exp2,exp3",
        help="Comma-separated subset of audits to run: stage0,exp1,exp2,exp3 (default: all)",
    )
    parser.add_argument("--cache", type=str, default=None, help="Optional path to local lol_745_extracted.json")
    parser.add_argument(
        "--out-dir",
        type=str,
        default=None,
        help="Optional directory to save per-script JSON summaries (writes nothing by default)",
    )
    args = parser.parse_args()

    requested = [s.strip().lower() for s in args.only.split(",") if s.strip()]
    valid_keys = {k for k, _, _ in AUDITS}
    unknown = [k for k in requested if k not in valid_keys]
    if unknown:
        print(f"ERROR: Unknown audit keys: {unknown}. Valid choices: {sorted(valid_keys)}", file=sys.stderr)
        return 2

    selected = [(k, fn, desc) for k, fn, desc in AUDITS if k in requested]
    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else None

    print("=" * 100, flush=True)
    print(f"FEARLESS COMMAND — REPRODUCIBLE EVALUATION SUITE ({len(selected)} audit(s): {', '.join(k for k, _, _ in selected)})", flush=True)
    print("=" * 100, flush=True)

    t_all = time.perf_counter()
    results = []
    any_failed = False

    for key, filename, desc in selected:
        script_path = EVAL_DIR / filename
        cmd = [sys.executable, str(script_path)]
        if args.cache:
            cmd.extend(["--cache", args.cache])
        if out_dir is not None:
            cmd.extend(["--out-json", str(out_dir / f"{key}.json")])

        print(f"\n>>> [{key.upper()}] {desc}", flush=True)
        print(f"    Command: {' '.join(cmd)}", flush=True)
        t0 = time.perf_counter()
        proc = subprocess.run(cmd)
        elapsed = time.perf_counter() - t0
        ok = proc.returncode == 0
        results.append((key, ok, elapsed, proc.returncode))
        if not ok:
            any_failed = True
            print(f"<<< [{key.upper()}] FAILED (exit code {proc.returncode}) in {elapsed:.1f}s", file=sys.stderr, flush=True)
        else:
            print(f"<<< [{key.upper()}] PASSED in {elapsed:.1f}s", flush=True)

    total_elapsed = time.perf_counter() - t_all
    print("\n" + "=" * 100)
    print("EVALUATION SUITE SUMMARY")
    print("=" * 100)
    for key, ok, elapsed, rc in results:
        status = "PASS" if ok else f"FAIL (rc={rc})"
        print(f"  {key:8s} | {status:12s} | {elapsed:6.1f}s")
    print(f"  TOTAL    | {'PASS' if not any_failed else 'FAIL':12s} | {total_elapsed:6.1f}s")
    return 1 if any_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
