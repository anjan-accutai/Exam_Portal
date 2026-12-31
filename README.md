# Accutai Exam Portal

A full-screen web and Windows desktop timed Multiple-Choice Question (MCQ) Exam Portal with separated **`frontend/` (React + Vite)** and **`backend/` (FastAPI + Uvicorn + SQLite/PostgreSQL + ReportLab + OpenPyXL)** folders.

**Current Version:** `2.0.3` (`frontend/package.json` & `packaging/installer.iss`)  
**Repository:** https://github.com/anjan-accutai/Exam_Portal

## Features

- **Full-Screen Responsive Layout:** Edge-to-edge full-screen UI across Student, Exam HUD, and Admin views on desktop and mobile (`frontend/src/styles/app.css`).
- **Student Portal (`/`)**
  - Sign in with **Student ID (`1050xxxxxx`)** and **Password** (8-digit DOB `DDMMYYYY` with no spaces, `/`, or `.`, masked with Show/Hide toggle; backed by signed HTTP-only `exam_student_session` cookie, with optional Supabase Bearer JWT support).
  - Mandatory guidelines acknowledgment before starting each assigned exam.
  - Server-authoritative **20-minute** countdown timer that persists across page reloads.
  - Instant answer auto-save, random per-student board-filtered question sampling from the configured topic pool, and **3-strike tab-switch detection** (2 warnings, automatic submission on the 3rd switch).
  - **Multi-exam history:** Students can take multiple assigned exams over time and view/download PDFs of past attempts anytime.
- **Admin Portal (`/admin`)**
  - Sign in with shared **Admin Passcode** (default `admin123`, via signed HTTP-only `exam_admin_session` cookie, or optional Supabase Bearer JWT with `role: "admin"` in `app_metadata`).
  - **Results Dashboard (`/admin`):** Filter current and historical exam attempts by Class, Exam Name, Institute Status, or Student ID/Name; inspect question-by-question breakdowns, download per-attempt Result PDFs and Question Paper PDFs (backed by canonical JSON results stored in `exam_attempts.result_json`), export filtered CSV reports, review tab-switch violation logs, and toggle each student's **Studying / Left Institute** status.
  - **Manage Students (`/admin/students`):** Register students with 6 required fields (**Name**, **Email**, **Phone Number** — strict 10-digit numeric input, **DOB**, **Class**, **Board** — `ICSE` or `CBSE`) and auto-generated unique **Student IDs** (`1050xxxxxx`); search students by name, ID, phone, or email, filter by Class or Institute Status, and toggle **Studying / Left Institute** (students marked as Left Institute cannot access exams, while historical results remain preserved).
  - **Configure & Assign Exams (`/admin/exams`):** Set Exam Name, multi-select Chapters & Sub-topics, and question count per class with separate **ICSE / CBSE matching pool counts**; auto-switches the configured Class when selecting or narrowing down to a student, and enforces **ICSE / CBSE board isolation** so ICSE students only receive ICSE questions and CBSE students only receive CBSE questions.
  - **Question Bank (`/admin/questions`):** Download the **10-column** Excel template (`Class`, `Board`, `Chapter`, `Sub Topic`, `Question`, `Option A`, `Option B`, `Option C`, `Option D`, `Correct Answer`) with `ICSE`/`CBSE` validation, bulk-upload MCQs via `.xlsx` (rows with blank required fields or invalid boards are skipped/validated), edit individual questions, or clear the bank (physically deletes all questions from `questions` while preserving submitted results in `exam_attempts.result_json` and PDF downloads).
- **Windows Desktop Packaging (`packaging/`):** Bundle the React UI and FastAPI backend into a standalone Windows executable (`AccutaiExamPortal.exe`) and installer (`AccutaiExamPortal_Setup.exe`).

## Project Structure

```text
Exam portal/
├── .gitignore
├── README.md
├── backend/
│   ├── .env.example             # Optional backend Supabase JWT / DB config template
│   ├── app.py                   # FastAPI app factory, CORS, SPA static serving
│   ├── auth.py                  # Signed HTTP-only cookies & optional Supabase JWT verification
│   ├── config.py                # Defaults, 20m duration, 3-violation limit, .env loader
│   ├── db.py                    # SQLite / PostgreSQL (psycopg) schema & migrations
│   ├── desktop_launcher.py      # Windows desktop launcher wrapper
│   ├── seed.py                  # Optional sample student seeder (disabled by default)
│   ├── requirements.txt
│   ├── routes/
│   │   ├── student.py           # /api/* student login/logout, session, exam, results & PDF
│   │   └── admin.py             # /api/admin/* dashboard, CSV, students, exams, questions
│   ├── services/
│   │   ├── exam_service.py      # Timer, random board-filtered sampling, scoring, history
│   │   ├── excel_service.py     # 10-column .xlsx template generator & strict parser
│   │   └── pdf_service.py       # ReportLab Result PDF generator
│   └── tests/
│       ├── test_exam_services.py
│       └── test_api_e2e.py
├── frontend/
│   ├── .env.example             # Optional frontend VITE_SUPABASE_* config template
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── vite.config.js           # Proxies /api to http://127.0.0.1:8000 in dev
│   ├── public/
│   │   └── accutai-logo.png
│   └── src/
│       ├── App.jsx              # React Router + cookie/JWT session state
│       ├── api.js               # Fetch client for /api/* and /api/admin/*
│       ├── components/          # Layout, AdminNav, ProtectedRoute
│       ├── context/             # AuthContext (optional Supabase Auth session)
│       ├── lib/                 # supabase.js client initialization
│       ├── pages/               # Student & Admin pages
│       ├── styles/app.css       # Full-screen responsive styling
│       └── utils/               # classSort.js, studentSearch.js
├── packaging/
│   ├── AccutaiExamPortal.spec   # PyInstaller spec
│   ├── accutai.ico              # Desktop icon
│   ├── build_exe.ps1            # Build script for standalone .exe
│   └── installer.iss            # Inno Setup installer script (v2.0.3)
└── supabase/
    └── setup_auth_roles.sql     # Optional helper to assign role in auth.users.raw_app_meta_data
```

## Configuration & Optional Supabase Setup

- **Works out of the box locally** using signed HTTP-only cookies, SQLite (`backend/exam_portal.db`), and default admin passcode `admin123` (`EXAM_PORTAL_ADMIN_PASSCODE`).
- **Optional `.env` setup:**
  1. Copy `backend/.env.example` to `backend/.env` to set `SUPABASE_URL` / `SUPABASE_JWT_SECRET`, `EXAM_PORTAL_DB_URL` (PostgreSQL DSN), or `EXAM_PORTAL_DB_PATH`.
  2. Copy `frontend/.env.example` to `frontend/.env.local` if using Supabase Auth JWT tokens (`supabase/setup_auth_roles.sql`).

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

## Packaging Windows Desktop `.exe`

```powershell
.\packaging\build_exe.ps1
```
Produces `dist\AccutaiExamPortal.exe` (and optionally compile `packaging\installer.iss` with Inno Setup for `dist\AccutaiExamPortal_Setup.exe`).

## Running Tests

```powershell
python -m pytest backend/tests/test_exam_services.py -v
# Full backend + HTTP TestClient suite (19 tests):
python -m pytest backend/tests -v
```
