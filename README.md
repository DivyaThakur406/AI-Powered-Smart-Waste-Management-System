# ECO-SMART — AI-Powered Smart Waste Management Platform

ECO-SMART combines a **Next.js (App Router) 3-Role Web Application** (`ecosmart-next/`) with a **Python FastAPI Machine Learning & Municipal Dataset Microservice** (`ml-service/`).

## Quick Start (2 Terminals)

### Terminal 1 — Python FastAPI ML & Dataset Service (`http://localhost:8000`)
```bash
cd ml-service
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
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
