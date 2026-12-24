# FEARLESS COMMAND — Reproducible Evaluation Suite

Every headline empirical metric reported in [`README.md`](../README.md), [`AI_SHOWCASE.md`](../AI_SHOWCASE.md), and the in-app **Model checks** tab is 100% reproducible directly from this repository once you build the local gitignored GRID cache:

```bash
# Step 1: Build local gitignored cache from the official hackathon starter data repo (sibling folder)
python backend/build_cache.py --data-dir ../stl-hackathon-2026-grid-starter

# Step 2: Run all 4 strictly causal evaluation audits end-to-end
python evaluation/run_all_audits.py

# Or run a specific subset (writes nothing to disk unless --out-dir / --out-json is explicitly passed)
python evaluation/run_all_audits.py --only stage0,exp1
```

### Cache Resolution Order (`evaluation/_common.py`)
1. Explicit `--cache /path/to/lol_745_extracted.json`
2. `FC_LOCAL_CACHE` environment variable
3. `<repo>/backend/cache/lol_745_extracted.json` (default output of `backend/build_cache.py`)
4. `<repo>/../data/lol_745_extracted.json`

---

## Claim-to-Script Verification Map

| `README.md` / `Model checks` Headline Claim | Reproducing Script | Key Verified Output | Typical Runtime |
| :--- | :--- | :--- | :---: |
| **`1,741 → 1,602` Data Reconciliation** (`745 → 728` series, `1,162` train / `440` OOS / `104` G3–G5) | `python evaluation/stage0_pruned_audit.py` | Exact step-by-step row accounting (`-2`, `-42`, `-15`, `-80`) | ~2.5 min |
| **Pre-Game Causal Role Accuracy (`4,400/4,400 = 100.00%`)** & **2026 First Selection (`0.0% → 53.4%`)** | `python evaluation/stage0_pruned_audit.py` | `4,400/4,400`, Blue Side WR `55.2%` vs First Pick WR `50.9%` | *(same run)* |
| **2026 OOS Win-Probability Ablation (`n=440`, `104` G3–G5)** | `python evaluation/stage0_pruned_audit.py` | `Elo Only 0.6668` → `Pruned LR C=0.1 All AUC 0.6787` / `G3-5 0.6580*`; `50/50 Ens LogLoss 0.6431` | *(same run)* |
| **2026 Multi-Game Series Trajectory (`T0a → T0b → T1 → T2`, `134` Bo3/Bo5)** | `python evaluation/stage0_pruned_audit.py` | `72.39%` → `74.63%` → `76.87%` (`AUC 0.8134`) → `80.60%` (`AUC 0.8950`) | *(same run)* |
| **Pick Survival Research Benchmark (`n=30,488`, `202` series)** | `python evaluation/exp1_pick_survival.py` | 58-feat LR+LGBM Ensemble: **`AUC ~0.766` (`+0.189*`)**, `Brier 0.083`, **`ECE ~0.018`**, 8 non-empty bins summing to **`30,488/30,488`** | ~3.5–4 min |
| **Pick Survival Deployed Live Service Model (`backend/engine.py`)** | `python evaluation/exp1_pick_survival.py` | 18-feat `LogisticRegression(C=0.05)`: **`AUC 0.7163` (`+0.1392`)**, `Brier 0.0849`, **`ECE 0.0113`** | *(same run)* |
| **CRN Paired 10,000-Rollout Bo5 Counterfactuals & VRF** (`2796222` G4, `2796218` G5, `2825047` G5) | `python evaluation/exp2_crn_branching.py` | `2796222`: `Corki +2.31%` (`[+2.02%, +2.60%]`); `2796218`: `Sejuani +2.48%`; `2825047`: `Yone +2.00%`; VRF & runtime (ms) | ~8–12s |
| **Patch 15.9 Void Grubs (`6 → 3`), `0/1,148` BH-FDR Null Test & `SUP` Comfort-Cliff Risk** | `python evaluation/exp3_macro_breakpoint.py` | `0/1,148` single-champion claims at `q<0.10` (`r ≈ 0`); `SUP` comfort-cliff **`-1,440G` (`p=0.0025`)**, G3–G5 **`-1,848G` (`p=0.034`)** | ~1.5 min |

---

## Hygiene Guarantee

- Every script is **strictly read-only** against `lol_745_extracted.json`.
- Zero raw GRID files, caches, or temporary outputs are written to the repository by default (structured JSON reports are written only when `--out-json` or `--out-dir` is explicitly passed).
- Zero external paths or parent-workspace dependencies: all evaluation code lives cleanly inside `fearless-command/evaluation/`.
