import csv
import hmac
import io
import re
import secrets
import sqlite3
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from auth import (
    ADMIN_COOKIE_NAME,
    AuthError,
    check_admin_access,
    clear_session_cookie,
    get_app_role,
    get_optional_claims,
    is_admin_cookie_authenticated,
    set_session_cookie,
)
from config import Config
from db import DB_INTEGRITY_ERRORS, get_db, reset_questions_sequence_if_empty
from services.exam_service import (
    REASON_LABELS,
    build_result_summary,
    build_result_summary_by_attempt_id,
    build_student_exam_history,
    format_duration,
    format_local_dt,
    get_exam_config_for_class,
    get_matching_question_pool,
    parse_iso,
    sync_attempt_expiry,
    upsert_exam_config,
    utc_now,
)
from services.excel_service import (
    generate_question_template_xlsx,
    parse_questions_excel,
)
from services.pdf_service import generate_exam_paper_pdf, generate_result_pdf

router = APIRouter(prefix="/api/admin")


class AdminLoginPayload(BaseModel):
    passcode: str


class StudentCreatePayload(BaseModel):
    student_id: Optional[str] = None
    name: str
    email: str
    phone: str
    dob: str
    class_name: str
    board: str
    exam_enabled: bool = False


def _generate_student_id(db: sqlite3.Connection) -> str:
    """Generate a unique Student ID starting with '1050' followed by 6 random digits."""
    for _ in range(100):
        candidate = f"1050{secrets.randbelow(900000) + 100000}"
        exists = db.execute(
            "SELECT 1 FROM students WHERE student_id = ?", (candidate,)
        ).fetchone()
        if not exists:
            return candidate
    raise RuntimeError("Failed to generate a unique Student ID.")


class ExamTogglePayload(BaseModel):
    exam_enabled: bool


class StudentStatusPayload(BaseModel):
    is_active: bool


class BulkExamTogglePayload(BaseModel):
    student_ids: List[str]
    exam_enabled: bool


class ExamConfigPayload(BaseModel):
    class_name: str
    exam_name: str = "Assessment Exam"
    chapters: List[str] = []
    sub_topics: List[str] = []
    question_count: int = 10


class QuestionUpdatePayload(BaseModel):
    question_text: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    correct_option: str
    class_name: str
    board: str = ""
    chapter: str
    sub_topic: str
    is_active: bool = True


def _sync_all_in_progress(db: sqlite3.Connection) -> None:
    rows = db.execute(
        "SELECT * FROM exam_attempts WHERE status = 'in_progress'"
    ).fetchall()
    for row in rows:
        sync_attempt_expiry(db, row)


@router.get("/session")
def api_admin_session(request: Request):
    if is_admin_cookie_authenticated(request):
        return {"authenticated": True, "role": "admin"}
    try:
        claims = get_optional_claims(request)
    except AuthError as exc:
        return JSONResponse({"authenticated": False, "detail": exc.detail}, status_code=exc.status_code)
    if claims is None:
        return {"authenticated": False}
    if get_app_role(claims) != "admin":
        return JSONResponse(
            {"authenticated": False, "detail": "Admin privileges required."},
            status_code=403,
        )
    return {
        "authenticated": True,
        "role": "admin",
        "email": claims.get("email"),
        "user_id": claims.get("sub"),
    }


@router.post("/login")
def api_admin_login(payload: AdminLoginPayload, request: Request):
    expected = request.app.state.admin_passcode
    if not hmac.compare_digest(payload.passcode.strip(), expected):
        return JSONResponse({"detail": "Incorrect admin passcode."}, status_code=401)
    resp = JSONResponse({"ok": True, "authenticated": True, "role": "admin"})
    set_session_cookie(
        resp,
        ADMIN_COOKIE_NAME,
        {"admin": True},
        request.app.state.secret_key,
    )
    return resp


@router.post("/logout")
def api_admin_logout():
    resp = JSONResponse({"ok": True})
    clear_session_cookie(resp, ADMIN_COOKIE_NAME)
    return resp


@router.get("/dashboard")
def api_admin_dashboard(request: Request, db: sqlite3.Connection = Depends(get_db)):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    _sync_all_in_progress(db)

    # All historical & active attempts ordered newest-first
    attempt_rows = db.execute(
        """
        SELECT
            a.id AS attempt_id,
            a.student_id,
            s.name,
            s.email,
            s.phone,
            s.class_name,
            s.board,
            s.is_active AS student_is_active,
            a.exam_name,
            a.attempt_number,
            a.status,
            a.start_time,
            a.end_time,
            a.score,
            a.total_questions,
            a.submission_reason,
            a.violation_count
        FROM exam_attempts a
        JOIN students s ON s.student_id = a.student_id
        ORDER BY a.id DESC
        """
    ).fetchall()

    attempts = []
    submitted_scores = []
    in_progress_attempt_students = set()
    exam_names_set = set()
    latest_by_student = {}
    completed_count_by_student = {}

    for a in attempt_rows:
        sid = a["student_id"]
        status = a["status"]
        exam_name = a["exam_name"] or Config.EXAM_TITLE
        exam_names_set.add(exam_name)
        if sid not in latest_by_student:
            latest_by_student[sid] = a
        if status == "in_progress":
            in_progress_attempt_students.add(sid)
        elif status == "submitted":
            completed_count_by_student[sid] = completed_count_by_student.get(sid, 0) + 1
            submitted_scores.append(int(a["score"] or 0))

        pct_display = "-"
        time_taken_display = "-"
        if status == "submitted":
            total_q = int(a["total_questions"] or 10)
            score = int(a["score"] or 0)
            pct = round((score / total_q) * 100, 1) if total_q else 0.0
            pct_display = f"{int(pct)}%" if pct.is_integer() else f"{pct}%"
            if a["start_time"] and a["end_time"]:
                sec = int((parse_iso(a["end_time"]) - parse_iso(a["start_time"])).total_seconds())
                time_taken_display = format_duration(sec)

        attempts.append(
            {
                "attempt_id": a["attempt_id"],
                "attempt_number": int(a["attempt_number"] or 1),
                "exam_name": exam_name,
                "student_id": sid,
                "name": a["name"],
                "email": a["email"],
                "phone": a["phone"],
                "class_name": a["class_name"],
                "board": a["board"],
                "student_is_active": bool(a["student_is_active"]),
                "status": status,
                "score_display": (
                    f"{a['score']} / {a['total_questions']}"
                    if status == "submitted"
                    else "-"
                ),
                "percentage_display": pct_display,
                "start_time_display": format_local_dt(a["start_time"]),
                "end_time_display": format_local_dt(a["end_time"]),
                "time_taken_display": time_taken_display,
                "reason_label": (
                    REASON_LABELS.get(a["submission_reason"], a["submission_reason"])
                    if a["submission_reason"]
                    else "-"
                ),
                "violation_count": int(a["violation_count"] or 0),
            }
        )

    student_rows = db.execute(
        """
        SELECT student_id, name, email, phone, class_name, board, is_active, exam_enabled
        FROM students
        ORDER BY id DESC
        """
    ).fetchall()

    records = []
    pending_count = 0
    for s in student_rows:
        sid = s["student_id"]
        exam_enabled = bool(s["exam_enabled"])
        is_active = bool(s["is_active"])
        latest = latest_by_student.get(sid)
        completed_cnt = completed_count_by_student.get(sid, 0)

        if sid in in_progress_attempt_students:
            status = "in_progress"
        elif exam_enabled and is_active:
            status = "pending"
            pending_count += 1
        elif completed_cnt > 0:
            status = "submitted"
        else:
            status = "no_exam"

        latest_score = "-"
        latest_pct = "-"
        latest_time = "-"
        latest_reason = "-"
        latest_start = "-"
        latest_end = "-"
        latest_viol = 0
        latest_attempt_id = None
        if latest is not None:
            latest_attempt_id = latest["attempt_id"]
            latest_viol = int(latest["violation_count"] or 0)
            latest_start = format_local_dt(latest["start_time"])
            latest_end = format_local_dt(latest["end_time"])
            if latest["status"] == "submitted":
                tq = int(latest["total_questions"] or 10)
                sc = int(latest["score"] or 0)
                pct = round((sc / tq) * 100, 1) if tq else 0.0
                latest_score = f"{sc} / {tq}"
                latest_pct = f"{int(pct)}%" if pct.is_integer() else f"{pct}%"
                latest_reason = REASON_LABELS.get(
                    latest["submission_reason"], latest["submission_reason"] or "-"
                )
                if latest["start_time"] and latest["end_time"]:
                    sec = int(
                        (parse_iso(latest["end_time"]) - parse_iso(latest["start_time"])).total_seconds()
                    )
                    latest_time = format_duration(sec)

        records.append(
            {
                "student_id": sid,
                "name": s["name"],
                "email": s["email"],
                "phone": s["phone"],
                "class_name": s["class_name"],
                "board": s["board"],
                "is_active": is_active,
                "exam_enabled": exam_enabled,
                "completed_count": completed_cnt,
                "attempt_id": latest_attempt_id,
                "status": status,
                "score_display": latest_score,
                "percentage_display": latest_pct,
                "start_time_display": latest_start,
                "end_time_display": latest_end,
                "time_taken_display": latest_time,
                "reason_label": latest_reason,
                "violation_count": latest_viol,
            }
        )

    violations = db.execute(
        """
        SELECT v.id, v.attempt_id, a.exam_name, v.student_id, s.name, s.phone, s.class_name,
               v.event_type, v.violated_at
        FROM tab_violations v
        JOIN students s ON s.student_id = v.student_id
        LEFT JOIN exam_attempts a ON a.id = v.attempt_id
        ORDER BY v.violated_at DESC
        LIMIT 100
        """
    ).fetchall()

    violation_logs = [
        {
            "id": v["id"],
            "attempt_id": v["attempt_id"],
            "exam_name": v["exam_name"] or Config.EXAM_TITLE,
            "student_id": v["student_id"],
            "name": v["name"],
            "phone": v["phone"],
            "class_name": v["class_name"],
            "event_type": v["event_type"],
            "violated_at": format_local_dt(v["violated_at"]),
        }
        for v in violations
    ]

    avg_score = (
        round(sum(submitted_scores) / len(submitted_scores), 1)
        if submitted_scores
        else 0.0
    )

    active_questions_count = db.execute(
        "SELECT COUNT(*) FROM questions WHERE is_active = 1"
    ).fetchone()[0]

    return {
        "stats": {
            "total_students": len(records),
            "submitted": len(submitted_scores),
            "in_progress": len(in_progress_attempt_students),
            "pending": pending_count,
            "avg_score": avg_score,
            "active_questions": active_questions_count,
            "required_questions": Config.QUESTIONS_PER_EXAM,
        },
        "exam_names": sorted(exam_names_set),
        "attempts": attempts,
        "records": records,
        "violation_logs": violation_logs,
    }


@router.get("/export.csv")
def api_export_results_csv(
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
    class_name: Optional[str] = None,
    exam_name: Optional[str] = None,
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    _sync_all_in_progress(db)

    clean_class = (class_name or "").strip()
    clean_exam = (exam_name or "").strip()

    sql = """
        SELECT
            a.id AS attempt_id,
            a.attempt_number,
            a.exam_name,
            s.student_id, s.name, s.class_name,
            a.status, a.score, a.total_questions,
            a.start_time, a.end_time, a.submission_reason, a.violation_count
        FROM exam_attempts a
        JOIN students s ON s.student_id = a.student_id
        WHERE 1=1
    """
    params = []
    if clean_class:
        sql += " AND LOWER(TRIM(s.class_name)) = LOWER(?)"
        params.append(clean_class)
    if clean_exam:
        sql += " AND LOWER(TRIM(a.exam_name)) = LOWER(?)"
        params.append(clean_exam)
    sql += " ORDER BY a.id DESC"
    rows = db.execute(sql, params).fetchall()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Attempt #",
            "Exam Name",
            "Student ID",
            "Student Name",
            "Class",
            "Status",
            "Score",
            "Total Questions",
            "Percentage",
            "Start Time",
            "End Time",
            "Time Taken",
            "Submission Reason",
            "Tab Violations",
        ]
    )

    for r in rows:
        status = r["status"]
        if status == "submitted":
            total_q = int(r["total_questions"] or 10)
            score = int(r["score"] or 0)
            pct = round((score / total_q) * 100, 1) if total_q else 0.0
            pct_str = f"{int(pct)}%" if pct.is_integer() else f"{pct}%"
            sec = (
                int((parse_iso(r["end_time"]) - parse_iso(r["start_time"])).total_seconds())
                if r["start_time"] and r["end_time"]
                else 0
            )
            writer.writerow(
                [
                    int(r["attempt_number"] or 1),
                    r["exam_name"] or Config.EXAM_TITLE,
                    r["student_id"],
                    r["name"],
                    r["class_name"],
                    "Submitted",
                    score,
                    total_q,
                    pct_str,
                    format_local_dt(r["start_time"]),
                    format_local_dt(r["end_time"]),
                    format_duration(sec),
                    REASON_LABELS.get(r["submission_reason"], r["submission_reason"] or ""),
                    r["violation_count"],
                ]
            )
        else:
            writer.writerow(
                [
                    int(r["attempt_number"] or 1),
                    r["exam_name"] or Config.EXAM_TITLE,
                    r["student_id"],
                    r["name"],
                    r["class_name"],
                    "In Progress",
                    "",
                    int(r["total_questions"] or 10),
                    "",
                    format_local_dt(r["start_time"]) if r["start_time"] else "",
                    "",
                    "",
                    "",
                    r["violation_count"] or 0,
                ]
            )

    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="exam_results.csv"'},
    )


@router.get("/attempts/{attempt_id}")
def api_admin_attempt_detail(
    attempt_id: int,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err
    summary = build_result_summary_by_attempt_id(db, attempt_id)
    if summary is None:
        return JSONResponse({"detail": "Submitted attempt not found."}, status_code=404)
    return {"result": summary}


@router.get("/attempts/{attempt_id}/pdf")
def api_admin_download_attempt_pdf(
    attempt_id: int,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err
    summary = build_result_summary_by_attempt_id(db, attempt_id)
    if summary is None:
        return JSONResponse({"detail": "Result PDF not available for this attempt."}, status_code=404)
    pdf_bytes = generate_result_pdf(summary)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="exam_result_{summary["student_id"]}_attempt{summary["attempt_number"]}.pdf"'
            )
        },
    )


@router.get("/attempts/{attempt_id}/paper.pdf")
def api_admin_download_attempt_paper_pdf(
    attempt_id: int,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err
    summary = build_result_summary_by_attempt_id(db, attempt_id, include_paper=True)
    if summary is None:
        return JSONResponse(
            {"detail": "Exam paper PDF not available for this attempt."}, status_code=404
        )
    pdf_bytes = generate_exam_paper_pdf(summary)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="exam_paper_{summary["student_id"]}_attempt{summary["attempt_number"]}.pdf"'
            )
        },
    )


@router.get("/students/{student_id}/history")
def api_admin_student_history(
    student_id: str,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err
    history = build_student_exam_history(db, student_id)
    if history is None:
        return JSONResponse(
            {"detail": f"Student {student_id.strip().upper()} not found."}, status_code=404
        )
    return history


@router.get("/result/{student_id}/pdf")
def api_admin_download_student_pdf(
    student_id: str,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    summary = build_result_summary(db, student_id)
    if summary is None:
        return JSONResponse(
            {"detail": "Result not available for that student."}, status_code=404
        )
    pdf_bytes = generate_result_pdf(summary)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="exam_result_{summary["student_id"]}.pdf"'
        },
    )


@router.post("/attempts/{attempt_id}/reset")
def api_admin_reset_attempt(
    attempt_id: int,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err
    db.execute("DELETE FROM exam_attempts WHERE id = ?", (attempt_id,))
    db.commit()
    return {"ok": True}


@router.get("/students")
def api_admin_students(request: Request, db: sqlite3.Connection = Depends(get_db)):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    rows = db.execute(
        """
        SELECT
            s.id, s.student_id, s.name, s.email, s.phone, s.dob, s.class_name, s.board,
            s.is_active, s.exam_enabled,
            SUM(CASE WHEN a.status = 'submitted' THEN 1 ELSE 0 END) AS completed_count,
            MAX(CASE WHEN a.status = 'in_progress' THEN 1 ELSE 0 END) AS has_in_progress
        FROM students s
        LEFT JOIN exam_attempts a ON a.student_id = s.student_id
        GROUP BY s.id
        ORDER BY s.id DESC
        """
    ).fetchall()

    return {
        "students": [
            {
                "id": r["id"],
                "student_id": r["student_id"],
                "name": r["name"],
                "email": r["email"],
                "phone": r["phone"],
                "dob": r["dob"],
                "class_name": r["class_name"],
                "board": r["board"],
                "is_active": bool(r["is_active"]),
                "exam_enabled": bool(r["exam_enabled"]),
                "completed_count": int(r["completed_count"] or 0),
                "attempt_status": (
                    "in_progress"
                    if r["has_in_progress"]
                    else ("submitted" if (r["completed_count"] or 0) > 0 else "pending")
                ),
            }
            for r in rows
        ]
    }


@router.post("/students")
def api_admin_add_student(
    payload: StudentCreatePayload,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    clean_name = payload.name.strip()
    clean_email = payload.email.strip()
    clean_phone = payload.phone.strip()
    clean_dob = payload.dob.strip()
    clean_class = payload.class_name.strip()
    clean_board = payload.board.strip().upper()

    if (
        not clean_name
        or not clean_email
        or not clean_phone
        or not clean_dob
        or not clean_class
        or not clean_board
    ):
        return JSONResponse(
            {"detail": "Name, Email, Number, DOB, Class, and Board are all required."},
            status_code=400,
        )

    if clean_board not in ("ICSE", "CBSE"):
        return JSONResponse(
            {"detail": "Board must be either ICSE or CBSE."},
            status_code=400,
        )

    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean_email):
        return JSONResponse(
            {"detail": "Please enter a valid email address."}, status_code=400
        )

    phone_digits = re.sub(r"\D", "", clean_phone)
    if not (7 <= len(phone_digits) <= 15):
        return JSONResponse(
            {"detail": "Please enter a valid phone number (7 to 15 digits)."},
            status_code=400,
        )

    raw_id = (payload.student_id or "").strip().upper()
    clean_id = raw_id if raw_id else _generate_student_id(db)

    try:
        db.execute(
            """
            INSERT INTO students (
                student_id, name, email, phone, dob, class_name, board, exam_enabled, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean_id,
                clean_name,
                clean_email,
                clean_phone,
                clean_dob,
                clean_class,
                clean_board,
                1 if payload.exam_enabled else 0,
                utc_now().isoformat(),
            ),
        )
        db.commit()
    except DB_INTEGRITY_ERRORS:
        return JSONResponse(
            {"detail": f"Student ID {clean_id} already exists."}, status_code=409
        )

    return JSONResponse(
        {
            "ok": True,
            "student_id": clean_id,
            "student": {
                "student_id": clean_id,
                "name": clean_name,
                "email": clean_email,
                "phone": clean_phone,
                "dob": clean_dob,
                "class_name": clean_class,
                "board": clean_board,
                "is_active": True,
                "exam_enabled": bool(payload.exam_enabled),
            },
        },
        status_code=201,
    )


@router.delete("/students/{student_id}")
def api_admin_delete_student(
    student_id: str,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    db.execute("DELETE FROM students WHERE student_id = ?", (student_id.strip().upper(),))
    db.commit()
    return {"ok": True}


@router.put("/students/{student_id}/status")
def api_admin_toggle_student_status(
    student_id: str,
    payload: StudentStatusPayload,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    clean_id = student_id.strip().upper()
    row = db.execute(
        "SELECT student_id FROM students WHERE UPPER(TRIM(student_id)) = ?",
        (clean_id,),
    ).fetchone()
    if row is None:
        return JSONResponse({"detail": f"Student {clean_id} not found."}, status_code=404)
    stored_id = row["student_id"]
    if payload.is_active:
        db.execute(
            "UPDATE students SET is_active = 1 WHERE student_id = ?",
            (stored_id,),
        )
    else:
        db.execute(
            "UPDATE students SET is_active = 0, exam_enabled = 0 WHERE student_id = ?",
            (stored_id,),
        )
    db.commit()
    return {"ok": True, "student_id": stored_id, "is_active": payload.is_active}


@router.put("/students/{student_id}/exam")
def api_admin_toggle_student_exam(
    student_id: str,
    payload: ExamTogglePayload,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    clean_id = student_id.strip().upper()
    row = db.execute(
        "SELECT student_id, is_active FROM students WHERE UPPER(TRIM(student_id)) = ?",
        (clean_id,),
    ).fetchone()
    if row is None:
        return JSONResponse({"detail": f"Student {clean_id} not found."}, status_code=404)
    stored_id = row["student_id"]
    if payload.exam_enabled and not int(row["is_active"]):
        return JSONResponse(
            {"detail": "Cannot assign an exam to a student who has left the institute."},
            status_code=400,
        )

    db.execute(
        "UPDATE students SET exam_enabled = ? WHERE student_id = ?",
        (1 if payload.exam_enabled else 0, stored_id),
    )
    db.commit()
    return {"ok": True, "student_id": stored_id, "exam_enabled": payload.exam_enabled}


@router.post("/exams/bulk")
def api_admin_bulk_toggle_exams(
    payload: BulkExamTogglePayload,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    clean_ids = [sid.strip().upper() for sid in payload.student_ids if sid.strip()]
    if not clean_ids:
        return {"ok": True, "updated": 0}

    placeholders = ",".join("?" for _ in clean_ids)
    if payload.exam_enabled:
        cur = db.execute(
            f"UPDATE students SET exam_enabled = 1 WHERE student_id IN ({placeholders}) AND is_active = 1",
            clean_ids,
        )
    else:
        cur = db.execute(
            f"UPDATE students SET exam_enabled = 0 WHERE student_id IN ({placeholders})",
            clean_ids,
        )
    db.commit()
    return {"ok": True, "updated": cur.rowcount, "exam_enabled": payload.exam_enabled}


@router.get("/exam-config")
def api_admin_get_exam_configs(request: Request, db: sqlite3.Connection = Depends(get_db)):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    student_classes = [
        r[0].strip()
        for r in db.execute(
            "SELECT DISTINCT class_name FROM students WHERE TRIM(class_name) != ''"
        ).fetchall()
    ]
    q_rows = db.execute(
        "SELECT class_name, chapter, sub_topic FROM questions WHERE is_active = 1"
    ).fetchall()

    topics_by_class = {}
    for row in q_rows:
        cls = (row["class_name"] or "").strip()
        if not cls:
            continue
        bucket = topics_by_class.setdefault(
            cls,
            {
                "chapters": set(),
                "sub_topics_by_chapter": {},
                "all_sub_topics": set(),
                "total_active": 0,
            },
        )
        bucket["total_active"] += 1
        ch = (row["chapter"] or "").strip()
        sub = (row["sub_topic"] or "").strip()
        if ch:
            bucket["chapters"].add(ch)
        if sub:
            bucket["all_sub_topics"].add(sub)
            if ch:
                bucket["sub_topics_by_chapter"].setdefault(ch, set()).add(sub)

    all_classes = sorted(set(student_classes) | set(topics_by_class.keys()))
    serialized_topics = {}
    configs_by_class = {}

    for cls in all_classes:
        b = topics_by_class.get(cls)
        if b:
            serialized_topics[cls] = {
                "chapters": sorted(b["chapters"]),
                "sub_topics_by_chapter": {
                    k: sorted(v) for k, v in b["sub_topics_by_chapter"].items()
                },
                "all_sub_topics": sorted(b["all_sub_topics"]),
                "total_active": b["total_active"],
            }
        else:
            serialized_topics[cls] = {
                "chapters": [],
                "sub_topics_by_chapter": {},
                "all_sub_topics": [],
                "total_active": 0,
            }
        cfg = get_exam_config_for_class(db, cls)
        cfg["matching_pool_count"] = len(
            get_matching_question_pool(db, cls, cfg["chapters"], cfg["sub_topics"])
        )
        configs_by_class[cls] = cfg

    return {
        "duration_minutes": Config.EXAM_DURATION_SECONDS // 60,
        "classes": all_classes,
        "configs": configs_by_class,
        "topics_by_class": serialized_topics,
    }


@router.put("/exam-config")
def api_admin_save_exam_config(
    payload: ExamConfigPayload,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    try:
        cfg = upsert_exam_config(
            db,
            payload.class_name,
            payload.chapters,
            payload.sub_topics,
            payload.question_count,
            exam_name=payload.exam_name,
        )
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400)

    cfg["matching_pool_count"] = len(
        get_matching_question_pool(
            db, cfg["class_name"], cfg["chapters"], cfg["sub_topics"]
        )
    )
    return {"ok": True, "config": cfg}


def _reset_questions_sequence_if_empty(db: sqlite3.Connection) -> None:
    reset_questions_sequence_if_empty(db)


@router.get("/questions")
def api_admin_questions(request: Request, db: sqlite3.Connection = Depends(get_db)):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    rows = db.execute(
        "SELECT * FROM questions ORDER BY class_name ASC, chapter ASC, sub_topic ASC, id ASC"
    ).fetchall()
    questions = [
        {
            "id": q["id"],
            "question_text": q["question_text"],
            "option_a": q["option_a"],
            "option_b": q["option_b"],
            "option_c": q["option_c"],
            "option_d": q["option_d"],
            "correct_option": q["correct_option"],
            "class_name": q["class_name"],
            "board": q["board"] or "",
            "chapter": q["chapter"],
            "sub_topic": q["sub_topic"],
            "is_active": bool(q["is_active"]),
        }
        for q in rows
    ]
    return {
        "questions": questions,
        "active_count": sum(1 for q in questions if q["is_active"]),
    }


@router.get("/questions/template.xlsx")
def api_admin_download_question_template(request: Request):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err
    xlsx_bytes = generate_question_template_xlsx()
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="question_template.xlsx"'
        },
    )


@router.post("/questions/upload")
def api_admin_upload_questions_excel(
    request: Request,
    file: UploadFile = File(...),
    replace_existing: bool = Form(False),
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    filename = (file.filename or "").lower()
    if filename and not filename.endswith((".xlsx", ".xlsm")):
        return JSONResponse(
            {"detail": "Please upload a valid .xlsx Excel file."},
            status_code=400,
        )

    raw_bytes = file.file.read()
    try:
        parsed_result = parse_questions_excel(raw_bytes)
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400)

    parsed_rows = parsed_result["questions"]
    skipped_rows = parsed_result["skipped_rows"]

    now = utc_now().isoformat()
    try:
        db.execute("BEGIN IMMEDIATE;")
        if replace_existing:
            db.execute("UPDATE questions SET is_active = 0")
            db.execute(
                "DELETE FROM questions WHERE id NOT IN (SELECT DISTINCT question_id FROM answers)"
            )
            _reset_questions_sequence_if_empty(db)

        existing_max = db.execute(
            "SELECT COALESCE(MAX(display_order), 0) FROM questions"
        ).fetchone()[0]
        next_order = int(existing_max) + 1

        db.executemany(
            """
            INSERT INTO questions (
                question_text, option_a, option_b, option_c, option_d,
                correct_option, class_name, board, chapter, sub_topic,
                display_order, is_active, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            [
                (
                    item["question_text"],
                    item["option_a"],
                    item["option_b"],
                    item["option_c"],
                    item["option_d"],
                    item["correct_option"],
                    item["class_name"],
                    item["board"],
                    item["chapter"],
                    item["sub_topic"],
                    next_order + idx,
                    now,
                )
                for idx, item in enumerate(parsed_rows)
            ],
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "ok": True,
        "imported_count": len(parsed_rows),
        "skipped_count": len(skipped_rows),
        "skipped_rows": skipped_rows[:10],
        "replace_existing": replace_existing,
    }


@router.delete("/questions")
def api_admin_delete_all_questions(
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    db.execute("UPDATE questions SET is_active = 0")
    deleted = db.execute(
        "DELETE FROM questions WHERE id NOT IN (SELECT DISTINCT question_id FROM answers)"
    ).rowcount
    _reset_questions_sequence_if_empty(db)
    db.commit()
    remaining_inactive = db.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
    return {
        "ok": True,
        "deleted": deleted,
        "deactivated_referenced": remaining_inactive,
    }


@router.put("/questions/{question_id}")
def api_admin_edit_question(
    question_id: int,
    payload: QuestionUpdatePayload,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    ans = payload.correct_option.strip().upper()
    clean_class = payload.class_name.strip()
    clean_board = payload.board.strip().upper()
    clean_chapter = payload.chapter.strip()
    clean_sub = payload.sub_topic.strip()
    clean_q = payload.question_text.strip()
    clean_a = payload.option_a.strip()
    clean_b = payload.option_b.strip()
    clean_c = payload.option_c.strip()
    clean_d = payload.option_d.strip()

    if (
        not clean_class
        or clean_board not in ("ICSE", "CBSE")
        or not clean_chapter
        or not clean_sub
        or not clean_q
        or not (clean_a and clean_b and clean_c and clean_d)
        or ans not in ("A", "B", "C", "D")
    ):
        return JSONResponse(
            {
                "detail": "All fields (Class, Board ICSE/CBSE, Chapter, Sub Topic, Question, Options A-D, Correct Answer A-D) are required."
            },
            status_code=400,
        )

    cur = db.execute(
        """
        UPDATE questions
        SET question_text = ?, option_a = ?, option_b = ?, option_c = ?, option_d = ?,
            correct_option = ?, class_name = ?, board = ?, chapter = ?, sub_topic = ?, is_active = ?
        WHERE id = ?
        """,
        (
            clean_q,
            clean_a,
            clean_b,
            clean_c,
            clean_d,
            ans,
            clean_class,
            clean_board,
            clean_chapter,
            clean_sub,
            1 if payload.is_active else 0,
            question_id,
        ),
    )
    db.commit()
    if cur.rowcount == 0:
        return JSONResponse({"detail": "Question not found."}, status_code=404)
    return {"ok": True}


@router.delete("/questions/{question_id}")
def api_admin_delete_question(
    question_id: int,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    auth_err = check_admin_access(request)
    if auth_err is not None:
        return auth_err

    try:
        db.execute("DELETE FROM questions WHERE id = ?", (question_id,))
        _reset_questions_sequence_if_empty(db)
        db.commit()
    except DB_INTEGRITY_ERRORS:
        return JSONResponse(
            {
                "detail": "Cannot delete a question used in past attempts."
            },
            status_code=409,
        )
    return {"ok": True}
