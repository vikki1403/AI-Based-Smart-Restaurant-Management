# AI-Based Smart Restaurant Management System (AURA LUXE)
### Complete Production-Ready System (Phases 1 – 7)

A comprehensive, enterprise-grade restaurant management web platform built with **Python 3.11**, **Flask**, **OpenCV (cv2)**, **Scikit-Learn**, **SQLite**, **Flask-SQLAlchemy**, **Waitress WSGI**, **Bootstrap 5**, and custom **Luxury Glassmorphism UI**.

---

## 🍽️ System Overview

The **AI-Based Smart Restaurant Management System** integrates hospitality management with computer vision, machine learning, data science, and business intelligence:

1. **Table Management**: Real-time floor plan tracking table numbers, seating capacities, dining zones, and occupancy statuses (`Available`, `Occupied`, `Reserved`, `Needs Cleaning`).
2. **Menu Management**: Categorized culinary offerings with ingredients, preparation times, selling prices, wholesale ingredient costs, dietary tags, and 86'd availability toggles.
3. **Point of Sale (POS) Order Terminal**: Multi-course order entry, automated subtotal/tax calculation, live kitchen status tracking (`Pending`, `Preparing`, `Ready`, `Completed`), and 1-click AI-suggested pairing additions.
4. **Reservation Booking System**: VIP booking ledger with guest contact details, party sizes, date/time conflict validation, and automatic table assignment.
5. **Computer Vision & Table Monitoring (OpenCV)**: Real-time visual monitoring using MOG2 background subtraction. Automatically renders green bounding boxes for available tables, red for occupied tables, counts active dining duration, alerts on $\ge 5$-minute waiter response delays, and tracks sanitation turnaround.
6. **Smart Queue Management & Waitlist**: Walk-in guest queue ticketing (`Q-101`), party size matching to available tables, dynamic wait-time estimation, SMS notification timestamps, and one-click seating.
7. **Executive Analytics & Reporting**: Verified KPI tracking (revenue, footfall, average ticket size, turnover velocity, waiter response latency), 24-hour peak hour footfall curves, printable executive summaries, and multi-section CSV exports.
8. **Machine Learning Demand Forecasting**: Scikit-Learn regression ensemble predicting daily and shift-level customer covers, ticket volumes, revenue projections, and rush intensity metrics.
9. **AI Food Recommendations & Smart Pricing**: Popularity velocity rankings, course category recommendations, market-basket pairing co-occurrences, dietary preference filters, guest personalization with transparent fallback, and manager-approved dynamic surge/promotional pricing proposals.
10. **Power BI Data Preparation**: Star-schema dimensional data exporter generating 9 normalized CSV datasets for Microsoft Power BI Desktop modeling.

---

## 🛠️ Technology Stack

| Layer | Component | Details |
|---|---|---|
| **Language & Runtime** | Python 3.11.9 | Standard, isolated virtual environment (`venv`) |
| **Backend Framework** | Flask 3.1.3 | Modular Application Factory (`create_app`) pattern |
| **Production WSGI Server** | Waitress 3.0.2 | Cross-platform multi-threaded production WSGI server |
| **Database & ORM** | SQLite & Flask-SQLAlchemy 3.1.1 | Relational database (`instance/restaurant.db`) |
| **Computer Vision Engine** | OpenCV 5.0.0 (`opencv-python-headless`) | MOG2 background subtraction, ROI tracking, MJPEG stream |
| **Machine Learning Engine** | Scikit-Learn 1.9.1, NumPy 2.4.6, Pandas 3.1.1 | Trained regression models (`revenue_model.pkl`, `orders_model.pkl`, `rush_model.pkl`) |
| **Environment & Config** | python-dotenv 1.2.4 | `.env` environment variable isolation |
| **Frontend Framework** | Bootstrap 5.3.3 & Bootstrap Icons | Responsive luxury UI, accessible modals, and toast notifications |
| **Visual Styling** | Custom CSS (`app/static/css/style.css`) | Dark charcoal palette, glassmorphism cards, warm gold & amber accents (`#f59e0b`, `#fbbf24`) |
| **Client-Side Scripting** | JavaScript ES6+ & Chart.js 4.4.2 | Real-time timers, asynchronous AJAX fetch endpoints, interactive analytics charts |

---

## 📁 Project Directory Structure

```text
AI-Powered RestoManager/
├── app/
│   ├── __init__.py              # Application Factory (create_app), registers blueprints & error handlers (404, 500)
│   ├── config.py                # Environment configuration & dotenv loader
│   ├── models.py                # SQLAlchemy ORM models (Table, MenuItem, Order, QueueEntry, PricingSuggestion, etc.)
│   ├── seeder.py                # Seed data initialization for menu, tables, staff, orders, and pricing
│   ├── analytics_engine.py      # KPI aggregations, peak hours analysis, CSV report generator
│   ├── powerbi_exporter.py      # Star-schema dimensional CSV dataset exporter for Power BI Desktop
│   ├── cv/
│   │   ├── __init__.py
│   │   └── monitor.py           # OpenCV TableVisionMonitor engine (MOG2, Green/Red bounding boxes, MJPEG)
│   ├── ml/
│   │   ├── __init__.py
│   │   ├── data_engine.py       # Operational dataset generator (730 days x 3 shifts)
│   │   ├── train_models.py      # Scikit-Learn regression model training (Revenue, Orders, Rush)
│   │   ├── forecaster.py        # ML inference engine for daily and weekly demand projections
│   │   ├── queue_estimator.py   # Dynamic wait-time estimation engine and party-size table matcher
│   │   ├── recommendation_engine.py # AI Food Recommendation, pairings & dietary preference filters
│   │   └── pricing_engine.py    # Smart menu pricing suggestions, demand tiers & manager approval logic
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── main.py              # Core operational routes (Tables, Menu, Orders, POS, Analytics)
│   │   ├── vision.py            # Computer Vision monitoring, waiter service calls, and cleaning routes
│   │   ├── queue.py             # Smart Queue Management, ticket generation, seating & notifications
│   │   ├── pricing.py           # Manager Recommendation Dashboard, approve/reject pricing, and APIs
│   │   └── api.py               # RESTful API endpoints (/api/recommendations, table status updates)
│   ├── static/
│   │   ├── css/
│   │   │   └── style.css        # Luxury dark glassmorphism stylesheet & @media print PDF layout
│   │   └── js/
│   │       └── dashboard.js     # Live clock, modal interactions, AJAX fetch calls & toasts
│   └── templates/
│       ├── base.html            # Master layout with sidebar navigation
│       ├── errors/
│       │   ├── 404.html         # Custom luxury 404 Not Found page
│       │   └── 500.html         # Custom luxury 500 Internal Error page
│       ├── index.html           # Main restaurant admin dashboard with live alert banners & KPI counters
│       ├── tables.html          # Floor plan view with Add/Edit/Delete modals & status changers
│       ├── menu.html            # Culinary menu catalog with Add/Edit/Delete modals & pricing shortcut
│       ├── orders.html          # Live orders & kitchen display tickets with lifecycle progression
│       ├── order_create.html    # POS order creation view with dynamic AI Suggested Pairings
│       ├── reservations.html    # VIP reservation ledger with booking modal & conflict detection
│       ├── queue.html           # Smart Queue Management dashboard with spotlight banner & tickets ledger
│       ├── vision_monitor.html  # Smart Table Monitoring console with live OpenCV video feed and timers
│       ├── analytics.html       # Advanced Restaurant Analytics console with interactive Chart.js widgets
│       ├── pricing_recommendations.html # Manager Recommendation & Smart Pricing Dashboard
│       └── settings.html        # Venue configuration & system diagnostics
├── instance/
│   ├── restaurant.db            # SQLite database file
│   ├── uploads/                 # Uploaded surveillance video files
│   └── ml_models/               # Persisted Scikit-Learn models (*.pkl) & audited metrics (JSON)
├── power_bi_data/               # Normalized CSV datasets and data dictionary for Power BI Desktop
│   ├── README.md                # Comprehensive Power BI schema & star-schema modeling guide
│   ├── dim_tables.csv
│   ├── dim_menu_items.csv
│   ├── dim_staff.csv
│   ├── fact_orders.csv
│   ├── fact_order_items.csv
│   ├── fact_queue_waitlist.csv
│   ├── fact_staff_activity.csv
│   ├── fact_reservations.csv
│   └── fact_demand_forecasts.csv
├── venv/                        # Python 3.11 isolated virtual environment
├── .env.example                 # Environment variable template
├── requirements.txt             # Pinned project dependencies
├── run.py                       # Local development server launcher
├── wsgi.py                      # Production WSGI server launcher (Waitress)
├── export_powerbi.py            # Command-line runner for Power BI data export
├── test_app.py                  # Automated unit test suite (23 comprehensive tests)
├── test_e2e_workflow.py         # Complete 16-step functional integration test
└── verify_localhost.py          # Localhost HTTP socket verification script
```

---

## 🚀 Installation & Execution

### 1. Prerequisites
- **Python 3.11.x** installed.
- Windows PowerShell or macOS/Linux Terminal.

### 2. Environment Setup
Clone the repository and activate the virtual environment:

```powershell
# On Windows PowerShell:
.\venv\Scripts\Activate.ps1

# Or create a new virtual environment if needed:
# python -m venv venv
# .\venv\Scripts\Activate.ps1
# pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and configure options if needed:
```powershell
Copy-Item .env.example .env
```

### 4. Running in Development Mode
```powershell
python run.py
```
Open **`http://127.0.0.1:5000/`** in your browser.

### 5. Running in Production Mode (Waitress WSGI)
```powershell
python wsgi.py
```
Waitress launches multi-threaded production workers on `http://0.0.0.0:5000`.

---

## 🧭 Application Modules & URLs

| URL | View / Feature | Key Functionality |
|---|---|---|
| `/` | **Executive Dashboard** | High-level floor counters, active alert banners, quick action buttons |
| `/tables` | **Floor Management** | Visual grid of 12 dining tables, capacity filters, status changers |
| `/menu` | **Culinary Catalog** | Category accordion, pricing, ingredient costs, dietary tags, availability switches |
| `/orders` | **Orders & Kitchen Display** | Status progressions: `Pending` -> `Preparing` -> `Ready` -> `Completed` |
| `/orders/new` | **POS Order Terminal** | Multi-item order builder with real-time **AI Suggested Pairings** |
| `/reservations` | **VIP Reservations** | Booking ledger with date/time pickers and table assignment validation |
| `/queue` | **Smart Queue Waitlist** | Unique tickets (`Q-101`), party size matching, live wait-time estimation |
| `/vision` | **Computer Vision Console** | OpenCV MJPEG stream, 5-minute waiter response timer, cleaning workflow |
| `/analytics` | **Manager Analytics** | Realized sales KPIs, hourly footfall curves, CSV export, Power BI trigger |
| `/pricing` | **AI Menu & Smart Pricing** | Demand tier velocity, market-basket combos, Approve/Reject pricing proposals |
| `/settings` | **System Diagnostics** | Python, Flask, SQLite runtime environment specs and hardware status |

---

## 🤖 Machine Learning & Forecasting Models

Trained Scikit-Learn models are located in `instance/ml_models/`:
- **Revenue Forecaster** (`revenue_model.pkl`): Ridge Regressor ($R^2 = 0.9819$) predicting gross shift and daily revenue.
- **Order Volume Forecaster** (`orders_model.pkl`): Linear Regressor ($R^2 = 0.9786$) projecting customer order count.
- **Rush Intensity Forecaster** (`rush_model.pkl`): Ridge Regressor ($R^2 = 0.9891$) computing rush score ($10 - 100$).
- **Audited Metrics**: Persisted in `instance/ml_models/model_metrics.json`.

---

## 👁️ Computer Vision Configuration

The OpenCV monitoring engine in `app/cv/monitor.py` supports 3 video input modes configured via the Vision Monitor dashboard:
1. **Simulation Mode (`simulation`)**: Built-in automated occupancy loop generating synthetic restaurant movement, table seatings, service requests, and departures.
2. **Webcam Mode (`0`, `1`)**: Live USB or built-in camera input for real-time table tracking.
3. **Surveillance Video Upload (`video`)**: Upload MP4/AVI surveillance clips to `instance/uploads/` for automated batch processing.

---

## 📊 Power BI Integration

The application exports 9 sanitized, relational datasets specifically structured for Microsoft Power BI Desktop:

### Generating Datasets
Run from the terminal:
```powershell
python export_powerbi.py
```
Or click the **"Power BI Datasets"** button directly on `/analytics`.

### Exported Datasets Location
Files are written to `power_bi_data/`:
1. `dim_tables.csv` (12 records)
2. `dim_menu_items.csv` (14 records)
3. `dim_staff.csv` (4 records)
4. `fact_orders.csv`
5. `fact_order_items.csv`
6. `fact_queue_waitlist.csv`
7. `fact_staff_activity.csv`
8. `fact_reservations.csv`
9. `fact_demand_forecasts.csv`

All 9 normalized CSV datasets are generated by [app/powerbi_exporter.py](app/powerbi_exporter.py) with standardized ISO timestamps and relational IDs (`TableID`, `MenuItemID`, `OrderID`, `StaffID`) ready for Power BI Desktop star-schema modeling.

---

## 🧪 Comprehensive Testing Suite

### 1. Unit & Regression Tests (24 Tests)
Validates all isolated components across Phases 1 through 7:
```powershell
.\venv\Scripts\python.exe -m unittest test_app.py -v
```
*Expected: 24 tests pass (OK).*

### 2. End-to-End Operational Lifecycle Test (16 Steps)
Validates the complete 16-step restaurant service lifecycle:
```powershell
.\venv\Scripts\python.exe test_e2e_workflow.py
```

### 3. Localhost Endpoint Verification
Verifies that all HTTP views and JSON APIs return HTTP 200:
```powershell
.\venv\Scripts\python.exe verify_localhost.py
```

---

## ☁️ GitHub & Render Cloud Deployment

This repository includes ready-to-deploy production files: `wsgi.py`, `Procfile`, `render.yaml`, `.python-version`, `.gitignore`, and `requirements.txt`.

### Step 1: Push Project to GitHub
1. Ensure `.gitignore` is present so local `.env`, `venv/`, and `instance/*.db` files are never pushed.
2. Initialize Git, commit your files, and push to a new GitHub repository:
   ```powershell
   git init
   git add .
   git commit -m "Deploy AI-Based Smart Restaurant Management System"
   git branch -M main
   git remote add origin https://github.com/<your-username>/<your-repo-name>.git
   git push -u origin main
   ```

### Step 2: Deploy on Render (Blueprint or Web Service)
- **Option A — One-Click Blueprint (`render.yaml`)**:
  1. Sign in to [Render](https://render.com) with GitHub.
  2. Click **New +** -> **Blueprint** and select your repository.
  3. Render automatically provisions the Python Web Service (`ai-smart-restaurant-manager`) and PostgreSQL database (`restomanager-db`), generates `SECRET_KEY`, trains the Scikit-Learn models, and launches `python wsgi.py`.
- **Option B — Manual Web Service**:
  1. Click **New +** -> **Web Service** -> select your repository.
  2. **Build Command**: `pip install --upgrade pip && pip install -r requirements.txt && python -m app.ml.train_models`
  3. **Start Command**: `python wsgi.py`
  4. **Health Check Path**: `/health`
  5. **Environment Variables**: `PYTHON_VERSION=3.11.9`, `FLASK_ENV=production`, `FLASK_DEBUG=False`, `VISION_CAMERA_SOURCE=simulation`, `SECRET_KEY` (generate random value), and `DATABASE_URL` (from Render PostgreSQL, or leave unset for ephemeral SQLite demo mode).

---

## 🔒 Security & Deployment Checklist

1. **Secret Key**: Set `SECRET_KEY` in `.env` to a cryptographically strong random token in production.
2. **Database Engine**: Defaults to SQLite (`instance/restaurant.db`). In enterprise clustered deployments, set `DATABASE_URL=postgresql://user:password@host:5432/dbname`.
3. **Customer Privacy**: Queue and reservation guest phone numbers are sanitized and masked in Power BI analytical exports. Computer Vision operates on geometric bounding boxes and motion centroids, never facial recognition.
4. **Human-in-the-Loop Safeguard**: Pricing suggestions **never** change menu prices automatically. Explicit manager approval (`POST /pricing/<id>/approve`) is mandatory.

---

## ⚠️ Known Limitations

1. **Single-Store Co-occurrence**: Basket co-occurrence is currently calculated across the local SQLite database; high-volume chain deployments would benefit from batch distributed matrix factorization.
2. **Camera Hardware Dependency**: Webcam streaming requires direct hardware access; in headless server environments without video inputs, the engine seamlessly utilizes Simulation Mode or uploaded video files.
3. **Manual Cost Entry**: Ingredient costs must be input by the culinary manager on `/menu`. If a dish lacks an entered cost, margin-based pricing constraints cannot be enforced (the system safely alerts the manager instead).
