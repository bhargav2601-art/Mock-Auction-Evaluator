# System Architecture

```mermaid
flowchart LR
    A["Cricsheet ODC-By Archives (13 Leagues + people.csv)"] --> B["Ingestion & Identity Resolver"]
    B --> C["PostgreSQL / SQLite DB (SQLAlchemy + Alembic)"]
    C --> D["Analytics Engine (Empirical Bayes + Fixed 35/25/20/10/10)"]
    C --> E["OR-Tools CP-SAT XI Optimizer (7 Tactical Modes)"]
    D --> E
    E --> F["Fixed 100-pt Team Scorer + 10 Pitch Conditions"]
    F --> G["Monte Carlo Simulator + Chronological Backtest"]
    F --> H["Independent Verification Engine (<3pt Audit)"]
    G --> I["FastAPI REST API + OpenAPI + Redis/TTL Cache"]
    H --> I
    I --> J["Next.js 15 + React + TypeScript + Recharts UI"]
    I --> K["Evidence-Grounded RAG Explainer (Optional Gemini)"]
    I --> L["PDF (ReportLab) & CSV Report Exporter"]
```

## Architectural Decisions

1. **Deterministic Core, Optional LLM**: Every rating, Playing XI, team score, tie-breaker, and simulation probability is computed reproducibly in Python without depending on an LLM. AI (`ai_explainer.py`) is strictly retrieval-augmented and read-only over verified DB rows.
2. **PostgreSQL Primary + SQLite Zero-Config Dev**: SQLAlchemy 2.0 ORM and Alembic migrations target PostgreSQL in Docker/production and fall back cleanly to WAL-mode SQLite for frictionless local development and CI tests.
3. **Redis Optional Cache**: `cache.py` connects to Redis when available and automatically degrades to a thread-safe bounded in-memory TTL cache.
4. **Google OR-Tools CP-SAT (Single-Worker Deterministic)**: `num_search_workers = 1` guarantees bit-identical Playing XIs across repeated evaluations and permutation-invariance tests.
5. **Immutable Evaluation Snapshots**: Finalizing an auction freezes squad rosters, order-invariant SHA-256 squad hash, rules, methodology version, and statistical cutoff date so rankings cannot drift retroactively.
6. **Modular Data-Provider Layer (`data_providers.py`)**: Every external source implements `CricketDataProvider` with bounded TTL caching, graceful offline fallback, and explicit freshness states (`live`, `cached`, `static_snapshot`, `unavailable`). Never pretends cached/snapshot data is live and never fabricates unavailable stats.
7. **Supplementary Analytics Isolation (`supplementary_analytics.py`)**: `IPL-SI-v1.0` (exact 100-point rubric) remains strictly immutable and reproducible. New modules—Fielding (`player_fielding_stats`, extracted from 5,277 real Cricsheet ball-by-ball matches), Captaincy (`player_captaincy_records`, min sample 10 + confounding warning), LHB/RHB Batting Combination (alternation/streak balance, no naive LHB bonus), Batter Pace-vs-Spin (`player_matchups` + verified `bowling_family`, min 30 balls), and Non-T20 Supporting Evidence (`player_non_t20_records`, Ranji/VHT/U-19/India A)—are stored, verified (`verify_supplementary_bundle`), and surfaced separately at `/insights` and `/api/insights/*`.

## Extension Database Tables (`backend/app/models/analytics_ext.py`)

| Table | Purpose | Data Status |
|---|---|---|
| `player_fielding_stats` | Catches, C&B, direct/assisted run-outs, stumpings, matches fielded (per-comp + `ALL_T20`) | **11,139 verified rows** extracted from Cricsheet (`dropped_catches` / `catch_success_rate` = `NULL`) |
| `player_captaincy_records` | Verified captaincy matches, wins/losses, knockout/chase/defend splits, tactical notes | Schema + `/api/insights/captaincy/import` ready (Cricsheet omits captain fields) |
| `player_non_t20_records` | Ranji, Vijay Hazare, U-19, India A, Test, ODI supporting evidence | Schema + `/api/insights/non-t20/import` ready (strictly excluded from T20 scores) |
| `player_hand_style_cache` | Verified `batting_hand`, `bowling_style`, `bowling_family`, DOB with freshness tag | Schema + `/api/insights/player-metadata/import` ready |
| `provider_sync_logs` | Audit trail for manual/scheduled provider sync checks | Active |
