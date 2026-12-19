# Accutai Exam Portal

A web and Windows desktop timed Multiple-Choice Question (MCQ) Exam Portal with separated **`frontend/` (React + Vite + Supabase JS)** and **`backend/` (FastAPI + Uvicorn + SQLite/PostgreSQL + ReportLab + OpenPyXL)** folders.

## Features

- **Student Portal (`/`)**
  - Sign in with **Supabase Auth (Email & Password)** (`role: "student"` in `app_metadata`).
  - Mandatory guidelines acknowledgment before starting each assigned exam.
  - Server-authoritative **20-minute** countdown timer that persists across page reloads.
  - Instant answer auto-save, random per-student question sampling from the configured topic pool, and **3-strike tab-switch detection** (2 warnings, automatic submission on the 3rd switch).
  - **Multi-exam history:** Students can take multiple assigned exams over time and view/download PDFs of past attempts anytime.
- **Admin Portal (`/admin`)**
  - Sign in with a **Supabase Auth Admin account** (`role: "admin"` in `app_metadata`).
  - **Results Dashboard (`/admin`):** Filter current and historical exam attempts by Class, Exam Name, Institute Status, or Student ID/Name; inspect question-by-question breakdowns, download per-attempt Result PDFs, export filtered CSV reports, review tab-switch violation logs, and toggle each student's **Studying / Left Institute** status.
  - **Manage Students (`/admin/students`):** Register students with 6 required fields (**Name**, **Email**, **Phone Number**, **DOB**, **Class**, **Board**) and auto-generated unique **Student IDs** (`1050xxxxxx`); filter by Class or Institute Status and toggle **Studying / Left Institute** (students marked as Left Institute cannot access exams, while historical results remain preserved).
  - **Configure & Assign Exams (`/admin/exams`):** Set Exam Name, multi-select Chapters & Sub-topics, and question count per class; assign or unassign exams for students in the selected class.
  - **Question Bank (`/admin/questions`):** Download the 9-column Excel template (`Class`, `Chapter`, `Sub Topic`, `Question`, `Option A`, `Option B`, `Option C`, `Option D`, `Correct Answer`), bulk-upload MCQs via `.xlsx` (rows with blank required fields are skipped/validated), edit individual questions, or clear the bank.
- **Windows Desktop Packaging (`packaging/`):** Bundle the React UI and FastAPI backend into a standalone Windows executable (`AccutaiExamPortal.exe`) and installer (`AccutaiExamPortal_Setup.exe`).

## Project Structure

```text
Exam portal/
├── .gitignore
├── README.md
├── backend/
│   ├── .env.example             # Backend Supabase JWT / DB config template
│   ├── app.py                   # FastAPI app factory, CORS, SPA static serving
│   ├── auth.py                  # Supabase JWT verification (JWKS / HS256) & app_metadata role checks
│   ├── config.py                # Defaults, 20m duration, 3-violation limit, .env loader
│   ├── db.py                    # SQLite / PostgreSQL (psycopg) schema & migrations
│   ├── desktop_launcher.py      # Windows desktop launcher wrapper
│   ├── seed.py                  # Optional sample student seeder (disabled by default)
│   ├── requirements.txt
│   ├── routes/
│   │   ├── student.py           # /api/* student session, exam, results & PDF
│   │   └── admin.py             # /api/admin/* dashboard, CSV, students, exams, questions
│   ├── services/
│   │   ├── exam_service.py      # Timer, random topic sampling, scoring, multi-attempt history
│   │   ├── excel_service.py     # 9-column .xlsx template generator & strict parser
│   │   └── pdf_service.py       # ReportLab Result PDF generator
│   └── tests/
│       ├── test_exam_services.py
│       └── test_api_e2e.py
├── frontend/
│   ├── .env.example             # Frontend VITE_SUPABASE_* config template
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── vite.config.js           # Proxies /api to http://127.0.0.1:8000 in dev
│   ├── public/
│   │   └── accutai-logo.png
│   └── src/
│       ├── App.jsx              # React Router + auth-guarded session state
│       ├── api.js               # Fetch client with Supabase Bearer JWT headers
│       ├── components/          # Layout, AdminNav, ProtectedRoute
│       ├── context/             # AuthContext (Supabase Auth session & claims)
│       ├── lib/                 # supabase.js client initialization
│       ├── pages/               # Student & Admin pages
│       ├── styles/app.css
│       └── utils/               # classSort.js, studentSearch.js
├── packaging/
│   ├── AccutaiExamPortal.spec   # PyInstaller spec
│   ├── accutai.ico              # Desktop icon
│   ├── build_exe.ps1            # Build script for standalone .exe
│   └── installer.iss            # Inno Setup installer script
└── supabase/
    └── setup_auth_roles.sql     # Assigns role ('admin'/'student') in auth.users.raw_app_meta_data
```

## Configuration & Supabase Auth Setup

1. **Backend env (`backend/.env`):** Copy `backend/.env.example` to `backend/.env` and set:
   - `SUPABASE_URL=https://<your-project-ref>.supabase.co` (for asymmetric JWKS verification) or `SUPABASE_JWT_SECRET` (for legacy HS256).
   - Optional: `EXAM_PORTAL_DB_URL` (PostgreSQL DSN) or `EXAM_PORTAL_DB_PATH` (defaults to `backend/exam_portal.db`).
2. **Frontend env (`frontend/.env.local`):** Copy `frontend/.env.example` to `frontend/.env.local` and set:
   - `VITE_SUPABASE_URL`
   - `VITE_SUPABASE_PUBLISHABLE_KEY`
3. **Supabase Auth roles:** Create users in Supabase Authentication and set `raw_app_meta_data` roles using `supabase/setup_auth_roles.sql` (`{"role": "admin"}` or `{"role": "student", "student_id": "..."}`).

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
# Full HTTP TestClient suite:
python -m pytest backend/tests -v
```
