# 🚀 ECO-SMART: Production Deployment Guide for Render

This guide provides end-to-end instructions for deploying the **ECO-SMART AI-Powered Smart Waste Management System** to [Render](https://render.com) using your GitHub repository:
`https://github.com/Divyathakur406/AI-Powered-Smart-Waste-Management-System`

---

## 📋 1. Deployment Architecture Summary

| Component | Production Configuration |
| :--- | :--- |
| **WSGI Entry Point** | `run:app` (Application factory instantiated in `run.py`) |
| **Production Server** | Gunicorn 21.x with 2 workers and 120s timeout |
| **Start Command** | `gunicorn run:app --bind 0.0.0.0:$PORT --workers 2 --timeout 120` |
| **Build Command** | `pip install --upgrade pip && pip install -r requirements.txt && python scripts/init_db.py` |
| **Python Runtime** | Python 3.11.8 (defined in `runtime.txt` & `render.yaml`) |
| **Database Support** | Render Managed PostgreSQL (`DATABASE_URL`) or persistent SQLite |
| **Static & Uploads** | Served with MIME validation & `/uploads/<category>/<filename>` persistent volume route |
| **AI Inference** | MobileNetV2 (Keras) with calibrated NumPy Neural Network weights (`.npz`) |

---

## 🛠️ 2. Environment Variables Reference

Configure these in the **Environment** tab of your Render Web Service:

| Variable | Recommended Production Value | Description |
| :--- | :--- | :--- |
| `FLASK_ENV` | `production` | Enables production mode and disables debug tracebacks |
| `SECRET_KEY` | *(Click "Generate" in Render)* | Cryptographic key for session cookies and CSRF protection |
| `DATABASE_URL` | *(Auto-populated by Render PostgreSQL)* | Database connection URI (auto-converts `postgres://` to `postgresql://`) |
| `PYTHON_VERSION` | `3.11.8` | Sets Python runtime version |
| `ADMIN_USERNAME` | `admin` | Initial Master Administrator username |
| `ADMIN_EMAIL` | `admin@ecosmart.gov` | Master Administrator email address |
| `ADMIN_PASSWORD` | *(Strong custom password)* | Initial Master Administrator password |
| `UPLOAD_FOLDER` | `app/static/uploads` | Path for saving uploaded scan images and reports |
| `MAX_CONTENT_LENGTH`| `16777216` | Maximum file upload size in bytes (16 MB) |

---

## 🌟 3. Option A: Fast Deployment via Render Blueprint (`render.yaml`)

Your repository includes a preconfigured `render.yaml` Blueprint file.

1. Log in to [Render](https://dashboard.render.com/).
2. In the top-right corner, click **New +** and select **Blueprint**.
3. Connect your GitHub repository: `Divyathakur406/AI-Powered-Smart-Waste-Management-System`.
4. Render will parse `render.yaml` and display the blueprint plan:
   - **Web Service**: `ecosmart-waste-system` (Python Web Service)
   - **Database**: `ecosmart-postgres` (Free Tier PostgreSQL)
5. Review the resources and click **Apply**.
6. Render will automatically:
   - Provision the PostgreSQL database.
   - Install dependencies.
   - Execute `scripts/init_db.py` to initialize tables, zones, bins, and admin.
   - Start Gunicorn on `0.0.0.0:$PORT`.
7. Once the build finishes, click the service URL (e.g. `https://ecosmart-waste-system.onrender.com`).

---

## 🔧 4. Option B: Manual Web Service Setup on Render

If you prefer to configure the Web Service manually through the Render Dashboard:

### Step 4.1: (Optional but Recommended) Create a PostgreSQL Database
1. In Render Dashboard, click **New +** -> **PostgreSQL**.
2. Set **Name**: `ecosmart-postgres`
3. Set **Database**: `ecosmart`
4. Set **User**: `ecosmart_user`
5. Set **Region**: `Oregon (US West)` (or closest to your users)
6. Select **Free** plan.
7. Click **Create Database**.
8. Copy the **Internal Database URL** (e.g. `postgres://ecosmart_user:...@ep-xyz.render.com/ecosmart`).

### Step 4.2: Create the Web Service
1. Click **New +** -> **Web Service**.
2. Select **Build and deploy from a Git repository**.
3. Choose your repository: `Divyathakur406/AI-Powered-Smart-Waste-Management-System`.
4. Fill in the configuration:
   - **Name**: `ecosmart-waste-system`
   - **Region**: Same region as your database (e.g. `Oregon`)
   - **Branch**: `master`
   - **Root Directory**: *(leave blank)*
   - **Runtime**: `Python 3`
   - **Build Command**:
     ```bash
     pip install --upgrade pip && pip install -r requirements.txt && python scripts/init_db.py
     ```
   - **Start Command**:
     ```bash
     gunicorn run:app --bind 0.0.0.0:$PORT --workers 2 --timeout 120
     ```
   - **Instance Type**: `Free` (512 MB RAM, 0.1 CPU)

### Step 4.3: Add Environment Variables
In the **Environment Variables** section, add:
- `FLASK_ENV` = `production`
- `PYTHON_VERSION` = `3.11.8`
- `SECRET_KEY` = *(click Generate or enter a secure 32+ character string)*
- `DATABASE_URL` = *(paste your Internal Database URL, or leave blank to use SQLite)*
- `ADMIN_USERNAME` = `admin`
- `ADMIN_EMAIL` = `admin@ecosmart.gov`
- `ADMIN_PASSWORD` = `Admin@12345` *(or choose your own)*

### Step 4.4: Deploy
Click **Create Web Service**. Render will initiate the first build.

---

## 🗃️ 5. Database Initialization & Seeding Details

During the build phase, `scripts/init_db.py` executes automatically:
- **Idempotent table creation**: Uses SQLAlchemy's `db.create_all()` which creates tables only if they do not exist.
- **PostgreSQL URL normalizer**: Automatically converts Render's legacy `postgres://` connection string into standard SQLAlchemy `postgresql://`.
- **Default Provisioning**: If tables are empty, it automatically provisions:
  - 4 Municipal Zones (`ZONE-CBD`, `ZONE-TECH`, `ZONE-RES`, `ZONE-IND`).
  - 1 Master Administrator account (`admin`).
  - 1 Sanitation Staff account (`staff_john`).
  - 1 Citizen account (`citizen_sarah`).
  - 6 Smart Bins with realistic telemetry, fill readings, and active alerts.
- **Safety guarantee**: If data already exists in PostgreSQL or SQLite, the script detects existing records and preserves them without modification.

---

## 🤖 6. AI Classifier & Memory Management on Free Tier

- Render Free Web Services provide **512 MB of RAM**.
- The `AIService` includes a genuine dual-runtime neural network pipeline:
  1. **MobileNetV2 (Keras)**: If TensorFlow is installed and Keras model weights are present at `app/ml/weights/waste_classifier.keras`, inference executes through the Keras model.
  2. **Calibrated NumPy Neural Network**: Uses the committed feedforward convolutional neural network weights at `app/ml/weights/waste_classifier_weights.npz` to run genuine $(224, 224, 3)$ tensor preprocessing, convolution, pooling, and softmax probability inference with low memory footprint.
  3. **Strict Error Reporting**: If model weight files are missing or corrupt, `AIService` raises a clear runtime error instead of fabricating classification results.

---

## 🛡️ 7. Post-Deployment Verification Checklist

Once the deployment shows **"Live"** on Render:

1. **Visit Root URL**: Navigate to `https://<your-subdomain>.onrender.com`. It should redirect to `/login`.
2. **Sign In as Administrator**:
   - Username: `admin`
   - Password: `Admin@12345` (or the password configured in `ADMIN_PASSWORD`)
3. **Verify Dashboards**:
   - Admin Overview: KPIs, Chart.js visualizations, and bin inventories render with 200 OK.
   - Smart Bins: Interactive fill level meters and status badges display properly.
   - Alerts: Operational Alerts table displays live alerts with filter controls.
4. **Test AI Waste Scanner**:
   - Navigate to `/scanner` and upload an image (e.g. plastic bottle or food waste).
   - Confirm classification result, confidence score, and disposal guidance render instantly.
5. **Role-Based Access Control**:
   - Log out and log in as staff (`staff_john` / `Staff@12345`) or citizen (`citizen_sarah` / `Citizen@12345`) to verify role isolation.

---

## 🔍 8. Troubleshooting

| Symptom | Root Cause | Solution |
| :--- | :--- | :--- |
| `NoSuchModuleError: Can't load plugin: sqlalchemy.dialects:postgres` | Render supplies `postgres://` URL | Already resolved in `config.py` using `resolve_database_uri()` |
| `Worker timeout (120s)` on first request | Cold start on Render free tier | The `--timeout 120` setting in Gunicorn allows graceful handling of free tier spin-up |
| `EACCES` or missing upload images | Ephemeral filesystem on free tier | Uploaded images are served via `/uploads/<category>/<filename>`. For permanent persistence across restarts, attach a Render Disk (paid plans) mounted to `/var/data/uploads` and set `UPLOAD_FOLDER=/var/data/uploads` |
