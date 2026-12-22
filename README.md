# FEARLESS COMMAND

> **Find the pick you can't afford to pass.**  
> AI-powered Hard Fearless Draft intelligence, Pick Survival probability, Delay Risk analysis, and interactive CRN Bo5 Series EV branching for **Cloud9 Kia** coaching staff.

Built for the **Cloud9 × JetBrains: Sky's The Limit Hackathon 2026 — Category 2 (League of Legends)**.

---

## Live Usage Test Video (Korean Preview, 51s)

- [Watch / Download `docs/fearless_command_live_test_kr.mp4`](docs/fearless_command_live_test_kr.mp4)

---

## Core Innovations (Empirically Audited on 728 Valid GRID Series, 2025–2026)

1. **Pick Survival Probability (`ROC-AUC 0.7665`, `+0.1895` vs Meta Baseline, `ECE = 0.0165`)**
   - Predicts `P(champion C survives until our next pick turn)` across 30,488 uncensored 2026 out-of-sample decision turns using exact Bayesian open-role posteriors, 40-game stationary rolling player pools, and 2026 Riot **First Selection** (`Blue/Red Side` decoupled from `First Pick`, where 53.4% of 2026 pro games are Red First Pick).
2. **Delay Risk Decomposition (`P(Lost) × Loss if Lost`)**
   - Explains *why* a moderate steal-risk pick with high downside (e.g., `Corki` at `seq 9` in the 2025 Split 2 Finals vs FlyQuest) outranks a low-urgency alternative (`Aurora`, `98.4%` survival after FLY already locked `Taliyah` MID).
3. **Interactive Opponent-Response Branching with CRN Paired Bo5 Simulation (`< 10–280 ms`)**
   - Uses **Common Random Numbers (CRN)** to achieve **18x–77x+ variance reduction**, allowing coaches to force opponent response branches live and compare `ΔBo5 EV` with explicit Monte Carlo precision 95% CIs.
4. **Strict Zero-Leakage Pruned Win-Probability Engine**
   - Causal pre-game role inference (`4,400/4,400 = 100.00%` on 2026 OOS) + Patch 15.9 Void Grubs normalization (`6 -> 3` regime fix).
   - `Elo + Player-Aware + .zst Macro` achieves **All 2026 AUC `0.6787`**, **Deep Fearless G3–G5 AUC `0.6580 (+0.0503*)`**, and **Post-G1 Draft Series Accuracy `76.87%` (`AUC 0.8134*`)**.
5. **Honest Correlational SUP/BOT Risk Signals**
   - Single-champion macro claims failed Benjamini-Hochberg FDR (`0/1,148`) and are intentionally excluded; only empirically validated Support (`SUP`) within-team comfort-cliff risk signals (`-1,848G` in G3–G5, `p = 0.034`) are surfaced as non-causal risk indicators.

---

## Quick Start (Local Full GRID Mode)

> **GRID Data License Compliance:** This repository contains **zero** raw GRID `.zst` feeds, `.jsonl` extracts, or derived databases. Clone the official hackathon starter data repo **next to** this project (never inside it):

```bash
# 1. Clone official GRID starter data as a sibling folder
git clone https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git ../stl-hackathon-2026-grid-starter

# 2. Start the FastAPI backend + built React UI
cd backend
pip install fastapi uvicorn numpy scipy scikit-learn lightgbm zstandard
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** in your browser. Without local GRID data, the frontend automatically falls back to **Public Demo Snapshot Mode** (high-level aggregated demo outputs only).

---

## Tech Stack
- **Backend:** FastAPI, Python 3.13, NumPy, SciPy, scikit-learn, LightGBM, Zstandard
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS v4, Lucide Icons
- **Disclaimer:** Match data is provided by GRID for the Sky's The Limit 2026 Hackathon. Not endorsed by Riot Games.
