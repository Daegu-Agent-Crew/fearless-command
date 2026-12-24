# FEARLESS COMMAND — Devpost Submission Packet

> Copy-paste-ready English Devpost write-up + YouTube demo upload metadata & chapter timestamps.  
> **Hackathon:** Cloud9 × JetBrains — *Sky's The Limit Hackathon 2026*  
> **Track:** Category 2 — League of Legends (Hard Fearless Draft Intelligence)  
> **Live Public Demo:** https://daegu-agent-crew.github.io/fearless-command/

---

## Devpost Metadata Fields

- **Project Name:** `FEARLESS COMMAND`
- **Tagline (≤ 120 chars):** `Find the pick you can't afford to pass — Pick Survival, Delay Risk & CRN Bo5 branching for Cloud9 Kia Fearless Draft.`
- **Built With:** `python`, `fastapi`, `numpy`, `scipy`, `scikit-learn`, `lightgbm`, `zstandard`, `react`, `typescript`, `vite`, `tailwindcss`, `jetbrains-pycharm`, `jetbrains-webstorm`, `grid-esports-data`
- **Live Demo URL:** `https://daegu-agent-crew.github.io/fearless-command/`
- **Bonus Prize Target:** `Best AI-Powered Workflow Story ($1,000)` — see `AI_SHOWCASE.md`

---

## Devpost Story (Copy-Paste Ready Markdown)

### Inspiration

In **Hard Fearless Draft** Bo5 series, up to **40 champions are permanently locked** by Game 5 — and in 2026, Riot's **First Selection** ruleset decoupled map side from pick order (**Red Side took First Pick in `53.4%` of 2026 pro games**, up from `0.0%` in 2025).

Existing draft tools answer the wrong question: *"Which champion has the highest win rate right now?"*  
In a 30-second coaching booth timer, Cloud9 Kia coaches face a much sharper tactical dilemma: ***"If we don't lock this champion right now, will it still be open on our next turn — and what does passing cost our Bo5 series odds?"***

Consider **Series `2796222` (2025 LTA North Split 2 Finals, Cloud9 Kia vs FlyQuest, Game 4, `seq 9` / `R2`)**:
- Cloud9 led 2–1. FlyQuest had already locked `Taliyah (MID)` at `B1` (`seq 7`), leaving `Aurora (MID)` at **`97.4%` survival (`2.6%` loss risk — `DELAYABLE`)** across FlyQuest's next two picks (`B2 + B3`).
- Meanwhile, `Corki (BOT)` — a comfort carry for both Zven and Massu (`5` prior games) — sat at **`90.4%` survival (`9.6%` loss risk — `CONTESTED`)** with **`1.60%` estimated Bo5 EV downside if lost** (`0.153%` Delay Risk).
- In the recorded match, Cloud9 locked `Aurora` at `seq 9`, and FlyQuest immediately took `Corki` on the very next turn (`seq 10`).

We built **FEARLESS COMMAND** so coaches can see **value × urgency × opponent response branches** in milliseconds — without spoilers, without black-box hype, and with full statistical transparency.

---

### What It Does

**FEARLESS COMMAND** is a 6-screen tactical Fearless Draft workbench built for **Cloud9 Kia** coaching staff, supporting both **Local Full GRID Mode** (live FastAPI + causal engine) and **Public Demo Snapshot Mode** (strictly minimized & sanitized `~145 KB` aggregated static snapshot — zero raw GRID files, zero raw `draftActions`, zero GRID internal UUIDs/`team_id`/`player_id`, zero unused bulk team rosters):

1. **Series desk** — Launch verified Cloud9 Kia Bo5 Time-Machine decision scenarios (Series `2796222` Finals G4, `2796218` Playoffs G5 validation case, `2825047` Playoffs G5 vs 100T) with strict pre-series temporal cutoffs so the model knows zero future data.
2. **Scouting** — Inspect 5-role opponent pools under current Fearless locks, Patch 15.9-normalized `.zst` macro profiles, and **Support/Bot Fearless Risk Signals** (explicitly scoped to the empirically verified Support comfort-cliff correlation: `-1,440G` overall `p = 0.0025`, `-1,848G` in Games 3–5 `p = 0.034`).
3. **Draft room** — Real-time 20-step Fearless draft workspace featuring:
   - **Recorded first pick indicator (decoupled side & pick order in 2026 live mode)**.
   - **Pick Survival Probability & Urgency Badges** (`LOCK NOW`, `CONTESTED`, `DELAYABLE`) alongside **Delay Risk Decomposition (`P(Lost) × Loss if Lost`)**.
   - **Zero-Spoiler Decision Drill** — coaches preview candidates and lock their own call before seeing what historically happened.
   - **Compare Paths (Interactive CRN Branching)** — inspect 3 concrete opponent response branches (`Comfort Core`, `Deny Target`, `Alt Fallback`) powered by **Common Random Numbers (CRN)** paired Bo5 simulation with a **unified CRN seed across ranked candidates** to eliminate independent Monte Carlo ranking noise (`55x–555x` variance reduction, `< 5 ms` interactive branch refresh; `< 280 ms` for full 10,000-rollout audits).
4. **Fearless pool** — Full cross-game lock ribbon (`G1–G5`) showing all permanently removed champions, active bans, and role-level pool depletion.
5. **Review** — Post-decision reveal comparing the coach's locked pick against the recorded GRID turn sequence (`seq 9–12`) and single-source *"What Was at Risk"* metrics, strictly separating **Recorded History** from **Model-Estimated Counterfactuals**.
6. **Model checks** — An anti-black-box scientific audit lab exposing our full `1,741 → 1,602` data reconciliation table, 2026 OOS win-probability ablation, `T0 → T1 → T2` series trajectory, Pick Survival calibration curve (`30,488` turns), and explicit scientific caveats.

---

### How We Built It

#### 1. Data Hygiene & Complete Reconciliation (`1,741 → 1,602` Games)
We audited every series in the official 2025–2026 GRID LoL dataset (`LCK`, `LEC`, `LTA`, `LCS`) with strict temporal causality:

| Reconciliation Stage | Series | Games | 2025 Train | 2026 OOS | Notes |
| :--- | :---: | :---: | :---: | :---: | :--- |
| Official README Raw LoL Dataset | 745 | 1,741 | — | — | LCK, LEC, LTA, LCS (2025–2026) |
| Excluded during `.zst` extraction | 0 | −2 | — | — | Unfinished / multi-session fragment (`2885343`) |
| Excluded GRID `valid: false` series | −17 | −42 | −32 | −10 | Invalidated GRID feed sessions |
| Excluded non-5v5 anomalies | 0 | −15 | −11 | −4 | `[5,6]` duplicate/sub player slot rows |
| Excluded 2025 early warm-up | 0 | −80 | −80 | 0 | Used strictly to warm causal priors |
| **Final Modeled Dataset (Zero Leakage)** | **728** | **1,602** | **1,162** | **440** | **Includes 104 Deep Fearless (G3–G5) test games** |

Because **93.8%** of raw GRID lobby player slots were scrambled, we built a strictly causal pre-game Hungarian (`scipy.optimize.linear_sum_assignment`) role inference solver using historical priors only — achieving **`4,400 / 4,400` (`100.00%`)** accuracy on 2026 games with zero post-game stat leakage.

#### 2. Four Empirically Audited Modeling Engines

- **Pick Survival Probability (Research Ensemble `ROC-AUC 0.7661`, `+0.1892*`; Deployed 18-Feature Service LR `ROC-AUC 0.7163`, `ECE 0.0113`)**  
  Evaluated across **30,488 uncensored 2026 OOS turns (202 series)** — with all 8 non-empty calibration bins (including `[0.2–0.3]`, `n=3`) summing to exact `30,488 / 30,488` inside `Model checks`: predicts `P(champion C survives until our next pick turn)` using exact Bayesian open-role posteriors, 40-game rolling player pools, 20-step `draftActions` turn geometry, and 2026 First Selection state.
  - Round 1 (`seq 7, 9`, `n=12,474`): AUC `0.7485` (`+0.1502`)
  - Cross-Phase (`seq 11, 12`, `n=11,687`): AUC `0.7410` (`+0.1830`)
  - Round 2 (`seq 17`, `n=6,327`): AUC `0.8280` (`+0.2477`)
  - Deep Fearless Games 3–5 (`n=7,235`): AUC `0.7661` (`+0.1847`)
  - Research Ensemble: Brier `0.0835`, 10-bin `ECE = 0.0179` | Deployed 18-Feature Service LR (`C=0.05`): Brier `0.0849`, 10-bin `ECE = 0.0113`.

- **Pruned Win-Probability & Series Engine (Architectural Inspiration: Dual Player-Aware Modeling)**  
  Drawing architectural inspiration from *Drafting for the Players* (Segan, Pysher & Lipson, Nov 2026) for player-champion comfort modeling (strictly as modeling inspiration, without cross-game metric comparison), we combined **Elo + Player-Aware Mastery/Comfort + Patch 15.9-Normalized `.zst` Macro** while pruning overfitting naive draft interaction terms (`-0.0051` OOS AUC). Hyperparameters were selected strictly on **2025-only 5-fold series-grouped CV (`AUC 0.7009`, `LogLoss 0.6279`)**:
  - **2026 OOS Game Win-Prob (`n = 440`, `104` G3–G5):**
    - `Elo Only`: All AUC `0.6668`, Acc `63.64%` (`280/440`), G3–G5 AUC `0.6077`
    - `Pruned Combined (LR C=0.1)`: All AUC **`0.6787`** (`+0.0119`), Acc **`66.14%`** (`291/440`), **G3–G5 AUC `0.6580` (`+0.0503*`, CI `[+0.0094, +0.0998]`)**
    - `Pruned Combined (50/50 LR+LGBM Ens)`: All AUC **`0.6782`**, Acc **`65.91%`** (`290/440`), LogLoss **`0.6431`** (`ΔLogLoss -0.0193*`), **G3–G5 AUC `0.6519` (`+0.0442*`, CI `[+0.0101, +0.0832]`)**
  - **2026 OOS Series Trajectory (`134` Bo3/Bo5 series):**
    - `[T0a]` Pre-Series Elo Only: `72.39%` (`97/134`, AUC `0.7920`)
    - `[T0b]` Pre-Series Elo + `.zst` Macro: `74.63%` (`100/134`, AUC `0.8093`)
    - `[T1]` Post-G1 Draft: **`76.87%`** (`103/134`, AUC **`0.8134`**)
    - `[T2]` Live Post-G1 Result: `80.60%` (`108/134`, AUC `0.8950`)

- **Interactive CRN Paired Bo5 Response Branching**  
  Using **Common Random Numbers (CRN)** inside vectorized NumPy rollouts — with a **unified CRN seed across ranked candidates** so candidate-to-candidate rankings eliminate independent Monte Carlo noise — reduces variance by **20x–550x+** compared to independent Monte Carlo sampling:
  - Series `2796222` (Finals G4 `seq 9`, vs FLY): `Corki` vs actual `Aurora` yields **`+2.31%` Bo5 EV (`95% CRN CI [+2.02%, +2.60%]`)** in the 10,000-rollout counterfactual audit (positive across all response branches); interactive `Compare Paths` (`Corki` vs `#2` `K'Sante`) runs all 3 branches in **`4.82 ms`** (`VRF 59.4x–79.8x`).
  - Series `2796218` (Playoffs G5 `seq 9`, vs FLY): cleanly separates **Model #1 (`Hwei` MID, `91.4%` survival)** from **Recorded C9 Pick (`Sejuani` JGL, Model Rank `#6`, `71.5%` survival — highest steal risk in pool, `+2.48%` Bo5 EV vs passing to `Aurora`)** without conflating them in `Review`.
  - Series `2825047` (Playoffs G5 `seq 9`, vs 100T): `Yone` (`74.1%` survival, `LOCK NOW`) vs actual `Leona` (`85.4%`, `CONTESTED`) yields **`+2.00%` Bo5 EV** in the 10,000-rollout audit.

- **Stack:** FastAPI + Python 3.13 (`numpy`, `scipy`, `scikit-learn`, `lightgbm`, `zstandard`) backend; React 18 + TypeScript + Vite + Tailwind CSS v4 frontend; JetBrains PyCharm & WebStorm workflow; automated GitHub Pages deployment.

---

### Challenges We Ran Into & Scientific Honesty

We deliberately exposed every limitation inside the app's **Model checks** tab rather than hiding edge cases:

1. **CRN 95% CIs Measure Simulation Precision, Not Total World Uncertainty** — Paired CRN confidence intervals quantify Monte Carlo noise *under model assumptions*, not structural or unmodeled stage-day uncertainty.
2. **Low-Tail Survival Calibration Caution (`< 50%`, `n = 212`)** — While overall 10-bin `ECE = 0.0179` across 30,488 predictions (`80–100%` bins align within `0.3%`), predictions below `50%` (`212` sparse cases across 3 bins: `20–30%` pred `28.8%` vs emp `33.3%`, `n=3`; `30–40%` pred `35.7%` vs emp `65.0%`, `n=20`; `40–50%` pred `46.2%` vs emp `71.4%`, `n=189`) require caution and are flagged explicitly in `Model checks`.
3. **Cutting Non-Replicable Single-Champion Macro Claims** — Single-champion macro disruption tests failed Benjamini-Hochberg FDR (`0 / 1,148` at `q < 0.10`, split-half `r ≈ 0`) and were removed entirely. Support (`SUP`) within-team comfort-cliff findings (`-1,440G` `p = 0.0025`, G3–5 `-1,848G` `p = 0.034`) are presented strictly as **correlational risk signals**, never causal claims.
4. **Iterative Pruning Transparency** — 2026 OOS metrics reflect iterative feature pruning (removing Naive Draft); all hyperparameter tuning remained locked strictly to 2025-only 5-fold series-grouped CV (`AUC 0.7009`, `LogLoss 0.6279`).
5. **Patch 15.9 Void Grubs Confounder & 2026 First Selection** — Discovering and correcting both mid-dataset rule changes prevented major silent regressions across 2025→2026 generalization.
6. **Strict GRID Data Governance, Reproducible Audits & Automated Causal Invariance Tests** — Zero raw GRID `.zst` feeds or derived match databases are redistributed (`demoSnapshot.json` is strictly minimized & sanitized at `~145 KB`: zero raw `draftActions`, zero GRID internal UUIDs/`team_id`/`player_id`, zero unused bulk team rosters). Every empirical metric is reproducible directly from the repo via `python evaluation/run_all_audits.py`, and automated tests (`tests/check_fearless_snapshot.py` & `tests/test_causal_invariance.py`) prove `0` UI/data contradictions and **100% bitwise turn-`seq` causal invariance** under post-decision draft/stat perturbations.

---

### Accomplishments That We're Proud Of

- Turning **Pick Survival Probability (Research Ensemble `AUC 0.7661`, `+0.1892*`; Deployed 18-Feature Service LR `AUC 0.7163`, `ECE 0.0113`)** and **Delay Risk (`P(Lost) × Loss if Lost`)** into an intuitive 30-second coaching workflow rather than another raw win-rate table.
- Validating Cloud9 Kia's real `2796218` G5 `Sejuani` lock (`+2.48%` Bo5 EV) while cleanly illustrating the counterfactual opportunity in the `2796222` Finals G4 (`Corki` `90.4%` vs `Aurora` `97.4%`).
- Building a **zero-spoiler** practice loop (`Draft room` → `Review`) alongside an interactive CRN branching tree (`Compare Paths`) that runs in milliseconds.
- Enforcing real statistical rigor — catching 5 major traps via our multi-agent AI audit workflow (documented in `AI_SHOWCASE.md`).

---

### What's Next for FEARLESS COMMAND

- Live scrim & stage LCU / GRID Live Series State ingestion for real-time booth synchronization during 2026 LCS / international Fearless Bo5s.
- Expanding Pick Survival calibration in the sparse `< 50%` high-urgency tail via hierarchical Bayesian shrinkage across regional metas (`LCK`, `LEC`, `LTA`).
- Coach-editable opponent draft priors (per-series scouting overrides for pocket picks and scrim-tested flexes).

---

## YouTube Demo Video Upload Metadata (3-Minute English Walkthrough)

### Recommended Title
`FEARLESS COMMAND — Pick Survival, Delay Risk & CRN Bo5 Branching for Cloud9 Kia (Sky's The Limit 2026)`

### Recommended Description
```text
FEARLESS COMMAND — Cloud9 × JetBrains: Sky's The Limit Hackathon 2026 (Category 2: League of Legends)

Try the Live Public Demo (Zero Raw GRID Data, Aggregated Snapshot Only):
https://daegu-agent-crew.github.io/fearless-command/

GitHub Repository & AI Workflow Story (AI_SHOWCASE.md):
https://github.com/daegu-agent-crew/fearless-command

In Hard Fearless Draft (up to 40 champions locked by Game 5) under Riot's 2026 First Selection rules (53.4% Red First Pick), coaches don't just ask "what is strong?" — they ask:
"Which champion can we NOT afford to pass before our next pick turn?"

FEARLESS COMMAND combines:
• Pick Survival Probability (30,488 2026 OOS turns, Research Ensemble ROC-AUC 0.7661, +0.1892 vs Meta, ECE = 0.0179; Deployed 18-feat Service LR ROC-AUC 0.7163, ECE = 0.0113)
• Delay Risk Decomposition (P(Lost) × Loss if Lost)
• Interactive CRN Paired Bo5 Opponent-Response Branching (55x–555x variance reduction)
• Strict Zero-Leakage Pruned Win-Prob Engine (Elo + Player-Aware + Patch 15.9 Normalized .zst Macro; G3–G5 AUC 0.6580, Post-G1 Draft Series Acc 76.87%)
• Honest Anti-Black-Box Audit Lab (1,741 → 1,602 reconciliation, low-tail calibration warning, non-causal SUP risk framing)

Chapters:
0:00 Hook — The 30-Second Fearless Dilemma (C9 vs FLY Finals G4, seq 9)
0:25 Series Desk & Pre-Match Scouting (SUP Comfort-Cliff Risk Signal & 2026 First Selection)
0:55 Draft Room — Pick Survival (Corki 90.4% vs Aurora 97.4%) & Delay Risk
1:30 Compare Paths — Interactive CRN Opponent-Response Branching
2:00 Zero-Spoiler Lock & Review Reveal (History vs Model Counterfactual + 2796218 Validation)
2:25 Model Checks — 1,741→1,602 Audit, Calibration Caveats & AI Workflow Story
2:50 Live Demo Link & Closing

Disclaimer: Match data provided by GRID for the Sky's The Limit 2026 Hackathon. Not endorsed by Riot Games.
```

### Suggested Tags
`Cloud9, JetBrains, GRID Esports, League of Legends, Fearless Draft, Esports Analytics, Machine Learning, FastAPI, React, TypeScript, Monte Carlo CRN, Sky's The Limit Hackathon 2026`
