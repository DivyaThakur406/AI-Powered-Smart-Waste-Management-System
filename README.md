# 🌿 ECO-SMART: AI-Powered Smart Waste Segregation & Bin Monitoring System

> **A Next-Generation Municipal Solid Waste Management & IoT Monitoring Platform**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Flask 3.x](https://img.shields.io/badge/Flask-3.x-000000.svg?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.x-D71F00.svg?logo=sqlalchemy&logoColor=white)](https://www.sqlalchemy.org/)
[![SQLite](https://img.shields.io/badge/Database-SQLite-003B57.svg?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Bootstrap 5](https://img.shields.io/badge/Bootstrap-5.3-7952B3.svg?logo=bootstrap&logoColor=white)](https://getbootstrap.com/)
[![Leaflet.js](https://img.shields.io/badge/GIS_Map-Leaflet.js-199900.svg?logo=leaflet&logoColor=white)](https://leafletjs.com/)

---

## 📌 Project Overview

**ECO-SMART** is a full-stack smart city solid waste management platform engineered to tackle urban waste segregation inefficiencies and overflowing garbage bins. Combining **AI-driven transfer learning waste classification** with **real-time smart bin telemetry, automated overflow dispatches, and citizen engagement**, ECO-SMART bridges the operational gap between municipalities, sanitation crews, and local communities.

### Key Capabilities:
- 🗑️ **Smart Bin Telemetry**: Real-time bin fill-level monitoring with ultrasonic distance tracking, battery health, and operational statuses (`active`, `near_full`, `overflow`, `maintenance`, `offline`).
- 🚨 **Automated Alert Workflow**: High and critical priority event triggers when bins exceed threshold capacities (70% near-full, 85% overflow), auto-assigning tasks to sanitation staff.
- 🧠 **AI Waste Classification**: Computer vision pipeline classifying waste into four standard streams (**Organic**, **Recyclable**, **Hazardous/E-waste**, **General**) with disposal guidelines.
- 🚛 **Sanitation Logistics**: Dedicated dispatch management for collection drivers, complete with tare/gross weight verification and route optimization.
- 👥 **Multi-Role RBAC**: Tailored dashboards for **Admins**, **Sanitation Staff**, and **Citizens**.
- 📊 **Dynamic Analytics**: Live Chart.js visualizations tracking waste volume trends, zone fill averages, and collection turnaround times.

---

## 🏗️ Project Architecture & Directory Structure

```
AI-Powered Smart Waste Management System/
├── app/
│   ├── __init__.py               # Flask application factory (create_app)
│   ├── models/                   # SQLAlchemy ORM Data Models
│   │   ├── __init__.py           # Database instance & model exports
│   │   ├── user.py               # Multi-role authentication & users
│   │   ├── zone.py               # Municipal GIS zones & boundaries
│   │   ├── bin.py                # Smart waste receptacles & statuses
│   │   ├── fill_reading.py       # Time-series telemetry sensor logs
│   │   ├── alert.py              # Anomaly & overflow alerts workflow
│   │   ├── classification_log.py # AI vision inference audit records
│   │   ├── collection_record.py  # Sanitation crew pickup logistics
│   │   └── report.py             # Citizen & field incident reports
│   ├── routes/                   # HTTP & API Blueprints
│   │   ├── __init__.py           # Blueprints package initializer
│   │   └── api.py                # REST API (health-check, telemetry)
│   ├── services/                 # Business logic, AI engine, alerts
│   ├── ml/                       # ML model weights & training scripts
│   ├── static/                   # CSS, JS, vendor libraries, uploads
│   └── templates/                # Jinja2 HTML templates
├── config.py                     # Environment & runtime configurations
├── run.py                        # Application entry point
├── requirements.txt              # Production & development dependencies
├── .env.example                  # Environment variables template
├── .env                          # Local environment variables (git-ignored)
├── .gitignore                    # Git exclusions
├── data/                         # SQLite database storage (git-ignored)
│   └── ecosmart.db
└── scripts/
    ├── seed_data.py              # Database seeder with sample data
    └── test_api.py               # Automated verification test suite
```

---

## 🗄️ Database Schema Specification

The application leverages an ACID-compliant relational schema with foreign key cascades and indexes:

| Table | Purpose | Primary Relationships |
| :--- | :--- | :--- |
| **`users`** | Authentication & roles (`admin`, `staff`, `citizen`) | Belongs to `zones`, has many `alerts`, `collections`, `reports` |
| **`zones`** | Municipal sectors / campus zones | Contains many `bins`, `users`, `alerts`, `reports` |
| **`bins`** | Smart receptacles with telemetry | Belongs to `zones`, has many `fill_readings`, `alerts`, `collections` |
| **`fill_readings`** | Time-series sensor log (fill %, distance cm) | Belongs to `bins` |
| **`alerts`** | Overflow & critical event dispatches | Belongs to `bins`, `zones`, resolved by `users` |
| **`classification_logs`** | AI vision predictions & feedback | Logged by `users` (or anonymous guests) |
| **`collection_records`** | Sanitation pickup verification | Belongs to `bins`, assigned to `users` (staff) |
| **`reports`** | Citizen overflow & damage incident logs | Submitted by `users`, references `bins` / `zones` |

---

## ⚡ Quick Start Guide

### 1. Prerequisites
- **Python 3.10+** (Tested on Python 3.13)
- PowerShell (Windows) or Terminal (macOS / Linux)

### 2. Clone & Navigate to Repository
```powershell
cd "c:\Users\dt588\OneDrive\Desktop\AI-Powered Smart Waste Management System"
```

### 3. Create & Activate Virtual Environment
```powershell
# Create virtual environment
python -m venv venv

# Activate in PowerShell (Windows)
.\venv\Scripts\Activate.ps1

# (Or in Command Prompt)
# .\venv\Scripts\activate.bat
```

### 4. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 5. Configure Environment Variables
Copy `.env.example` to `.env` (already pre-configured for local development):
```powershell
copy .env.example .env
```

### 6. Initialize & Seed Demonstration Data
Run the database seeder to create all SQLite tables and seed realistic sample data:
```powershell
python scripts/seed_data.py
```

### 7. Run the Automated Verification Suite
Verify that all 12 frontend pages, routes, database models, and relationships pass:
```powershell
python scripts/test_api.py
```

### 8. Run the End-to-End Workflow Suite
Test file uploads, AI classification inference, bin registration, sensor updates, auto-alerts, and pickup completions:
```powershell
python scripts/test_workflows.py
```

### 9. Start the Development Server
```powershell
python run.py
```
Open your browser and navigate to:
- **Application URL**: [http://127.0.0.1:5000](http://127.0.0.1:5000) (Redirects to Login / Dashboard)
- **Health Check API**: [http://127.0.0.1:5000/api/v1/health](http://127.0.0.1:5000/api/v1/health)
- **Bin Telemetry API**: [http://127.0.0.1:5000/api/v1/bins/summary](http://127.0.0.1:5000/api/v1/bins/summary)

---

## 🖥️ Complete Application Pages & Features

| # | Page Name | Route | Key Features & Backend Integrations |
| :--- | :--- | :--- | :--- |
| **1** | **Login Page** | `/login` | Secure session auth, remember me, and 1-click fast demo role switcher (`Admin`, `Staff`, `Citizen`). |
| **2** | **Admin Dashboard** | `/admin/dashboard` | 6 KPI counters, 3 Chart.js charts (Category Donut, Weekly Line, Fill Bar), Live Activity, Priority List. |
| **3** | **Staff Dashboard** | `/staff/dashboard` | Assigned collection tasks, route trigger, pickup completion modal with payload weight entry & bin reset. |
| **4** | **Citizen Dashboard** | `/citizen/dashboard` | Quick AI Scanner widget, 4-stream segregation guide, nearby bins locator, personal scan history. |
| **5** | **AI Waste Scanner** | `/scanner` | Drag-and-drop / camera upload, visual feature analysis, confidence gauge, decomposition & handling tips. |
| **6** | **Smart Bins** | `/bins` | Receptacle directory, zone & stream filters, "Register Smart Bin" modal, and manual telemetry update. |
| **7** | **Live Monitoring** | `/monitoring` | Full-screen Leaflet.js GIS map with CartoDB dark tiles, real-time color-coded fill markers, and hotspot dispatches. |
| **8** | **Alerts Page** | `/alerts` | Severity filter (`critical`, `high`, `medium`), Acknowledge & Resolve actions, auto-overflow logging. |
| **9** | **Collections** | `/collections` | "Schedule Dispatch" modal, in-progress tracking, and driver completed route records. |
| **10** | **Analytics** | `/analytics` | Monthly diversion yield graph, sector load comparison, total diverted weight in kg, and CSV export. |
| **11** | **Reports Page** | `/reports` | Citizen issue filings (overflow, vandalism, dumping) with photo evidence upload & admin resolution review. |
| **12** | **User Management** | `/users` | Directory of municipal accounts, role assignment (`admin`, `staff`, `citizen`), and activation toggles. |
| **13** | **Settings** | `/settings` | Personal profile editor, password update, and sensor threshold parameter display (70% / 85%). |


---

## 🔐 Default Demonstration Accounts

| Role | Username | Password | Purpose |
| :--- | :--- | :--- | :--- |
| **Administrator** | `admin` | `Admin@123` | Full city-wide monitoring, zones, alerts, analytics |
| **Sanitation Staff** | `staff_john` | `Staff@123` | Route management, assigned pickups, bin empty logs |
| **Citizen** | `citizen_alice` | `Citizen@123` | Nearest bin locator, AI waste classifier, issue reports |

---

## 📡 API Reference (Foundation)

### 1. Health Check
`GET /api/v1/health`
```json
{
  "database": {
    "engine": "SQLite",
    "stats": {
      "active_alerts": 3,
      "bins": 8,
      "users": 4,
      "zones": 3
    },
    "status": "connected"
  },
  "environment": "development",
  "service": "ECO-SMART AI Waste Management Engine",
  "status": "healthy",
  "timestamp": "2026-11-01T16:43:35.309589",
  "version": "1.0.0"
}
```

### 2. Bin Telemetry Summary
`GET /api/v1/bins/summary`
```json
{
  "total_bins": 8,
  "normal_bins": 4,
  "near_full_bins": 2,
  "overflow_bins": 2,
  "timestamp": "2026-11-01T16:43:42.983935"
}
```

---

## 🎨 Theme & Design Standard
- **Primary Navy**: `#0b132b` / `#1c2541` (Deep smart-city background & panels)
- **Accent Emerald Green**: `#10b981` / `#059669` (Eco sustainability & organic stream)
- **Recyclable Blue**: `#3b82f6`
- **Hazardous Red**: `#ef4444`
- **Typography**: Inter / system-ui clean modern sans-serif
