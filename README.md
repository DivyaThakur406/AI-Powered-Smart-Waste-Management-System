# ECO-SMART — AI-Powered Smart Waste Management Platform

ECO-SMART combines a **Next.js (App Router) 3-Role Web Application** (`ecosmart-next/`) with a **Python FastAPI Machine Learning & Municipal Dataset Microservice** (`ml-service/`).

## Quick Start (2 Terminals)

### Terminal 1 — Python FastAPI ML & Dataset Service (`http://localhost:8000`)
```bash
cd ml-service
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```
From the repository root, the equivalent command is:
```bash
python -m uvicorn main:app --app-dir ml-service --host 0.0.0.0 --port 8000 --reload
```

### Terminal 2 — Next.js 3-Role Web Application (`http://localhost:3000`)
```bash
cd ecosmart-next
cp .env.example .env
npm install
npm run dev
```

## Pre-Seeded Demo Accounts
- **Admin:** `admin@ecosmart.org` / `admin123`
- **Staff (North Zone):** `staff1@ecosmart.org` / `staff123`
- **Staff (South Zone):** `staff2@ecosmart.org` / `staff123`
- **Citizen (North Zone):** `citizen@ecosmart.org` / `citizen123`
- **Citizen (South Zone):** `citizen2@ecosmart.org` / `citizen123`

Administrator accounts can be registered only while signed in as an active administrator. Citizen and staff registration remain available without an existing account.

For production, set `SESSION_SECRET` to a unique random value in the application environment. It is intentionally left blank in the example file.

## Deployment Configuration

### Next.js application

Deploy `ecosmart-next/` as the Vercel project root and select Node.js 22 or newer (the app uses `node:sqlite`). Configure these server-side environment variables in Vercel:

- `SESSION_SECRET` — required; generate a strong random value and keep it identical across deployments/instances. A different value invalidates existing login cookies.
- `DATABASE_URL` — optional; defaults to `file:./dev.db`. SQLite writes need durable storage. Vercel's serverless filesystem is ephemeral and is not shared between instances, so this default is suitable for local development, not durable production persistence.
- `ML_SERVICE_URL` — optional locally; set this to the deployed FastAPI service URL for production ML classification and municipal dataset sync.
- `GEMINI_API_KEY` — optional; Gemini classification enrichment is skipped and local/ML fallback remains available when it is absent or invalid.

The browser uses same-origin `/api/...` routes; no `NEXT_PUBLIC_API_URL` or client-side auth token is required. Locally, copy `ecosmart-next/.env.example` to `ecosmart-next/.env.local`.

### Render services

The existing `ecosmart-waste-system` service remains the legacy Flask backend. The `ecosmart-ml-service` service in `render.yaml` runs the FastAPI app from `ml-service/`, installs `ml-service/requirements.txt`, serves Uvicorn on Render's `$PORT`, and uses `/health` for its health check. Set Vercel's `ML_SERVICE_URL` to the URL Render assigns to `ecosmart-ml-service`.
