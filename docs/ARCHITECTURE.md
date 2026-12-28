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
