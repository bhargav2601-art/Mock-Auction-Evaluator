# IPL Squad Intelligence

> Evidence-driven, reproducible cricket analytics & mock auction evaluation platform powered by verified **Cricsheet ODC-By 1.0** ball-by-ball datasets, **Google OR-Tools CP-SAT** Playing XI optimization, and calibrated **Monte Carlo** tournament simulations.

## Key Capabilities

- **Verified Global T20 Ingestion Engine**: Automatically parses 13 open-licensed Cricsheet ball-by-ball archives (5,277 real matches across IPL 2008–2026, T20Is, SMAT, SA20, BBL, ILT20, PSL, CPL, MLC, T20 Blast, BPL, LPL, and The Hundred — with The Hundred kept separate as a 100-ball non-standard format). Records SHA-256 checksums, retrieval timestamps, statistical cutoff dates, and preserves missing fields as `NULL` (never zero-filled).
- **Fixed Individual Player Rating (`IPL-SI-v1.0`)**: Exact default weights — **35%** Recent 12m Form, **25%** Last 3 Completed IPL Seasons, **20%** Other Domestic/Franchise T20, **10%** Career T20, **10%** T20I — with proportional weight redistribution for uncapped/domestic players, empirical Bayes shrinkage, competition-strength adjustments, overlap disclosure, ±95% confidence intervals, and proven-vs-potential separation.
- **Google OR-Tools Playing XI Optimizer**: Deterministically solves legal XIs enforcing overseas cap (max 4), keeper coverage, ≥5 genuine bowling options, availability, batting order 1–11, and BCCI Impact Player overseas restrictions across **7 tactical combinations** (Balanced, Batting-Heavy, Bowling-Heavy, Spin-Friendly, Pace-Friendly, Bat-First, Bowl-First).
- **Fixed 100-Point Team Rubric**: Top-order (10), Middle-order (10), Finishing (10), Powerplay Bowling (10), Middle-overs Bowling (10), **Death Bowling (15)**, All-rounders (10), Recent Form (10), Team Balance (10), Bench & Impact Player (5).
- **Pitch & Conditions Intelligence**: Rates every squad across 10 conditions (Flat, Spin-friendly, Pace-friendly, Slow & low, High-scoring, Low-scoring, Dew, Knockout, IPL Final, Neutral) paired with real Indian venue phase run-rate profiles.
- **Monte Carlo Tournament Simulator**: Vectorized league + IPL playoffs (Q1, Eliminator, Q2, Final) simulator guaranteeing winning probabilities sum to **exact 100.0%**, calibrated against a chronological Elo vs Bradley-Terry/Logistic vs XGBoost backtest.
- **Independent Verification Engine**: Recomputes every score independently, audits legality/duplicates/fairness, and automatically runs a 5-criterion tactical tie-breaker audit whenever the top two squads are separated by `< 3.0` points.
- **Evidence-Grounded Analyst AI**: Retrieval-augmented Q&A strictly citing database records (zero fabricated statistics). Optional Gemini API polishing via `GEMINI_API_KEY`.
- **10 Interactive Pages**: Home Dashboard, Auction Workspace, Player Intelligence (+ Profile), Playing XI Builder (interactive SVG cricket field), Squad Comparison (radar & bar charts), Squad Leaderboard, Pitch Intelligence, Tournament Simulator, Research & Transparency Center, and Final Report (PDF/CSV export + Print).

## Measured Validation Results (Real Ingested Corpus)

- **Matches Ingested**: 5,277 (IPL 2008–2026 + 12 global T20/100-ball leagues) · Cutoff: `2026-12-21`
- **Players Indexed / Rated**: 4,189 total / 3,729 rated
- **Exhaustive IPL Factual Audit** (`backend/scripts/validate_accuracy.py`): **100.00%** exact match against raw Cricsheet JSON (1,243/1,243 match totals, 3,236/3,236 player career aggregates, 3,729/3,729 normalized weights summing to 1.000, 0 fabricated DOBs).
- **Chronological IPL Backtest (Held-out 2023–2026, n=282)**: Regularized XGBoost selected (`Log Loss: 0.6910`, `Brier: 0.2489`, `Accuracy: 55.67%` vs `47.16%` naive baseline).

## Quick Start (Local Development)

### 1. Backend API (Port 8000)

```bash
cd backend
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
# (Optional) Re-run ingestion, validation, backtest & demo seed:
# .venv/bin/python scripts/ingest_data.py
# .venv/bin/python scripts/validate_accuracy.py
# .venv/bin/python scripts/seed_backtest.py
# .venv/bin/python scripts/seed_sample_auction.py
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs: `http://localhost:8000/api/docs`

### 2. Frontend App (Port 3000)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

### 3. Docker Compose (PostgreSQL 16 + Redis 7 + FastAPI + Next.js)

```bash
cp env.example .env
docker compose up --build
```

## Documentation

- [Architecture & System Diagram](docs/ARCHITECTURE.md)
- [Database ER Diagram & Data Dictionary](docs/DATABASE_ER.md)
- [Data Sources, Availability & Licensing](docs/DATA_SOURCES.md)
- [Scoring & Optimization Methodology](docs/METHODOLOGY.md)
- [Validation & Backtesting Report](docs/VALIDATION_REPORT.md)
- [Deployment, APIs & Limitations](docs/DEPLOYMENT.md)

## Attribution

Ball-by-ball match datasets are sourced from [Cricsheet](https://cricsheet.org/) under the **Open Data Commons Attribution License (ODC-By 1.0)**.
