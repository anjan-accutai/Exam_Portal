# Accutai Exam Portal

A web-based timed Multiple-Choice Question (MCQ) Exam Portal with separated **`frontend/` (React + Vite)** and **`backend/` (FastAPI + Uvicorn + SQLite + ReportLab + OpenPyXL)** folders.

## Features

- **Student Portal (`/`)**
  - Sign in with auto-generated **Student ID** (`1050xxxxxx`) and **Date of Birth (`YYYY-MM-DD`)**.
  - Mandatory guidelines acknowledgment before starting each assigned exam.
  - Server-authoritative **20-minute** countdown timer that persists across page reloads.
  - Instant answer auto-save, random per-student question sampling from the configured topic pool, and **3-strike tab-switch detection** (2 warnings, automatic submission on the 3rd switch).
  - **Multi-exam history:** Students can take multiple assigned exams over time and view/download PDFs of past attempts anytime.
- **Admin Portal (`/admin`)**
  - **Results Dashboard (`/admin`):** Filter current and historical exam attempts by Class, Exam Name, Institute Status, or Student ID/Name; inspect question-by-question breakdowns, download per-attempt Result PDFs, export filtered CSV reports, review tab-switch violation logs, and toggle each student's **Studying / Left Institute** status.
  - **Manage Students (`/admin/students`):** Register students with 6 required fields (**Name**, **Email**, **Phone Number**, **DOB**, **Class**, **Board**) and auto-generated unique **Student IDs** starting with `1050` + 6 random digits; filter by Class or Institute Status and toggle **Studying / Left Institute** (students marked as Left Institute cannot log in or receive new exams, while historical results remain preserved).
  - **Configure & Assign Exams (`/admin/exams`):** Set Exam Name, multi-select Chapters & Sub-topics, and question count per class; assign or unassign exams for students in the selected class.
  - **Question Bank (`/admin/questions`):** Download the 9-column Excel template (`Class`, `Chapter`, `Sub Topic`, `Question`, `Option A`, `Option B`, `Option C`, `Option D`, `Correct Answer`), bulk-upload MCQs via `.xlsx` (rows with blank required fields are skipped/validated), edit individual questions, or clear the bank.

## Project Structure

```text
Exam portal/
├── .gitignore
├── README.md
├── backend/
│   ├── app.py                   # FastAPI app factory, CORS, SPA static serving
│   ├── auth.py                  # HMAC-SHA256 signed HTTP-only session cookies
│   ├── config.py                # Defaults, 20m duration, 3-violation limit
│   ├── db.py                    # SQLite schema & automatic column/table migrations
│   ├── seed.py                  # Optional sample student seeder (disabled by default)
│   ├── requirements.txt
│   ├── routes/
│   │   ├── student.py           # /api/* student login, exam session, results & PDF
│   │   └── admin.py             # /api/admin/* dashboard, CSV, students, exams, questions
│   ├── services/
│   │   ├── exam_service.py      # Timer, random topic sampling, scoring, multi-attempt history
│   │   ├── excel_service.py     # 9-column .xlsx template generator & strict parser
│   │   └── pdf_service.py       # ReportLab Result PDF generator
│   └── tests/
│       ├── test_exam_services.py
│       └── test_api_e2e.py
└── frontend/
    ├── index.html
    ├── package.json
    ├── package-lock.json
    ├── vite.config.js           # Proxies /api to http://127.0.0.1:8000 in dev
    ├── public/
    │   └── accutai-logo.png
    └── src/
        ├── App.jsx              # React Router + server-authoritative session state
        ├── api.js               # Fetch client for /api/* and /api/admin/*
        ├── components/          # Layout & AdminNav
        ├── pages/               # Student & Admin pages
        ├── styles/app.css
        └── utils/classSort.js
```

## Running in Development (Two Terminals)

**Terminal 1 — Backend (FastAPI + Uvicorn):**
```powershell
cd backend
pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```

**Terminal 2 — Frontend (React + Vite):**
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173/` for Students or `http://localhost:5173/admin` for Admin.

## Running Production Build (Single Server)

Build the React bundle once (`npm --prefix frontend run build`), then FastAPI serves both the UI and `/api/*` endpoints from Uvicorn:
```powershell
npm --prefix frontend run build
cd backend
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000/` for Students or `http://127.0.0.1:8000/admin` for Admin.

## Configuration & Credentials

- **No `.env` file is required** locally — defaults are defined in `backend/config.py`.
- **Admin Passcode:** `admin123` (override in production via `EXAM_PORTAL_ADMIN_PASSCODE`).
- **Session Signing Key:** Override in production via `EXAM_PORTAL_SECRET_KEY`.
- **Database Path:** Defaults to `backend/exam_portal.db` (override via `EXAM_PORTAL_DB_PATH`). The SQLite database initializes automatically on startup; upload questions via **Question Bank** and register students via **Manage Students**.

## Running Tests

```powershell
python -m pytest backend/tests/test_exam_services.py -v
# Full HTTP TestClient suite (run in a standard terminal):
python -m pytest backend/tests -v
```
