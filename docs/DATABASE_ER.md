# Database ER Diagram & Data Dictionary

```mermaid
erDiagram
    DATA_SOURCES ||--o{ MATCHES : provides
    COMPETITIONS ||--o{ MATCHES : categorizes
    VENUES ||--o{ MATCHES : hosts
    PLAYERS ||--o{ PLAYER_ALIASES : has
    PLAYERS ||--o{ PLAYER_COMPETITION_STATS : aggregates
    PLAYERS ||--o{ PLAYER_SEASON_STATS : tracks
    PLAYERS ||--o{ PLAYER_MATCHUPS : faces
    PLAYERS ||--o{ PLAYER_MATCH_PERFORMANCES : plays
    MATCHES ||--o{ PLAYER_MATCH_PERFORMANCES : contains
    AUCTION_SESSIONS ||--o{ TEAMS : owns
    TEAMS ||--o{ SQUAD_MEMBERS : drafts
    PLAYERS ||--o{ SQUAD_MEMBERS : assigned
    AUCTION_SESSIONS ||--o{ EVALUATION_SNAPSHOTS : produces
    EVALUATION_SNAPSHOTS ||--o{ TEAM_EVALUATIONS : scores
    AUCTION_SESSIONS ||--o{ EVALUATION_AUDIT_LOGS : logs
```

## Key Tables

| Table | Purpose | Notable Constraints / Integrity |
|---|---|---|
| `data_sources` | Registry of ingested sources with URL, license, cutoff date, SHA-256 checksum | Unique `code` |
| `players` | Canonical player identities, origin, roles, precomputed ratings, missing field flags | Unique `cricsheet_id` & `unique_name`; unavailable DOB/bowling style kept `NULL` |
| `player_aliases` | Normalized spelling variants & alternate names | Unique `(player_id, normalized_alias)` |
| `player_competition_stats` | Per-competition & window aggregates (`career_t20`, `ipl_last3`, `recent_12m`, `other_t20`, `international_t20`, `hundred`) | Unique `(player_id, competition_code, window_type)` |
| `player_season_stats` | Season-wise batting/bowling timeline | Unique `(player_id, competition_code, season)` |
| `player_matchups` | Batter-vs-bowler H2H (≥6 balls, 2020+ major T20 leagues) | Unique `(batter_id, bowler_id)` |
| `data_conflicts` | Open similar-name / source conflict audit log | Flagged automatically during ingest |
| `auction_sessions` | Mock auction configurations, rules, cutoff, status | Supports `draft` → `evaluated` freeze |
| `teams` | Franchises inside a session with colors, purse, submission order | Unique `(session_id, short_code)` |
| `squad_members` | Players assigned to a team with price, captain/WK overrides, availability | Unique `(team_id, player_id)` |
| `evaluation_snapshots` | Immutable snapshot of rules, squad hash, verification, simulation, pitch rankings | Reproducible version tags |
| `team_evaluations` | Per-team rank, full-precision 100-pt category scores, 7 tactical XIs, 10 pitch ratings | Frozen JSON of squad players |
| `evaluation_audit_logs` | Timestamped audit trail of evaluations and actions | Indexed by `session_id` |
