# FEARLESS COMMAND

> **Find the pick you can't afford to pass.**  
> Causal Hard Fearless Draft intelligence — **Pick Survival Probability**, **Delay Risk decomposition**, and **interactive CRN Bo5 opponent-response branching** — built for **Cloud9 Kia** coaching staff.

Built for the **Cloud9 × JetBrains: Sky's The Limit Hackathon 2026 — Category 2 (League of Legends)** and targeting the **Best AI-Powered Workflow Story** bonus prize ([`AI_SHOWCASE.md`](AI_SHOWCASE.md)).

### Live Public Demo & Submission Docs
- **Live Public Demo (GitHub Pages):** https://daegu-agent-crew.github.io/fearless-command/ *(runs purely on minimized, sanitized aggregated `demoSnapshot.json`, `~145 KB` — zero raw GRID data, zero raw `draftActions`, zero GRID internal UUIDs/`team_id`/`player_id`, zero unused bulk team rosters)*
- **Reproducible Evaluation Suite:** [`evaluation/README.md`](evaluation/README.md) *(reproduces every `README.md` & `Model checks` empirical number end-to-end from this repository)*
- **AI-Powered Workflow Story:** [`AI_SHOWCASE.md`](AI_SHOWCASE.md) *(how multi-agent AI + adversarial QA + JetBrains workflow caught 5 major methodological traps + 10 pre-submission QA defects)*
- **Devpost Submission & Video Script Packet:** [`docs/DEVPOST_SUBMISSION.md`](docs/DEVPOST_SUBMISSION.md)
- **English 3-Minute Demo Video (1080p):** [`docs/fearless_command_demo_en.mp4`](docs/fearless_command_demo_en.mp4)

---

## 7-Tab Coaching Workbench

FEARLESS COMMAND is organized around a 30-second live coaching workflow with strict separation between **Recorded Match History** and **Model-Estimated Counterfactuals**:

1. **Series desk (`SeriesDesk.tsx`)** — Select verified Cloud9 Kia Bo5 Time-Machine decision scenarios (`2796222` Finals G4 `seq 9`, `2796218` Playoffs G5 `seq 9` validation case, `2825047` Playoffs G5 `seq 9`) trained strictly on matches *before* each series date.
2. **Scouting (`ScoutingBoard.tsx`)** — 5-role opponent champion pool depletion under active Fearless locks, Patch 15.9-normalized `.zst` macro radar, and **Support/Bot Fearless Risk Signals** (scoped strictly to empirically verified correlational risk — never causal claims).
3. **Draft room (`CommandRoom.tsx`) + Compare Paths (`ComparePaths.tsx`)** — Real-time 20-step Fearless draft workspace with:
   - **Recorded first pick indicator (decoupled side & pick order in 2026 live mode)**.
   - **Pick Survival Probability & Urgency Badges** (`LOCK NOW` / `CONTESTED` / `DELAYABLE`) + **Delay Risk (`P(Lost) × Loss if Lost`)**.
   - **Zero-Spoiler Decision Drill** — coaches lock their pick before seeing historical outcomes.
   - **Interactive CRN Branching (`Compare Paths`)** — compare `ΔBo5 EV` across 3 concrete opponent response branches (`Comfort Core`, `Deny Target`, `Alt Fallback`) with explicit Monte Carlo precision 95% CIs (`< 5 ms` interactive snapshot / `< 280 ms` full 10,000-rollout audit). All ranked candidates share a **unified Common Random Numbers (CRN) seed** so candidate-to-candidate rankings eliminate independent Monte Carlo noise.
4. **Fearless pool (`FearlessPool.tsx`)** — Full `G1–G5` permanently locked champion ribbon, active game bans, and role-level availability tracking.
5. **Review (`ReviewScreen.tsx`)** — Post-lock reveal comparing your chosen pick against the recorded GRID turn sequence (`seq 9–12`) and single-source *"What Was at Risk"* metrics.
6. **Model checks (`BacktestLab.tsx`)** — Anti-black-box audit lab displaying full `1,741 → 1,602` data reconciliation, 2026 OOS win-probability ablation, `T0 → T1 → T2` series trajectory, Pick Survival calibration curve (`30,488` turns), and explicit scientific caveats.
7. **Your draft (`CustomDraft.tsx`)** — Enter your own teams, sides, score, locked champions and the 20 draft steps, then analyze any of your pick turns. Needs the local engine; the public demo accepts input but cannot analyze it.

---

## Verified Cloud9 Kia Bo5 Time-Machine Scenarios (Single-Source Engine Output)

All numbers below come directly from the production `FearlessCommandEngine` (strictly causal pre-series cutoff) and match the deployed `demoSnapshot.json`:

| Series (GRID ID) | Context | Key Decision (`seq 9` / `R2`) | Survival & Urgency (Single-Source) | Counterfactual / Validation Finding |
| :--- | :--- | :--- | :--- | :--- |
| **`2796222`** (2025-06-15) | LTA North Split 2 Finals vs FlyQuest (G4, C9 leads 2–1) | **Model #1 `Corki` (BOT)** vs Recorded **`Aurora` (MID)** | **`Corki`: `90.4%` survival (`9.6%` loss risk, `CONTESTED`)** vs **`Aurora`: `97.4%` survival (`2.6%` loss risk, `DELAYABLE`)** after FLY already locked `Taliyah (MID)` at `B1` | 10k CRN audit (`exp2_crn_branching.py`): **`Corki` `+2.31%` Bo5 EV** (`95% CRN CI [+2.02%, +2.60%]`, positive across all response branches). Recorded draft: C9 took `Aurora`, FLY immediately took `Corki` at `seq 10`. |
| **`2796218`** (2025-06-07) | LTA North Split 2 Playoffs vs FlyQuest (G5 decider, 40 locked) | **Model #1 `Hwei` (MID)** vs Recorded C9 **`Sejuani` (JGL)** (`Model Rank #6`) | **`Hwei`: `91.4%` survival (`8.6%` loss risk, `CONTESTED`)** vs **`Sejuani`: `71.5%` survival (`28.5%` steal risk — highest in pool, `LOCK NOW`)** | **Clean separation in `Review`:** Model #1 (`Hwei`) and Cloud9's actual pick (`Sejuani`, highest steal risk against Inspired; `+2.48%` Bo5 EV vs passing to `Aurora` in `exp2`) are displayed distinctly without conflating them. |
| **`2825047`** (2025-09-05) | LTA North Split 3 Playoffs vs 100 Thieves (G5 decider, 40 locked) | **Model #1 `Jayce` (TOP)** · **`Yone` (MID, `#3`, `LOCK NOW`)** vs Recorded **`Leona` (SUP)** | **Unified-CRN #1 `Jayce` (TOP, `70.8%` EV)**; **`Yone`: `74.1%` survival (`25.9%` loss risk, `LOCK NOW`)** vs **`Leona`: `85.4%` survival (`14.6%` loss risk, `CONTESTED`)** | 10k CRN counterfactual (`exp2_crn_branching.py`): **`Yone` `+2.00%` Bo5 EV** vs recorded `Leona` (100T took `Yone + Gwen` on the next turn). Unified CRN seeding keeps top-5 order 5/5 identical across `N=5,000` and `N=10,000`. |

---

## Verified Empirical Audit Tables (2025 Train → 2026 OOS)

### 1. Complete Data Reconciliation (`1,741 → 1,602` Games)

| Stage | Series | Games Total | 2025 Train | 2026 OOS | Reconciliation Note |
| :--- | :---: | :---: | :---: | :---: | :--- |
| Official README Raw LoL Dataset | 745 | 1,741 | — | — | LCK, LEC, LTA, LCS (2025–2026) |
| Excluded during `.zst` extraction | 0 | −2 | — | — | Unfinished / multi-session fragment (`2885343`) |
| Excluded GRID `valid: false` series | −17 | −42 | −32 | −10 | Invalidated GRID feed sessions |
| Excluded non-5v5 anomalies | 0 | −15 | −11 | −4 | `[5,6]` duplicate/sub player slot rows |
| Excluded 2025 early warm-up | 0 | −80 | −80 | 0 | Used strictly to warm causal priors |
| **Final Modeled Dataset (Zero Leakage)** | **728** | **1,602** | **1,162** | **440** | **G3–G5 Deep Fearless test = 104 games** |

- **Pre-Game Causal Role Inference:** Despite `93.8%` scrambled raw lobby slots, our causal pre-game Hungarian solver achieved **`4,400 / 4,400` (`100.00%`)** accuracy on 2026 games with zero post-game stat leakage.
- **2026 Riot First Selection Discovery:** Red Side First Pick rose from **`0.0%` (2025)** to **`53.4%` (2026)**, separating **Blue Side WR (`55.2%`)** from **First Pick WR (`50.9%`)**.
- **Patch 15.9 Void Grubs Normalization:** Caught the mid-2025 `6 → 3` max Void Grubs rule shift and normalized Void Grubs share onto a consistent 3-grub scale.

### 2. Win-Probability Ablation (2026 OOS · `n = 440` Games, `104` G3–G5 Games)

*Architectural inspiration for Dual Player-Aware comfort modeling: Drafting for the Players (Segan, Pysher & Lipson, Nov 2026) — cited strictly as modeling inspiration, without cross-game accuracy comparison. Hyperparameter tuning used strictly 2025-only 5-fold series-grouped CV (`AUC 0.7009`, `LogLoss 0.6279`); 2026 OOS reflects iterative feature pruning.*

| Model | All 2026 AUC | ΔAUC (95% CI) | Acc (Hits) | LogLoss | Brier | G3–G5 AUC | G3–G5 ΔAUC (95% CI) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Elo Only (Baseline)` | `0.6668` | `0.0000` | `63.64%` (`280/440`) | `0.6624` | `0.2312` | `0.6077` | `0.0000` |
| `Elo + Naive Draft (WR+Syn+Lane)` | `0.6618` | `-0.0051` `[-0.0093, -0.0014]` | `64.09%` (`282/440`) | `0.6674` | `0.2334` | `0.5959` | `-0.0119` `[-0.0261, 0.0000]` |
| `Elo + Player-Aware` | `0.6768` | **`+0.0100*`** `[+0.0021, +0.0182]` | `65.45%` (`288/440`) | `0.6541` | `0.2278` | `0.6115` | `+0.0038` `[-0.0133, +0.0209]` |
| `Elo + .zst Macro (Patch 15.9 Norm)` | `0.6735` | `+0.0067` `[-0.0055, +0.0197]` | `65.68%` (`289/440`) | `0.6560` | `0.2283` | `0.6523` | **`+0.0446*`** `[+0.0071, +0.0892]` |
| **`Pruned Combined (LR C=0.1)`** | **`0.6787`** | `+0.0119` `[-0.0046, +0.0293]` | **`66.14%`** (`291/440`) | `0.6495` | `0.2257` | **`0.6580`** | **`+0.0503*`** `[+0.0094, +0.0998]` |
| **`Pruned Combined (50/50 LR+LGBM Ens)`** | **`0.6782`** | `+0.0114` `[-0.0028, +0.0270]` | `65.91%` (`290/440`) | **`0.6431`** (`-0.0193*`) | **`0.2249`** | **`0.6519`** | **`+0.0442*`** `[+0.0101, +0.0832]` |
| `Full (Unpruned incl. Naive Draft & 8D)` | `0.6724` | `+0.0056` `[-0.0102, +0.0221]` | `65.23%` (`287/440`) | `0.6580` | `0.2291` | `0.6367` | `+0.0290` `[-0.0142, +0.0769]` |

*\* 2,000 series-clustered bootstrap 95% CI strictly excludes 0.*

### 3. Series-Level Prediction Trajectory (2026 OOS · `134` Bo3/Bo5 Series)

| Decision Timepoint | Accuracy (Hits) | ROC-AUC | LogLoss | Brier |
| :--- | :---: | :---: | :---: | :---: |
| `[T0a] Pre-Series (Elo Only)` | `72.39%` (`97/134`) | `0.7920` | `0.5716` | `0.1931` |
| `[T0b] Pre-Series (Elo + .zst Macro)` | `74.63%` (`100/134`) | `0.8093` | `0.5575` | `0.1853` |
| **`[T1] Post-G1 Draft (Pruned LR + T0b)`** | **`76.87%`** (`103/134`) | **`0.8134`** | **`0.5438`** | **`0.1794`** |
| `[T2] Live Post-G1 Result` | `80.60%` (`108/134`) | `0.8950` | `0.4340` | `0.1345` |

### 4. Pick Survival Performance & Calibration (`30,488` Uncensored 2026 OOS Turns · `202` Series)

| Evaluation Slice | Rows (`n`) | Meta Baseline AUC | Ensemble AUC | ΔAUC |
| :--- | :---: | :---: | :---: | :---: |
| **All 2026 OOS Turns (Research LR+LGBM Ens)** | `30,488` | `0.5771` | **`0.7661`** | **`+0.1892*`** (`CI [+0.1784, +0.2004]`) |
| **All 2026 OOS Turns (Deployed Service LR, 18-feat)** | `30,488` | `0.5771` | **`0.7163`** | **`+0.1392`** (`ECE 0.0113`, `Brier 0.0849`) |
| Round 1 (`seq 7, 9`) | `12,474` | `0.5983` | `0.7485` | `+0.1502` |
| Cross-Phase (`seq 11, 12`) | `11,687` | `0.5580` | `0.7410` | `+0.1830` |
| **Round 2 (`seq 17`)** | `6,327` | `0.5803` | **`0.8280`** | **`+0.2477`** |
| Deep Fearless (Games 3–5) | `7,235` | `0.5814` | `0.7661` | `+0.1847` |

- **Research Benchmark vs Deployed Service Engine:** `Model checks` explicitly reports BOTH the offline **Research LR+LGBM Ensemble** (`ROC-AUC 0.7661`, `Brier 0.0835`, 10-bin `ECE = 0.0179`) and the lightweight **Deployed 18-Feature Logistic Regression (`C=0.05`) Service Engine** (`ROC-AUC 0.7163`, `Brier 0.0849`, `ECE = 0.0113`) used for deterministic sub-millisecond live inference. All 8 non-empty calibration bins (including `[0.2–0.3]`, `n=3`) reconcile to exact **`30,488 / 30,488`** predictions, with explicit caution on the **`212`** sparse `< 50%` predictions across 3 bins (`20–30%`: pred `28.8%` vs emp `33.3%`, `n=3`; `30–40%`: pred `35.7%` vs emp `65.0%`, `n=20`; `40–50%`: pred `46.2%` vs emp `71.4%`, `n=189`).

---

## Scientific Caveats & Honesty Guarantees

- **CRN 95% Confidence Intervals:** Reflect **Monte Carlo simulation precision under model assumptions**, not total real-world strategic or model uncertainty.
- **No Overclaimed Macro Causality:** Single-champion macro disruption tests failed Benjamini-Hochberg FDR (`0 / 1,148` at `q < 0.10`, split-half `r ≈ 0`) and were intentionally cut. Support (`SUP`) within-team comfort-cliff findings (`-1,440G` overall `p = 0.0025`; `-1,848G` in Games 3–5 `p = 0.034`) are presented strictly as a **correlational risk signal**, not a causal claim.
- **Tuning vs Evaluation Discipline:** 2026 OOS metrics reflect iterative feature pruning; all hyperparameter tuning was governed strictly by 2025-only 5-fold series-grouped CV (`AUC 0.7009`, `LogLoss 0.6279`).

---

## Quick Start (Local Full GRID Mode vs Public Demo Mode)

### GRID Data License Compliance
This repository contains **zero** raw GRID `.zst` feeds, `.jsonl` extracts, or derived match databases. The Public Live Demo uses a strictly minimized & sanitized aggregated snapshot (`frontend/src/data/demoSnapshot.json`, `~145 KB` — zero raw `draftActions`, zero GRID internal UUIDs / `team_id` / `player_id`, and zero unused bulk team rosters). For local full-engine mode, clone the official hackathon starter data repo **as a sibling folder** (never inside this repo):

```bash
# 1. Clone official GRID starter data next to this repository & build local gitignored cache
git clone https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git ../stl-hackathon-2026-grid-starter
pip install fastapi uvicorn numpy scipy scikit-learn lightgbm zstandard
python backend/build_cache.py --data-dir ../stl-hackathon-2026-grid-starter

# 2. Build the React frontend bundle
cd frontend && npm ci && npm run build && cd ..

# 3. Start FastAPI backend + built frontend on http://127.0.0.1:8000
python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```

> **Zero-Setup Fallback:** If you start `uvicorn` *before* running `backend/build_cache.py`, the backend gracefully boots in `snapshot_fallback` mode (`200 OK` on `/api/health`, `/api/presets`, `/api/preset/{id}`, `/api/audit`) instead of crashing. You can also set `STL_DATA_DIR` or `FC_LOCAL_CACHE` to customize paths.

### Automated Regression & Causal Invariance Tests
```bash
# Verify 0 errors across Snapshot JSON, Live GRID API, and Clean-Environment Fallback
python tests/check_fearless_snapshot.py

# Prove strict pre-turn causality (100% bitwise invariance under post-seq 9 & post-game perturbations)
python tests/test_causal_invariance.py
```

```bash
# Close-call grouping and custom drafts, on synthetic matches (no GRID data needed)
python tests/test_close_calls.py
python tests/test_custom_draft.py
```

### Close Calls
Candidates that are not clearly more than 1.0 point behind the leader (series win + 3 x delay risk, allowing for paired simulation error) are shown as **SIMILAR** instead of naming one top pick. The 1.0-point margin is a product judgement, not a fitted value. Design notes: [`docs/DESIGN_CLOSE_CALLS_AND_CUSTOM_DRAFT.md`](docs/DESIGN_CLOSE_CALLS_AND_CUSTOM_DRAFT.md).

### Reproduce All README & Model Checks Metrics
Every headline empirical number in this README and in the in-app **Model checks** tab is 100% reproducible directly from this repository once `backend/build_cache.py` has been run (zero files written to the repo unless `--out-json` / `--out-dir` is explicitly passed; see [`evaluation/README.md`](evaluation/README.md) for the complete claim-to-script map):

```bash
# Run all 4 strictly causal evaluation audits end-to-end
python evaluation/run_all_audits.py

# Or run individual evaluation scripts directly
python evaluation/stage0_pruned_audit.py      # 1,741 -> 1,602 reconciliation, 2026 OOS Win-Prob ablation, T0a..T2 series, 2026 First Selection
python evaluation/exp1_pick_survival.py       # 2026 OOS Pick Survival (n=30,488): 58-feat Research Ensemble + 18-feat Deployed Service LR + 8-bin calibration
python evaluation/exp2_crn_branching.py       # 10,000-rollout CRN paired Bo5 counterfactuals (2796222 G4, 2796218 G5, 2825047 G5) & VRF/runtime
python evaluation/exp3_macro_breakpoint.py    # Patch 15.9 Void Grubs (6 -> 3), 0/1,148 BH-FDR null test & SUP comfort-cliff correlation
```

Open **http://127.0.0.1:8000** (or run `cd frontend && npm run dev` for standalone Public Demo Snapshot Mode).

---

## JetBrains Tooling & Compliance

- **Python / Backend:** Developed for **JetBrains PyCharm** (Python 3.13, FastAPI, NumPy, SciPy, scikit-learn, LightGBM, Zstandard).
- **Frontend / UI:** Developed for **JetBrains WebStorm** (React 18, TypeScript 5.7, Vite 6, Tailwind CSS v4, Lucide Icons).
- **AI Workflow Story:** See [`AI_SHOWCASE.md`](AI_SHOWCASE.md) for our multi-agent research + adversarial peer-audit + JetBrains workflow story and pre-submission `.idea/` checklist.
- **Data Attribution & Disclaimer:** Match data is provided by **GRID** for the **Cloud9 × JetBrains Sky's The Limit 2026 Hackathon**. Not endorsed by Riot Games.
