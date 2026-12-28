# Vercel Deployment & "Failed to fetch" Root-Cause Report

## 1. Confirmed Root Causes (Verified Against Codebase)

When deploying the frontend (`frontend/`) to Vercel, the browser displayed **`Failed to fetch`** due to **five verified issues**:

| # | Severity | Root Cause Found in Code | Fix Applied |
|---|---|---|---|
| 1 | **Critical** | `frontend/src/lib/api.ts:3` defaulted `NEXT_PUBLIC_API_URL` to **`http://localhost:8000`**. Because no public backend was deployed (and `NEXT_PUBLIC_API_URL` was unset on Vercel), every visitor's browser tried calling its own `localhost:8000` over insecure HTTP from an HTTPS Vercel origin (mixed-content + connection refused → `TypeError: Failed to fetch`). | Removed the production `localhost` fallback (`NODE_ENV === "development"` only), stripped trailing slashes, and added explicit diagnostic errors for missing, `localhost`, or mixed-content `http://` URLs. |
| 2 | **Critical** | `backend/app/config.py:33` only allowed `http://localhost:3000,http://127.0.0.1:3000` in CORS. Any `https://*.vercel.app` origin would be blocked by browser CORS preflight. | Added `CORS_ORIGIN_REGEX` (default `^https://[a-zA-Z0-9-]+\.vercel\.app$`) and automatic trailing-slash stripping on `CORS_ORIGINS`. |
| 3 | **High** | **No backend deployment configuration** existed for PaaS hosting, and `backend/Dockerfile` hardcoded `--port 8000` instead of `${PORT:-8000}`. `backend/app/database.py` did not normalize legacy `postgres://` URLs from Render/Railway/Heroku. | Added `render.yaml`, `backend/Procfile`, dynamic `${PORT:-8000}` + `HEALTHCHECK` in `backend/Dockerfile`, and automatic `postgres://` / `postgresql://` → `postgresql+psycopg://` normalization. |
| 4 | **Medium** | Four pages (`page.tsx`, `whatsapp-import/page.tsx`, `results/[id]/page.tsx`, `whatsapp-import/results/[id]/page.tsx`) used raw `fetch()` with **no timeout (`AbortController`)** and **no user-facing diagnostic error messages**. | Routed all API requests through centralized `apiFetch()` (timeouts + clear actionable errors), and added a silent live `/api/health` connection check banner in `AppShell.tsx`. |
| 5 | **Medium** | `.gitignore` rightly excludes `data/raw/` and `data/processed/*.db`, so a fresh cloud container starts with an **empty database** unless bootstrapped with real Cricsheet data. | Upgraded `/api/health` (plus `/health` alias) to verify `SELECT 1`, `players_count`, `matches_count`, and `data_ready`, and added idempotent `backend/scripts/ensure_data.py` to download & ingest verified Cricsheet ODC-By data on first boot (zero mock data). |

## 2. Why the Backend Cannot Run on Vercel Serverless Functions

The Python backend depends on `ortools`, `xgboost`, `lightgbm`, `scipy`, `scikit-learn`, `pandas`, and `reportlab`, and runs asynchronous `BackgroundTasks` (in-process player verification + OR-Tools CP-SAT optimization + 5,000-iteration Monte Carlo simulations). That exceeds Vercel Serverless Functions' bundle size and execution lifecycle limits (background tasks freeze after returning HTTP 200). **Host the FastAPI backend on a persistent container host** (Render, Railway, Fly.io, or Cloud Run) and host the Next.js frontend on Vercel.

## 3. Exact Production Deployment Steps

### Step A: Deploy the FastAPI Backend (Render Blueprint)
1. Push this repo to GitHub (already done).
2. In **Render → New → Blueprint**, select `bhargav2601-art/Mock-Auction-Evaluator`. It reads [`render.yaml`](../render.yaml) automatically, creating:
   - Docker Web Service `ipl-squad-intelligence-api` (root dir `backend`, health check `/api/health`)
   - Managed PostgreSQL database `ipl-intelligence-db`
3. Once the service boots, open the Render Shell (or run a one-off job) and bootstrap real verified Cricsheet data:
   ```bash
   python scripts/ensure_data.py
   ```
4. Verify your public backend URL directly in a browser:
   ```
   https://<your-render-service>.onrender.com/api/health
   ```
   Confirm `"status": "ok"`, `"db_ok": true`, `"data_ready": true`, `"players_count": 19066`, and `"matches_count": 5277`.

### Step B: Configure Vercel Frontend Environment Variable
1. In **Vercel → Project Settings → Environment Variables**, add:
   - `NEXT_PUBLIC_API_URL` = `https://<your-render-service>.onrender.com` *(no trailing slash!)*
   - Apply to **Production** (and **Preview** if desired).
2. **Trigger a fresh Redeploy** in Vercel (`NEXT_PUBLIC_*` variables are baked in at build time — saving the variable alone does not update an already-built deployment).
3. If you use a custom domain (e.g. `https://ipl.yourdomain.com`), also add it to `CORS_ORIGINS` on Render (comma-separated, no trailing slash).

### Step C: Verify Production End-to-End
1. Open `https://<your-app>.vercel.app`.
2. Confirm no amber **Backend connection issue** banner appears at the top.
3. Click **Load Example → Verify Players → confirm ambiguous pills → Analyse All Teams** and confirm redirect to `/results/<id>`.
