from datetime import datetime
import re
import sqlite3
from typing import Any, Dict, List, Optional, Tuple
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from auth import (
    STUDENT_COOKIE_NAME,
    AuthError,
    clear_session_cookie,
    get_optional_claims,
    get_student_cookie_id,
    require_claims,
    resolve_student_from_claims,
    set_session_cookie,
)
from config import Config
from db import get_db
from services.exam_service import (
    build_result_summary,
    finalize_attempt,
    get_active_attempt_for_student,
    get_attempt_for_student,
    get_attempt_questions,
    get_exam_config_for_class,
    get_latest_submitted_attempt,
    get_remaining_seconds,
    get_submitted_attempts_for_student,
    record_tab_violation,
    save_answer,
    start_exam_attempt,
    sync_attempt_expiry,
)
from services.pdf_service import generate_result_pdf

router = APIRouter(prefix="/api")

def build_guidelines(question_count: int) -> List[str]:
    return [
        f"This exam has {question_count} multiple-choice questions. Choose one answer for each question.",
        "You have 20 minutes. The timer is at the top of the screen. It keeps running if you reload the page or log in again.",
        "Your answers are saved as you choose them. You can change an answer until you submit.",
        "Stay on the exam page. Do not open a new tab or switch to another window.",
        "If you leave the exam page, you will get a warning. You can receive two warnings. The third time you leave, your exam will be submitted automatically.",
        "When the 20 minutes end, your exam will be submitted automatically.",
        "Press Submit exam when you finish. You cannot change your answers after you submit.",
        "Work on your own. Do not take help from other people, books, phones, or the internet.",
        "You can take the exam only once.",
        "After you submit, you can download your result PDF.",
    ]


class StudentLoginPayload(BaseModel):
    student_id: str = ""
    password: str = ""


class GuidelinesAcceptPayload(BaseModel):
    accepted: bool = False


class AnswerPayload(BaseModel):
    question_id: int
    selected_option: str


class ViolationPayload(BaseModel):
    event_type: str = "tab_switch"


class SubmitPayload(BaseModel):
    reason: str = "manual"


def _serialize_student(student: sqlite3.Row) -> Dict[str, Any]:
    return {
        "student_id": student["student_id"],
        "name": student["name"],
        "email": student["email"],
        "phone": student["phone"],
        "class_name": student["class_name"],
        "board": student["board"],
        "is_active": bool(student["is_active"]),
    }


def _serialize_questions(questions: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [
        {
            "question_id": q["question_id"],
            "question_order": q["question_order"],
            "question_text": q["question_text_snapshot"],
            "option_a": q["option_a_snapshot"],
            "option_b": q["option_b_snapshot"],
            "option_c": q["option_c_snapshot"],
            "option_d": q["option_d_snapshot"],
            "selected_option": q["selected_option"],
        }
        for q in questions
    ]


def _build_student_session_state(
    db: sqlite3.Connection, student: sqlite3.Row
) -> Dict[str, Any]:
    student_id = student["student_id"]
    class_cfg = get_exam_config_for_class(db, student["class_name"])
    configured_q_count = class_cfg["question_count"]
    exam_name = class_cfg["exam_name"]
    past_results = get_submitted_attempts_for_student(db, student_id)

    base: Dict[str, Any] = {
        "authenticated": True,
        "exam_title": Config.EXAM_TITLE,
        "exam_name": exam_name,
        "question_count": configured_q_count,
        "duration_minutes": Config.EXAM_DURATION_SECONDS // 60,
        "max_violations": Config.MAX_VIOLATIONS,
        "student": _serialize_student(student),
        "past_results": past_results,
    }

    active = get_active_attempt_for_student(db, student_id)
    if active is not None:
        questions = get_attempt_questions(db, active["id"])
        answered_count = sum(1 for q in questions if q["selected_option"] is not None)
        base["state"] = "in_progress"
        base["exam_name"] = active["exam_name"] or exam_name
        base["attempt"] = {
            "attempt_id": active["id"],
            "attempt_number": int(active["attempt_number"] or 1),
            "exam_name": active["exam_name"] or exam_name,
            "remaining_seconds": get_remaining_seconds(active),
            "violation_count": int(active["violation_count"]),
            "max_violations": Config.MAX_VIOLATIONS,
            "answered_count": answered_count,
            "total_questions": len(questions),
        }
        base["questions"] = _serialize_questions(questions)
        return base

    if int(student["exam_enabled"]):
        base["state"] = "pending"
        base["guidelines"] = build_guidelines(configured_q_count)
        return base

    latest_sub = get_latest_submitted_attempt(db, student_id)
    if latest_sub is not None:
        base["state"] = "submitted"
        base["result"] = build_result_summary(db, student_id, latest_sub["id"])
        return base

    base["state"] = "no_exam"
    return base


def _resolve_cookie_student(db: sqlite3.Connection, student_id: str) -> sqlite3.Row:
    student = db.execute(
        "SELECT * FROM students WHERE UPPER(TRIM(student_id)) = ?",
        (student_id,),
    ).fetchone()
    if student is None:
        raise AuthError("Session expired. Please sign in again.", 401)
    if not int(student["is_active"]):
        raise AuthError(
            "Your student account is marked as having left the institute. Contact the administrator.",
            403,
        )
    return student


def _authenticate_student_or_error(
    request: Request, db: sqlite3.Connection
) -> Tuple[Optional[Any], Optional[JSONResponse]]:
    try:
        claims = get_optional_claims(request)
        if claims is not None:
            student = resolve_student_from_claims(db, claims)
            return student, None
        cookie_sid = get_student_cookie_id(request)
        if cookie_sid:
            student = _resolve_cookie_student(db, cookie_sid)
            return student, None
        raise AuthError("Not authenticated.", 401)
    except AuthError as exc:
        return None, JSONResponse({"ok": False, "detail": exc.detail}, status_code=exc.status_code)


def _convert_compact_dob_password(raw_password: str) -> Optional[str]:
    if not re.fullmatch(r"\d{8}", raw_password):
        return None
    day = int(raw_password[0:2])
    month = int(raw_password[2:4])
    year = int(raw_password[4:8])
    try:
        dt = datetime(year, month, day)
    except ValueError:
        return None
    return dt.strftime("%Y-%m-%d")


@router.get("/config")
def api_config():
    return {
        "exam_title": Config.EXAM_TITLE,
        "question_count": Config.QUESTIONS_PER_EXAM,
        "duration_minutes": Config.EXAM_DURATION_SECONDS // 60,
        "max_violations": Config.MAX_VIOLATIONS,
    }


@router.post("/login")
def api_student_login(
    payload: StudentLoginPayload,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    clean_id = (payload.student_id or "").strip().upper()
    raw_password = payload.password or ""
    if not clean_id or not raw_password:
        return JSONResponse(
            {"detail": "Student ID and Password are required."},
            status_code=400,
        )

    if not re.fullmatch(r"\d{8}", raw_password):
        return JSONResponse(
            {"detail": "Password must be 8 digits with no spaces or special characters (like / or .)."},
            status_code=400,
        )

    iso_dob = _convert_compact_dob_password(raw_password)
    if iso_dob is None:
        return JSONResponse(
            {"detail": "Invalid Student ID or Password."},
            status_code=401,
        )

    student = db.execute(
        "SELECT * FROM students WHERE UPPER(TRIM(student_id)) = ? AND (dob = ? OR REPLACE(dob, '-', '') = ?)",
        (clean_id, iso_dob, raw_password),
    ).fetchone()
    if student is None:
        return JSONResponse(
            {"detail": "Invalid Student ID or Password."},
            status_code=401,
        )
    if not int(student["is_active"]):
        return JSONResponse(
            {"detail": "Your student account is marked as having left the institute. Contact the administrator."},
            status_code=403,
        )

    state_data = _build_student_session_state(db, student)
    resp = JSONResponse(state_data)
    secret_key = (
        getattr(getattr(request.app, "state", None), "secret_key", None) or Config.SECRET_KEY
    )
    set_session_cookie(
        resp,
        STUDENT_COOKIE_NAME,
        {"student_id": student["student_id"]},
        secret_key,
    )
    return resp


@router.post("/logout")
def api_student_logout():
    resp = JSONResponse({"ok": True})
    clear_session_cookie(resp, STUDENT_COOKIE_NAME)
    return resp


@router.get("/session")
def api_session(request: Request, db: sqlite3.Connection = Depends(get_db)):
    try:
        claims = get_optional_claims(request)
    except AuthError as exc:
        return JSONResponse(
            {
                "authenticated": False,
                "state": "unauthenticated",
                "detail": exc.detail,
                "exam_title": Config.EXAM_TITLE,
            },
            status_code=exc.status_code,
        )
    if claims is not None:
        try:
            student = resolve_student_from_claims(db, claims)
        except AuthError as exc:
            return JSONResponse(
                {
                    "authenticated": False,
                    "state": "forbidden" if exc.status_code == 403 else "unauthenticated",
                    "detail": exc.detail,
                    "exam_title": Config.EXAM_TITLE,
                },
                status_code=exc.status_code,
            )
        return _build_student_session_state(db, student)

    cookie_sid = get_student_cookie_id(request)
    if cookie_sid:
        try:
            student = _resolve_cookie_student(db, cookie_sid)
            return _build_student_session_state(db, student)
        except AuthError as exc:
            resp = JSONResponse(
                {
                    "authenticated": False,
                    "state": "forbidden" if exc.status_code == 403 else "unauthenticated",
                    "detail": exc.detail,
                    "exam_title": Config.EXAM_TITLE,
                },
                status_code=exc.status_code,
            )
            clear_session_cookie(resp, STUDENT_COOKIE_NAME)
            return resp

    return {
        "authenticated": False,
        "state": "unauthenticated",
        "exam_title": Config.EXAM_TITLE,
    }


@router.get("/guidelines")
def api_guidelines(request: Request, db: sqlite3.Connection = Depends(get_db)):
    student, err = _authenticate_student_or_error(request, db)
    if err is not None:
        return err
    cfg = get_exam_config_for_class(db, student["class_name"])
    return {"guidelines": build_guidelines(cfg["question_count"])}


@router.post("/guidelines/accept")
def api_guidelines_accept(
    payload: GuidelinesAcceptPayload,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    student, err = _authenticate_student_or_error(request, db)
    if err is not None:
        return err
    student_id = student["student_id"]

    active = get_active_attempt_for_student(db, student_id)
    if active is not None:
        return _build_student_session_state(db, student)

    if not payload.accepted:
        return JSONResponse(
            {
                "detail": "Please tick 'I have read and understood the guidelines' before starting."
            },
            status_code=400,
        )

    try:
        start_exam_attempt(db, student_id)
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400)

    return _build_student_session_state(db, student)


@router.post("/exam/answer")
def api_save_answer(
    payload: AnswerPayload,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    student, err = _authenticate_student_or_error(request, db)
    if err is not None:
        return err
    student_id = student["student_id"]

    attempt = get_attempt_for_student(db, student_id)
    if attempt is None:
        return JSONResponse({"ok": False, "detail": "No active exam attempt."}, status_code=400)

    try:
        saved, updated_attempt, msg = save_answer(
            db, attempt["id"], payload.question_id, payload.selected_option
        )
    except ValueError as exc:
        return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

    if not saved:
        return JSONResponse(
            {
                "ok": False,
                "submitted": True,
                "detail": msg,
                "result": build_result_summary(db, student_id, updated_attempt["id"]),
                "past_results": get_submitted_attempts_for_student(db, student_id),
            },
            status_code=409,
        )

    questions = get_attempt_questions(db, updated_attempt["id"])
    answered_count = sum(1 for q in questions if q["selected_option"] is not None)
    return {
        "ok": True,
        "answered_count": answered_count,
        "total_questions": len(questions),
        "remaining_seconds": get_remaining_seconds(updated_attempt),
    }


@router.post("/exam/violation")
def api_record_violation(
    payload: ViolationPayload,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    student, err = _authenticate_student_or_error(request, db)
    if err is not None:
        return err
    student_id = student["student_id"]

    attempt = get_attempt_for_student(db, student_id)
    if attempt is None:
        return JSONResponse({"ok": False, "detail": "No active exam attempt."}, status_code=400)

    outcome = record_tab_violation(db, attempt["id"], event_type=payload.event_type)
    updated = outcome["attempt"]
    is_submitted = updated["status"] == "submitted"

    return {
        "ok": True,
        "violation_count": int(outcome["violation_count"]),
        "max_violations": Config.MAX_VIOLATIONS,
        "auto_submitted": bool(outcome["auto_submitted"]),
        "already_submitted": bool(outcome["already_submitted"]),
        "submitted": is_submitted,
        "remaining_seconds": get_remaining_seconds(updated),
        "result": (
            build_result_summary(db, student_id, updated["id"]) if is_submitted else None
        ),
        "past_results": (
            get_submitted_attempts_for_student(db, student_id) if is_submitted else None
        ),
    }


@router.get("/exam/status")
def api_exam_status(request: Request, db: sqlite3.Connection = Depends(get_db)):
    student, err = _authenticate_student_or_error(request, db)
    if err is not None:
        return err
    student_id = student["student_id"]

    attempt = sync_attempt_expiry(db, get_attempt_for_student(db, student_id))
    if attempt is None:
        return {"ok": True, "status": "pending"}

    is_submitted = attempt["status"] == "submitted"
    return {
        "ok": True,
        "status": attempt["status"],
        "remaining_seconds": get_remaining_seconds(attempt),
        "violation_count": int(attempt["violation_count"]),
        "result": (
            build_result_summary(db, student_id, attempt["id"]) if is_submitted else None
        ),
        "past_results": (
            get_submitted_attempts_for_student(db, student_id) if is_submitted else None
        ),
    }


@router.post("/exam/submit")
def api_submit_exam(
    payload: SubmitPayload,
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
):
    student, err = _authenticate_student_or_error(request, db)
    if err is not None:
        return err
    student_id = student["student_id"]

    attempt = get_active_attempt_for_student(db, student_id)
    if attempt is None:
        latest = get_attempt_for_student(db, student_id)
        if latest is not None and latest["status"] == "submitted":
            return {
                "ok": True,
                "state": "submitted",
                "result": build_result_summary(db, student_id, latest["id"]),
                "past_results": get_submitted_attempts_for_student(db, student_id),
            }
        return JSONResponse({"ok": False, "detail": "No exam attempt found."}, status_code=400)

    reason = payload.reason if payload.reason in ("manual", "time_up") else "manual"
    finalize_attempt(db, attempt["id"], reason)
    return {
        "ok": True,
        "state": "submitted",
        "result": build_result_summary(db, student_id, attempt["id"]),
        "past_results": get_submitted_attempts_for_student(db, student_id),
    }


@router.get("/result")
def api_result(
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
    attempt_id: Optional[int] = None,
):
    student, err = _authenticate_student_or_error(request, db)
    if err is not None:
        return err
    student_id = student["student_id"]

    summary = build_result_summary(db, student_id, attempt_id=attempt_id)
    if summary is None:
        return JSONResponse({"detail": "Result is not available yet."}, status_code=409)

    return {
        "result": summary,
        "past_results": get_submitted_attempts_for_student(db, student_id),
    }


@router.get("/result/pdf")
def api_download_result_pdf(
    request: Request,
    db: sqlite3.Connection = Depends(get_db),
    attempt_id: Optional[int] = None,
):
    student, err = _authenticate_student_or_error(request, db)
    if err is not None:
        return err
    student_id = student["student_id"]

    summary = build_result_summary(db, student_id, attempt_id=attempt_id)
    if summary is None:
        return JSONResponse({"detail": "Result PDF is not available yet."}, status_code=409)

    pdf_bytes = generate_result_pdf(summary)
    filename = f"exam_result_{summary['student_id']}_attempt{summary['attempt_number']}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
