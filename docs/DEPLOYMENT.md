# Deployment, Environment & Known Limitations

## Environment Variables

Copy `env.example` to `.env` before production deployment:

- `DATABASE_URL` — PostgreSQL connection string (`postgresql+psycopg://...`). Defaults to local SQLite when unset.
- `REDIS_URL` — Optional Redis cache URL. Falls back automatically to thread-safe in-memory TTL cache.
- `CORS_ORIGINS` — Comma-separated allowed frontend origins.
- `GEMINI_API_KEY` — Optional key to enable Gemini synthesis in the RAG Analyst AI panel.
- `NEXT_PUBLIC_API_URL` — Public backend API URL used by the Next.js frontend.

## Known Limitations & Future Improvements

1. **Pace vs. Spin Bowler Splits & Handedness**: Open Cricsheet JSON does not include player DOB, batting hand, or bowling arm/type (pace vs. spin). Those fields remain strictly `NULL` until a licensed metadata provider is connected.
2. **Official Auction Prices & Injury News**: Not distributed in Cricsheet; users can enter or import custom auction prices and toggle injury availability directly inside the Auction Workspace.
3. **External Multi-Source Reconciliation**: Cross-source conflict reconciliation currently runs across Cricsheet's match registry and `people.csv` (26 similar-name clusters flagged). Connecting licensed ESPNcricinfo/Sportradar APIs would enable automated external scorecard reconciliation.
4. **Non-T20 Supporting Context**: Ranji Trophy / Vijay Hazare / Test records can be ingested from Cricsheet's `tests_male_json.zip` & `odis_male_json.zip` in a future iteration as separate supporting context tables.
