# Exam Portal

A web-based timed Multiple-Choice Question (MCQ) Exam Portal with separated **`frontend/` (React + Vite)** and **`backend/` (FastAPI + Uvicorn + SQLite + ReportLab)** folders.

## Project Structure

```text
Exam portal/
├── backend/
│   ├── app.py                 # FastAPI app factory, CORS, SPA static serving
│   ├── auth.py                # HMAC-SHA256 signed HTTP-only session cookies
│   ├── config.py              # Duration (20m), question count (10), violation limit (3)
│   ├── db.py                  # SQLite schema & connection management
│   ├── seed.py                # Sample students & 10 starter MCQs
│   ├── requirements.txt
│   ├── routes/
│   │   ├── student.py         # /api/* student & exam endpoints + PDF download
│   │   └── admin.py           # /api/admin/* dashboard, CSV export, student/question CRUD
│   ├── services/
│   │   ├── exam_service.py    # Server-side timer, scoring, violations, auto-submit
│   │   └── pdf_service.py     # ReportLab Result PDF generator (correct answers hidden)
│   └── tests/
│       ├── test_exam_services.py
│       └── test_api_e2e.py
└── frontend/
    ├── index.html
    ├── package.json
    ├── vite.config.js         # Proxies /api to http://127.0.0.1:8000 in dev
    └── src/
        ├── App.jsx            # React Router + server-authoritative session state
        ├── api.js             # Fetch client for /api/*
        ├── components/Layout.jsx
        ├── pages/             # Login, Pending, Guidelines, Exam, Result, Admin pages
        └── styles/app.css
```

## Running in Development (Two Terminals)

**Terminal 1 — Backend (FastAPI + Uvicorn):**
```powershell
cd backend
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

Once `frontend/dist` is built (`npm --prefix frontend run build`), FastAPI serves both the React app and `/api/*` endpoints from Uvicorn:
```powershell
cd backend
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000/` for Students or `http://127.0.0.1:8000/admin` for Admin.

## Default Sample Credentials (Auto-seeded on First Start)

| Student ID | Name | Date of Birth | Class |
| --- | --- | --- | --- |
| `STU101` | Aarav Sharma | `2012-04-15` | Class 8 |
| `STU102` | Diya Patel | `2011-09-22` | Class 9 |
| `STU103` | Rohan Verma | `2010-01-08` | Class 10 |
| `STU104` | Ananya Nair | `2013-06-30` | Class 7 |

- **Admin Passcode:** `admin123` (override via `EXAM_PORTAL_ADMIN_PASSCODE`).

## Running Tests

```powershell
python -m pytest backend/tests/test_exam_services.py -v
# Full HTTP TestClient suite (run in a normal terminal):
python -m pytest backend/tests -v
```
