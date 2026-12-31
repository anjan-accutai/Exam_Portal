import csv
import io
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import jwt
import openpyxl
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from auth import AuthError, get_app_role, require_admin_claims, verify_supabase_jwt
from db import (
    DualRow,
    backup_sqlite_db,
    get_connection,
    init_db,
    is_postgres_dsn,
    restore_sqlite_db,
    translate_sql_for_postgres,
)
from routes.admin import (
    BulkExamTogglePayload,
    ExamConfigPayload,
    ExamTogglePayload,
    QuestionUpdatePayload,
    StudentCreatePayload,
    StudentStatusPayload,
    api_admin_add_student,
    api_admin_attempt_detail,
    api_admin_bulk_toggle_exams,
    api_admin_dashboard,
    api_admin_delete_all_questions,
    api_admin_delete_question,
    api_admin_download_attempt_paper_pdf,
    api_admin_download_attempt_pdf,
    api_admin_download_question_template,
    api_admin_download_student_pdf,
    api_admin_edit_question,
    api_admin_get_exam_configs,
    api_admin_questions,
    api_admin_save_exam_config,
    api_admin_session,
    api_admin_student_history,
    api_admin_students,
    api_admin_toggle_student_exam,
    api_admin_toggle_student_status,
    api_admin_upload_questions_excel,
    api_export_results_csv,
)
from routes.student import (
    AnswerPayload,
    GuidelinesAcceptPayload,
    SubmitPayload,
    ViolationPayload,
    api_download_result_pdf,
    api_exam_status,
    api_guidelines_accept,
    api_record_violation,
    api_result,
    api_save_answer,
    api_session,
    api_submit_exam,
)
from seed import seed_if_empty

TEST_SUPABASE_URL = "https://test-project.supabase.co"
TEST_JWT_SECRET = "test-supabase-jwt-secret-at-least-32-bytes"


def _make_jwt(
    sub: str,
    role: str = None,
    email: str = "",
    student_id: str = None,
    user_metadata: dict = None,
    exp_offset: int = 3600,
    secret: str = TEST_JWT_SECRET,
) -> str:
    now = int(time.time())
    app_meta = {}
    if role is not None:
        app_meta["role"] = role
    if student_id is not None:
        app_meta["student_id"] = student_id
    payload = {
        "sub": sub,
        "aud": "authenticated",
        "iss": f"{TEST_SUPABASE_URL}/auth/v1",
        "iat": now,
        "exp": now + exp_offset,
        "email": email,
        "app_metadata": app_meta,
        "user_metadata": user_metadata or {},
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def _make_request(
    bearer_token: str = None,
    headers: dict = None,
    supabase_url: str = TEST_SUPABASE_URL,
    supabase_jwt_secret: str = TEST_JWT_SECRET,
    supabase_jwks_client=None,
):
    req_headers = dict(headers or {})
    if bearer_token:
        req_headers["Authorization"] = f"Bearer {bearer_token}"
    return SimpleNamespace(
        headers=req_headers,
        app=SimpleNamespace(
            state=SimpleNamespace(
                supabase_url=supabase_url,
                supabase_jwt_secret=supabase_jwt_secret,
                supabase_jwt_audience="authenticated",
                supabase_jwks_client=supabase_jwks_client,
            )
        ),
    )


def _student_request(student_id: str, email: str = "", sub: str = None):
    token = _make_jwt(
        sub=sub or f"sub-{student_id}",
        role="student",
        email=email,
        student_id=student_id,
    )
    return _make_request(bearer_token=token)


def _admin_request(sub: str = "admin-uid-1", email: str = "admin@example.com"):
    token = _make_jwt(sub=sub, role="admin", email=email)
    return _make_request(bearer_token=token)


def _build_class5_excel_bytes(count: int = 60, board: str = "ICSE") -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Questions"
    ws.append([
        "Class", "Board", "Chapter", "Sub Topic", "Question",
        "Option A", "Option B", "Option C", "Option D", "Correct Answer"
    ])
    chapters = ["Ch. 1", "Ch. 2", "Ch. 3"]
    sub_topics = {
        "Ch. 1": ["History", "Devices"],
        "Ch. 2": ["System SW", "Utility SW"],
        "Ch. 3": ["Tables", "Formatting"],
    }
    for idx in range(1, count + 1):
        ch = chapters[(idx - 1) % len(chapters)]
        sub = sub_topics[ch][((idx - 1) // len(chapters)) % 2]
        correct = ("A", "B", "C", "D")[(idx - 1) % 4]
        ws.append([
            "Class 5",
            board,
            ch,
            sub,
            f"Class 5 {board} {ch} {sub} Question {idx}?",
            "Opt A",
            "Opt B",
            "Opt C",
            "Opt D",
            correct,
        ])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_upload_file(filename: str, content: bytes):
    return SimpleNamespace(filename=filename, file=io.BytesIO(content))


@pytest.fixture()
def db_conn(tmp_path):
    db_file = str(tmp_path / "test_exam.db")
    init_db(db_file)
    seed_if_empty(db_file)
    conn = get_connection(db_file)
    conn.execute("UPDATE students SET board = 'ICSE' WHERE board = ''")
    conn.commit()
    try:
        assert conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 0
        admin_req = _admin_request()
        upload_resp = api_admin_upload_questions_excel(
            request=admin_req,
            file=_make_upload_file("class5.xlsx", _build_class5_excel_bytes(60)),
            replace_existing=False,
            db=conn,
        )
        assert upload_resp["imported_count"] == 60
        yield conn
    finally:
        conn.close()


def test_student_session_validation_and_email_linking(db_conn):
    unauth_req = _make_request()
    admin_req = _admin_request()

    r_unauth = api_session(unauth_req, db_conn)
    assert r_unauth["authenticated"] is False
    assert r_unauth["state"] == "unauthenticated"

    # Unregistered email/sub is rejected with 403
    unknown_req = _make_request(bearer_token=_make_jwt(sub="unknown-uid", role="student", email="nobody@example.com"))
    r_unknown = api_session(unknown_req, db_conn)
    assert r_unknown.status_code == 403

    # Registered student linked via verified email (even without student_id in app_metadata)
    api_admin_add_student(
        StudentCreatePayload(
            student_id="STU991",
            name="Email Linked Student",
            email="linked.student@example.com",
            phone="9998887776",
            dob="2015-02-25",
            class_name="Class 5",
            board="CBSE",
            exam_enabled=False,
        ),
        admin_req,
        db_conn,
    )
    email_req = _make_request(
        bearer_token=_make_jwt(sub="supa-uid-991", email="Linked.Student@example.com")
    )
    r_no_exam = api_session(email_req, db_conn)
    assert r_no_exam["authenticated"] is True
    assert r_no_exam["state"] == "no_exam"

    # Verify supabase_user_id was bound to the student row
    bound = db_conn.execute(
        "SELECT supabase_user_id FROM students WHERE student_id = 'STU991'"
    ).fetchone()
    assert bound["supabase_user_id"] == "supa-uid-991"

    # Once admin selects STU991 for the exam, student sees pending state
    api_admin_toggle_student_exam("STU991", ExamTogglePayload(exam_enabled=True), admin_req, db_conn)
    r_ok = api_session(email_req, db_conn)
    assert r_ok["state"] == "pending"
    assert r_ok["student"]["student_id"] == "STU991"
    assert r_ok["student"]["class_name"] == "Class 5"
    assert r_ok["question_count"] == 10
    assert r_ok["duration_minutes"] == 20


def test_random_pool_sampling_and_multi_chapter_subtopic_config(db_conn):
    admin_req = _admin_request()

    # Class without uploaded questions should fail cleanly even if enabled
    api_admin_toggle_student_exam("STU101", ExamTogglePayload(exam_enabled=True), admin_req, db_conn)
    req_c8 = _student_request("STU101")
    r_no_q = api_guidelines_accept(GuidelinesAcceptPayload(accepted=True), req_c8, db_conn)
    assert r_no_q.status_code == 400
    assert "Class 8" in json.loads(r_no_q.body)["detail"]

    # Configure Class 5 exam: 2 chapters, 2 sub-topics, 12 questions (duration stays 20 min)
    cfg_resp = api_admin_save_exam_config(
        ExamConfigPayload(
            class_name="Class 5",
            chapters=["Ch. 1", "Ch. 2"],
            sub_topics=["History", "System SW"],
            question_count=12,
        ),
        admin_req,
        db_conn,
    )
    assert cfg_resp["ok"] is True
    assert cfg_resp["config"]["question_count"] == 12
    assert cfg_resp["config"]["matching_pool_count"] == 20

    all_cfgs = api_admin_get_exam_configs(admin_req, db_conn)
    assert all_cfgs["duration_minutes"] == 20
    assert "Ch. 1" in all_cfgs["topics_by_class"]["Class 5"]["chapters"]

    # Admin explicitly selects these 4 Class 5 students to give the exam
    target_sids = ["STU108", "STU501", "STU502", "STU503"]
    api_admin_bulk_toggle_exams(
        BulkExamTogglePayload(student_ids=target_sids, exam_enabled=True),
        admin_req,
        db_conn,
    )

    # Start exams for selected Class 5 students: each gets 12 random questions strictly from matching pool
    allowed_ids = {
        r["id"]
        for r in db_conn.execute(
            """
            SELECT id FROM questions
            WHERE class_name = 'Class 5'
              AND chapter IN ('Ch. 1', 'Ch. 2')
              AND sub_topic IN ('History', 'System SW')
            """
        ).fetchall()
    }
    assert len(allowed_ids) == 20

    draws = []
    for sid in target_sids:
        req = _student_request(sid)
        sess = api_session(req, db_conn)
        assert sess["question_count"] == 12
        assert sess["duration_minutes"] == 20

        state = api_guidelines_accept(GuidelinesAcceptPayload(accepted=True), req, db_conn)
        assert state["state"] == "in_progress"
        q_ids = [q["question_id"] for q in state["questions"]]
        assert len(q_ids) == 12
        assert len(set(q_ids)) == 12
        assert set(q_ids).issubset(allowed_ids)
        draws.append(tuple(q_ids))

        # Resuming preserves exact same random draw & order
        resumed = api_session(req, db_conn)
        assert [q["question_id"] for q in resumed["questions"]] == q_ids

    assert len(set(draws)) > 1


def test_guidelines_required_before_start(db_conn):
    admin_req = _admin_request()
    api_admin_toggle_student_exam("STU501", ExamTogglePayload(exam_enabled=True), admin_req, db_conn)
    req = _student_request("STU501")
    r_fail = api_guidelines_accept(GuidelinesAcceptPayload(accepted=False), req, db_conn)
    assert r_fail.status_code == 400
    assert db_conn.execute("SELECT COUNT(*) FROM exam_attempts").fetchone()[0] == 0


def test_autosave_change_answer_resume_submit_and_pdf(db_conn):
    admin_req = _admin_request()
    api_admin_toggle_student_exam("STU108", ExamTogglePayload(exam_enabled=True), admin_req, db_conn)
    req = _student_request("STU108")
    state = api_guidelines_accept(GuidelinesAcceptPayload(accepted=True), req, db_conn)
    assigned_q_ids = [q["question_id"] for q in state["questions"]]

    ans_map = {
        r["id"]: r["correct_option"]
        for r in db_conn.execute("SELECT id, correct_option FROM questions").fetchall()
    }

    q1_id = assigned_q_ids[0]
    wrong = "A" if ans_map[q1_id] != "A" else "B"
    res1 = api_save_answer(AnswerPayload(question_id=q1_id, selected_option=wrong), req, db_conn)
    assert res1["answered_count"] == 1

    res1_fix = api_save_answer(
        AnswerPayload(question_id=q1_id, selected_option=ans_map[q1_id]), req, db_conn
    )
    assert res1_fix["answered_count"] == 1

    for qid in assigned_q_ids[1:6]:
        api_save_answer(AnswerPayload(question_id=qid, selected_option=ans_map[qid]), req, db_conn)
    for qid in assigned_q_ids[6:8]:
        w = "A" if ans_map[qid] != "A" else "D"
        api_save_answer(AnswerPayload(question_id=qid, selected_option=w), req, db_conn)

    resumed = api_session(req, db_conn)
    assert resumed["state"] == "in_progress"
    assert resumed["attempt"]["answered_count"] == 8

    submitted = api_submit_exam(SubmitPayload(reason="manual"), req, db_conn)
    assert submitted["state"] == "submitted"
    result = submitted["result"]
    assert result["score"] == 6
    assert result["percentage_display"] == "60%"
    assert result["submission_reason_label"] == "Manual submission"
    assert result["correct_count"] == 6
    assert result["wrong_count"] == 2
    assert result["skipped_count"] == 2
    assert all("correct_option" not in q for q in result["questions"])

    late = api_save_answer(AnswerPayload(question_id=assigned_q_ids[8], selected_option="A"), req, db_conn)
    assert late.status_code == 409

    after = api_session(req, db_conn)
    assert after["state"] == "submitted"

    pdf_resp = api_download_result_pdf(req, db_conn)
    assert pdf_resp.media_type == "application/pdf"
    assert pdf_resp.body.startswith(b"%PDF-")
    assert len(pdf_resp.body) > 1000


def test_tab_violations_warn_twice_and_submit_on_third(db_conn):
    admin_req = _admin_request()
    api_admin_toggle_student_exam("STU502", ExamTogglePayload(exam_enabled=True), admin_req, db_conn)
    req = _student_request("STU502")
    api_guidelines_accept(GuidelinesAcceptPayload(accepted=True), req, db_conn)

    v1 = api_record_violation(ViolationPayload(event_type="tab_hidden"), req, db_conn)
    assert v1["violation_count"] == 1
    assert v1["auto_submitted"] is False

    v2 = api_record_violation(ViolationPayload(event_type="window_blur"), req, db_conn)
    assert v2["violation_count"] == 2
    assert v2["auto_submitted"] is False

    v3 = api_record_violation(ViolationPayload(event_type="tab_hidden"), req, db_conn)
    assert v3["violation_count"] == 3
    assert v3["auto_submitted"] is True
    assert v3["submitted"] is True
    assert v3["result"]["submission_reason_label"] == "Tab violations"

    viol_rows = db_conn.execute(
        "SELECT * FROM tab_violations WHERE student_id = 'STU502'"
    ).fetchall()
    assert len(viol_rows) == 3


def test_server_side_deadline_enforcement(db_conn):
    admin_req = _admin_request()
    api_admin_toggle_student_exam("STU503", ExamTogglePayload(exam_enabled=True), admin_req, db_conn)
    req = _student_request("STU503")
    state = api_guidelines_accept(GuidelinesAcceptPayload(accepted=True), req, db_conn)

    past_start = datetime.now(timezone.utc) - timedelta(minutes=25)
    past_deadline = past_start + timedelta(minutes=20)
    db_conn.execute(
        "UPDATE exam_attempts SET start_time = ?, deadline = ? WHERE student_id = 'STU503'",
        (past_start.isoformat(), past_deadline.isoformat()),
    )
    db_conn.commit()

    q1_id = state["questions"][0]["question_id"]
    late_resp = api_save_answer(AnswerPayload(question_id=q1_id, selected_option="A"), req, db_conn)
    assert late_resp.status_code == 409

    status_resp = api_exam_status(req, db_conn)
    assert status_resp["status"] == "submitted"
    assert status_resp["result"]["submission_reason_label"] == "Time up"
    assert status_resp["result"]["time_taken_display"] == "20m 00s"


def test_admin_auth_csv_students_and_excel_upload(db_conn):
    unauth_req = _make_request()
    assert api_admin_dashboard(unauth_req, db_conn).status_code == 401
    assert api_admin_session(unauth_req) == {"authenticated": False}

    # Spoofed role in user_metadata must NOT grant admin access (403)
    spoofed_req = _make_request(
        bearer_token=_make_jwt(
            sub="spoof-uid",
            role="student",
            user_metadata={"role": "admin"},
        )
    )
    assert api_admin_dashboard(spoofed_req, db_conn).status_code == 403
    assert api_admin_session(spoofed_req).status_code == 403

    # Expired or wrong-secret token must be rejected with 401
    expired_req = _make_request(bearer_token=_make_jwt(sub="admin-1", role="admin", exp_offset=-60))
    assert api_admin_dashboard(expired_req, db_conn).status_code == 401
    bad_sig_req = _make_request(
        bearer_token=_make_jwt(sub="admin-1", role="admin", secret="wrong-jwt-secret-that-is-over-32-bytes")
    )
    assert api_admin_dashboard(bad_sig_req, db_conn).status_code == 401

    admin_req = _admin_request()
    assert api_admin_session(admin_req)["authenticated"] is True
    add_stu = api_admin_add_student(
        StudentCreatePayload(
            student_id="STU599",
            name="Test Class 5 Student",
            email="stu599@example.com",
            phone="9876543210",
            dob="2015-05-10",
            class_name="Class 5",
            board="ICSE",
            exam_enabled=True,
        ),
        admin_req,
        db_conn,
    )
    assert add_stu.status_code == 201

    stu_req = _student_request("STU599")
    start_state = api_guidelines_accept(GuidelinesAcceptPayload(accepted=True), stu_req, db_conn)
    first_qid = start_state["questions"][0]["question_id"]
    api_submit_exam(SubmitPayload(reason="manual"), stu_req, db_conn)

    # Submitted result is persisted in exam_attempts.result_json and questions can be fully deleted
    attempt_row = db_conn.execute(
        "SELECT id, result_json FROM exam_attempts WHERE student_id = 'STU599' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert attempt_row is not None and attempt_row["result_json"]
    parsed_res = json.loads(attempt_row["result_json"])
    assert len(parsed_res["questions"]) >= 1
    assert parsed_res["questions"][0]["correct_option"] in ("A", "B", "C", "D")

    del_used = api_admin_delete_question(first_qid, admin_req, db_conn)
    assert (del_used if isinstance(del_used, dict) else {}).get("ok") is True

    # CSV export includes Class filter and attempt columns
    csv_c5 = api_export_results_csv(admin_req, db_conn, class_name="Class 5")
    c5_rows = list(csv.reader(io.StringIO(csv_c5.body.decode("utf-8"))))
    assert c5_rows[0][:6] == [
        "Attempt #",
        "Exam Name",
        "Student ID",
        "Student Name",
        "Class",
        "Status",
    ]
    assert all(r[4] == "Class 5" for r in c5_rows[1:])
    stu599_row = next(r for r in c5_rows[1:] if r[2] == "STU599")
    assert stu599_row[5] == "Submitted"

    # Clearing ALL questions deletes every row while keeping JSON results & Result/Paper PDFs intact
    clear_resp = api_admin_delete_all_questions(admin_req, db_conn)
    assert clear_resp["ok"] is True
    assert clear_resp["deactivated_referenced"] == 0
    assert db_conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 0

    pdf_resp = api_admin_download_student_pdf("STU599", admin_req, db_conn)
    assert pdf_resp.media_type == "application/pdf"
    assert pdf_resp.body.startswith(b"%PDF-")

    paper_pdf_resp = api_admin_download_attempt_paper_pdf(attempt_row["id"], admin_req, db_conn)
    assert paper_pdf_resp.media_type == "application/pdf"
    assert paper_pdf_resp.body.startswith(b"%PDF-")

    # Cross-compatibility: if result_json was stored by Supabase RPC without *_display keys, PDF & summary still work
    parsed_res.pop("start_time_display", None)
    parsed_res.pop("end_time_display", None)
    parsed_res.pop("time_taken_display", None)
    db_conn.execute(
        "UPDATE exam_attempts SET result_json = ? WHERE id = ?",
        (json.dumps(parsed_res), attempt_row["id"]),
    )
    db_conn.commit()
    pdf_from_rpc_json = api_admin_download_student_pdf("STU599", admin_req, db_conn)
    assert pdf_from_rpc_json.media_type == "application/pdf"
    assert pdf_from_rpc_json.body.startswith(b"%PDF-")

    valid_claims = verify_supabase_jwt(_make_jwt(sub="u1", role="admin"), admin_req)
    assert get_app_role(valid_claims) == "admin"
    with pytest.raises(AuthError):
        require_admin_claims(spoofed_req)


def test_admin_exam_assignment_toggle_and_bulk(db_conn):
    admin_req = _admin_request()
    stu_req = _student_request("STU504")

    # Student starts with No Exam by default
    sess = api_session(stu_req, db_conn)
    assert sess["state"] == "no_exam"
    blocked = api_guidelines_accept(GuidelinesAcceptPayload(accepted=True), stu_req, db_conn)
    assert blocked.status_code == 400
    assert "no exam assigned" in json.loads(blocked.body)["detail"].lower()

    dash = api_admin_dashboard(admin_req, db_conn)
    stu504_rec = next(r for r in dash["records"] if r["student_id"] == "STU504")
    assert stu504_rec["status"] == "no_exam"

    # Bulk enable STU504 and STU505, then toggle STU505 off
    bulk = api_admin_bulk_toggle_exams(
        BulkExamTogglePayload(student_ids=["STU504", "STU505"], exam_enabled=True),
        admin_req,
        db_conn,
    )
    assert bulk["updated"] == 2
    t_off = api_admin_toggle_student_exam("STU505", ExamTogglePayload(exam_enabled=False), admin_req, db_conn)
    assert t_off["exam_enabled"] is False
    assert api_session(stu_req, db_conn)["state"] == "pending"
    started = api_guidelines_accept(GuidelinesAcceptPayload(accepted=True), stu_req, db_conn)
    assert started["state"] == "in_progress"


def test_excel_template_9_columns_validation_and_delete_all(db_conn):
    admin_req = _admin_request()

    tpl_resp = api_admin_download_question_template(admin_req)
    assert (
        tpl_resp.media_type
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    wb = openpyxl.load_workbook(io.BytesIO(tpl_resp.body))
    ws = wb["Questions"]
    headers = [ws.cell(row=1, column=i).value for i in range(1, 11)]
    assert headers == [
        "Class",
        "Board",
        "Chapter",
        "Sub Topic",
        "Question",
        "Option A",
        "Option B",
        "Option C",
        "Option D",
        "Correct Answer",
    ]

    q_list = api_admin_questions(admin_req, db_conn)["questions"]
    assert len(q_list) == 60
    assert q_list[0]["chapter"] == "Ch. 1"
    assert q_list[0]["board"] == "ICSE"

    bad_wb = openpyxl.Workbook()
    bad_ws = bad_wb.active
    bad_ws.append(headers)
    bad_ws.append(["Class 5", "ICSE", "Ch. 1", "Intro", "Bad question", "A", "B", "C", "D", "Z"])
    bad_buf = io.BytesIO()
    bad_wb.save(bad_buf)
    bad_resp = api_admin_upload_questions_excel(
        request=admin_req,
        file=_make_upload_file("bad.xlsx", bad_buf.getvalue()),
        replace_existing=False,
        db=db_conn,
    )
    assert bad_resp.status_code == 400
    assert "Row 2" in json.loads(bad_resp.body)["detail"]

    del_resp = api_admin_delete_all_questions(admin_req, db_conn)
    assert del_resp["deleted"] == 60
    assert db_conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 0

    # Mixed workbook: rows with ANY blank field or invalid Board are NOT imported as questions
    mix_wb = openpyxl.Workbook()
    mix_ws = mix_wb.active
    mix_ws.append(headers)
    mix_ws.append(["Class 5", "ICSE", "Ch. 1", "History", "Valid Q1?", "A1", "B1", "C1", "D1", "B"])
    mix_ws.append(["", "ICSE", "Ch. 1", "History", "Blank Class?", "A1", "B1", "C1", "D1", "B"])
    mix_ws.append(["Class 5", "", "Ch. 1", "History", "Blank Board?", "A1", "B1", "C1", "D1", "B"])
    mix_ws.append(["Class 5", "IB", "Ch. 1", "History", "Invalid Board?", "A1", "B1", "C1", "D1", "B"])
    mix_ws.append(["Class 5", "CBSE", "", "History", "Blank Chapter?", "A1", "B1", "C1", "D1", "B"])
    mix_ws.append(["Class 5", "CBSE", "Ch. 1", "", "Blank Sub Topic?", "A1", "B1", "C1", "D1", "B"])
    mix_ws.append(["Class 5", "CBSE", "Ch. 1", "History", "Blank Option D?", "A1", "B1", "C1", "", "B"])
    mix_ws.append(["Class 5", "CBSE", "Ch. 1", "History", "Blank Answer?", "A1", "B1", "C1", "D1", ""])
    mix_buf = io.BytesIO()
    mix_wb.save(mix_buf)
    mix_resp = api_admin_upload_questions_excel(
        request=admin_req,
        file=_make_upload_file("mixed.xlsx", mix_buf.getvalue()),
        replace_existing=False,
        db=db_conn,
    )
    assert mix_resp["imported_count"] == 1
    assert mix_resp["skipped_count"] == 7
    assert db_conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 1

    # Edit the uploaded question (reject blank fields, accept valid update)
    # After deleting all questions and uploading a fresh one, ID restarts from 1
    qid = api_admin_questions(admin_req, db_conn)["questions"][0]["id"]
    assert qid == 1
    bad_edit = api_admin_edit_question(
        qid,
        QuestionUpdatePayload(
            question_text="Updated?",
            option_a="A1",
            option_b="B1",
            option_c="C1",
            option_d="D1",
            correct_option="C",
            class_name="Class 5",
            board="ICSE",
            chapter="",
            sub_topic="History",
            is_active=True,
        ),
        admin_req,
        db_conn,
    )
    assert bad_edit.status_code == 400

    ok_edit = api_admin_edit_question(
        qid,
        QuestionUpdatePayload(
            question_text="Updated Q1?",
            option_a="A1",
            option_b="B1",
            option_c="C1",
            option_d="D1",
            correct_option="C",
            class_name="Class 5",
            board="CBSE",
            chapter="Ch. 1",
            sub_topic="Updated Topic",
            is_active=True,
        ),
        admin_req,
        db_conn,
    )
    assert ok_edit["ok"] is True
    updated_q = api_admin_questions(admin_req, db_conn)["questions"][0]
    assert updated_q["question_text"] == "Updated Q1?"
    assert updated_q["board"] == "CBSE"
    assert updated_q["correct_option"] == "C"
    assert updated_q["sub_topic"] == "Updated Topic"


def test_multiple_exams_over_time_preserves_old_results(db_conn):
    admin_req = _admin_request()
    stu_req = _student_request("STU506")

    # Round 1: Unit Test 1 (5 questions)
    api_admin_save_exam_config(
        ExamConfigPayload(
            class_name="Class 5",
            exam_name="Unit Test 1",
            chapters=["Ch. 1"],
            sub_topics=[],
            question_count=5,
        ),
        admin_req,
        db_conn,
    )
    api_admin_toggle_student_exam("STU506", ExamTogglePayload(exam_enabled=True), admin_req, db_conn)

    s1 = api_guidelines_accept(GuidelinesAcceptPayload(accepted=True), stu_req, db_conn)
    assert s1["attempt"]["exam_name"] == "Unit Test 1"
    assert s1["attempt"]["attempt_number"] == 1
    q1_ids = [q["question_id"] for q in s1["questions"]]
    ans_map = {
        r["id"]: r["correct_option"]
        for r in db_conn.execute("SELECT id, correct_option FROM questions").fetchall()
    }
    # Answer 2 correctly in Unit Test 1
    for qid in q1_ids[:2]:
        api_save_answer(AnswerPayload(question_id=qid, selected_option=ans_map[qid]), stu_req, db_conn)
    sub1 = api_submit_exam(SubmitPayload(reason="manual"), stu_req, db_conn)
    att1_id = sub1["result"]["attempt_id"]
    assert sub1["result"]["score"] == 2
    assert sub1["result"]["total_questions"] == 5

    # After submission, exam_enabled resets to False so student awaits next exam
    assert api_session(stu_req, db_conn)["state"] == "submitted"
    assert api_session(stu_req, db_conn)["result"]["attempt_id"] == att1_id

    # Round 2 (weeks later): Admin configures Unit Test 2 (8 questions) and assigns STU506
    api_admin_save_exam_config(
        ExamConfigPayload(
            class_name="Class 5",
            exam_name="Unit Test 2",
            chapters=["Ch. 2", "Ch. 3"],
            sub_topics=[],
            question_count=8,
        ),
        admin_req,
        db_conn,
    )
    api_admin_toggle_student_exam("STU506", ExamTogglePayload(exam_enabled=True), admin_req, db_conn)

    # Student now sees pending Unit Test 2 AND past_results still has Unit Test 1
    sess2 = api_session(stu_req, db_conn)
    assert sess2["state"] == "pending"
    assert sess2["exam_name"] == "Unit Test 2"
    assert len(sess2["past_results"]) == 1
    assert sess2["past_results"][0]["attempt_id"] == att1_id

    s2 = api_guidelines_accept(GuidelinesAcceptPayload(accepted=True), stu_req, db_conn)
    assert s2["attempt"]["exam_name"] == "Unit Test 2"
    assert s2["attempt"]["attempt_number"] == 2
    assert len(s2["questions"]) == 8
    for q in s2["questions"]:
        api_save_answer(
            AnswerPayload(question_id=q["question_id"], selected_option=ans_map[q["question_id"]]),
            stu_req,
            db_conn,
        )
    sub2 = api_submit_exam(SubmitPayload(reason="manual"), stu_req, db_conn)
    att2_id = sub2["result"]["attempt_id"]
    assert sub2["result"]["score"] == 8
    assert sub2["result"]["attempt_number"] == 2
    assert len(sub2["past_results"]) == 2

    # Student can fetch old Unit Test 1 result & PDF anytime
    old_res = api_result(stu_req, attempt_id=att1_id, db=db_conn)
    assert old_res["result"]["exam_name"] == "Unit Test 1"
    assert old_res["result"]["score"] == 2
    old_pdf = api_download_result_pdf(stu_req, attempt_id=att1_id, db=db_conn)
    assert old_pdf.body.startswith(b"%PDF-")

    # Admin dashboard, student list, attempt detail, attempt PDF, and exam-filtered CSV show BOTH exams
    dash = api_admin_dashboard(admin_req, db_conn)
    stu506_attempts = [a for a in dash["attempts"] if a["student_id"] == "STU506"]
    assert len(stu506_attempts) == 2
    assert {a["exam_name"] for a in stu506_attempts} == {"Unit Test 1", "Unit Test 2"}
    assert "Unit Test 1" in dash["exam_names"]
    assert "Unit Test 2" in dash["exam_names"]

    # Admin students list stays 1 row per student with completed_count == 2
    stu_list = api_admin_students(admin_req, db_conn)["students"]
    stu506_rows = [s for s in stu_list if s["student_id"] == "STU506"]
    assert len(stu506_rows) == 1
    assert stu506_rows[0]["completed_count"] == 2

    # Admin can inspect old Unit Test 1 breakdown & download its PDF
    detail1 = api_admin_attempt_detail(att1_id, admin_req, db_conn)
    assert detail1["result"]["exam_name"] == "Unit Test 1"
    assert detail1["result"]["score"] == 2
    admin_pdf1 = api_admin_download_attempt_pdf(att1_id, admin_req, db_conn)
    assert admin_pdf1.body.startswith(b"%PDF-")

    # CSV filtered by Exam Name returns only Unit Test 1
    csv_ut1 = api_export_results_csv(admin_req, db_conn, exam_name="Unit Test 1")
    ut1_rows = list(csv.reader(io.StringIO(csv_ut1.body.decode("utf-8"))))
    assert len(ut1_rows) == 2
    assert ut1_rows[1][1] == "Unit Test 1"
    assert ut1_rows[1][6] == "2"


def test_create_student_required_fields_and_auto_id(db_conn):
    admin_req = _admin_request()

    # Missing required fields (e.g. blank email or board) rejected with 400
    missing_resp = api_admin_add_student(
        StudentCreatePayload(
            name="Riya",
            email="riya@example.com",
            phone="9876543210",
            dob="2015-04-01",
            class_name="Class 5",
            board=" ",
        ),
        admin_req,
        db_conn,
    )
    assert missing_resp.status_code == 400

    # Invalid email rejected with 400
    bad_email_resp = api_admin_add_student(
        StudentCreatePayload(
            name="Riya",
            email="not-an-email",
            phone="9876543210",
            dob="2015-04-01",
            class_name="Class 5",
            board="ICSE",
        ),
        admin_req,
        db_conn,
    )
    assert bad_email_resp.status_code == 400

    # Non-numeric or != 10-digit phone rejected with 400
    for bad_phone in ("98765abcde", "12345678901", "12345"):
        bad_phone_resp = api_admin_add_student(
            StudentCreatePayload(
                name="Riya",
                email="riya@example.com",
                phone=bad_phone,
                dob="2015-04-01",
                class_name="Class 5",
                board="ICSE",
            ),
            admin_req,
            db_conn,
        )
        assert bad_phone_resp.status_code == 400

    # Auto-generated ID starts with 1050 followed by 6 random digits, and all fields persist
    created_ids = set()
    for i in range(3):
        resp = api_admin_add_student(
            StudentCreatePayload(
                name=f"Auto Student {i}",
                email=f"auto{i}@example.com",
                phone=f"987654321{i}",
                dob="2015-04-01",
                class_name="Class 6",
                board="CBSE",
            ),
            admin_req,
            db_conn,
        )
        assert resp.status_code == 201
        body = json.loads(resp.body.decode("utf-8"))
        sid = body["student_id"]
        assert sid.startswith("1050")
        assert len(sid) == 10
        assert sid[4:].isdigit()
        created_ids.add(sid)
        assert body["student"]["email"] == f"auto{i}@example.com"
        assert body["student"]["phone"] == f"987654321{i}"
        assert body["student"]["board"] == "CBSE"

    assert len(created_ids) == 3

    students = api_admin_students(admin_req, db_conn)["students"]
    matched = [s for s in students if s["student_id"] in created_ids]
    assert len(matched) == 3
    assert all(s["board"] == "CBSE" and s["email"].endswith("@example.com") for s in matched)


def test_student_institute_status_toggle_and_guards(db_conn):
    admin_req = _admin_request()

    # Student STU501 starts as Studying (is_active=True) and can be assigned an exam
    res_enable = api_admin_toggle_student_exam(
        "STU501", ExamTogglePayload(exam_enabled=True), admin_req, db_conn
    )
    assert res_enable["exam_enabled"] is True

    # Student completes an exam first
    stu_req = _student_request("STU501")
    api_guidelines_accept(GuidelinesAcceptPayload(accepted=True), stu_req, db_conn)
    api_submit_exam(SubmitPayload(reason="manual"), stu_req, db_conn)

    # Mark STU501 as Left Institute (is_active=False)
    toggle_left = api_admin_toggle_student_status(
        "STU501", StudentStatusPayload(is_active=False), admin_req, db_conn
    )
    assert toggle_left == {"ok": True, "student_id": "STU501", "is_active": False}

    # Assigning a new exam to a student who left is rejected (400)
    assign_left = api_admin_toggle_student_exam(
        "STU501", ExamTogglePayload(exam_enabled=True), admin_req, db_conn
    )
    assert assign_left.status_code == 400

    # Student who left cannot access session (403)
    sess_left = api_session(stu_req, db_conn)
    assert sess_left.status_code == 403

    # Dashboard still preserves historical exam attempts and reflects is_active=False
    dash = api_admin_dashboard(admin_req, db_conn)
    stu501_record = next(r for r in dash["records"] if r["student_id"] == "STU501")
    assert stu501_record["is_active"] is False
    assert stu501_record["completed_count"] == 1
    stu501_attempt = next(a for a in dash["attempts"] if a["student_id"] == "STU501")
    assert stu501_attempt["student_is_active"] is False

    # Re-activating back to Currently Studying restores session access and exam assignment
    toggle_back = api_admin_toggle_student_status(
        "STU501", StudentStatusPayload(is_active=True), admin_req, db_conn
    )
    assert toggle_back == {"ok": True, "student_id": "STU501", "is_active": True}
    sess_back = api_session(stu_req, db_conn)
    assert sess_back["authenticated"] is True


def test_admin_student_complete_exam_history_and_past_papers(db_conn):
    admin_req = _admin_request()

    # Create student with name & phone number so admin can search by them
    create_resp = api_admin_add_student(
        StudentCreatePayload(
            name="Meera Nair",
            email="meera.nair@example.com",
            phone="9811223344",
            dob="2015-06-15",
            class_name="Class 5",
            board="ICSE",
            exam_enabled=True,
        ),
        admin_req,
        db_conn,
    )
    assert create_resp.status_code == 201
    sid = json.loads(create_resp.body.decode("utf-8"))["student_id"]
    stu_req = _student_request(sid)

    # Take 2 exams over time
    ans_map = {
        r["id"]: r["correct_option"]
        for r in db_conn.execute("SELECT id, correct_option FROM questions").fetchall()
    }
    api_admin_save_exam_config(
        ExamConfigPayload(
            class_name="Class 5",
            exam_name="Midterm Computer",
            chapters=[],
            sub_topics=[],
            question_count=5,
        ),
        admin_req,
        db_conn,
    )
    s1 = api_guidelines_accept(GuidelinesAcceptPayload(accepted=True), stu_req, db_conn)
    for q in s1["questions"][:3]:
        api_save_answer(
            AnswerPayload(question_id=q["question_id"], selected_option=ans_map[q["question_id"]]),
            stu_req,
            db_conn,
        )
    sub1 = api_submit_exam(SubmitPayload(reason="manual"), stu_req, db_conn)
    att1_id = sub1["result"]["attempt_id"]

    api_admin_save_exam_config(
        ExamConfigPayload(
            class_name="Class 5",
            exam_name="Final Computer",
            chapters=[],
            sub_topics=[],
            question_count=5,
        ),
        admin_req,
        db_conn,
    )
    api_admin_toggle_student_exam(sid, ExamTogglePayload(exam_enabled=True), admin_req, db_conn)
    s2 = api_guidelines_accept(GuidelinesAcceptPayload(accepted=True), stu_req, db_conn)
    for q in s2["questions"]:
        api_save_answer(
            AnswerPayload(question_id=q["question_id"], selected_option=ans_map[q["question_id"]]),
            stu_req,
            db_conn,
        )
    sub2 = api_submit_exam(SubmitPayload(reason="manual"), stu_req, db_conn)
    att2_id = sub2["result"]["attempt_id"]

    # Dashboard records & attempts include phone number for name + phone lookup
    dash = api_admin_dashboard(admin_req, db_conn)
    dash_record = next(r for r in dash["records"] if r["student_id"] == sid)
    assert dash_record["name"] == "Meera Nair"
    assert dash_record["phone"] == "9811223344"
    dash_attempts = [a for a in dash["attempts"] if a["student_id"] == sid]
    assert len(dash_attempts) == 2
    assert all(a["phone"] == "9811223344" for a in dash_attempts)

    # Complete student history includes summary, both results, and full past exam papers
    history = api_admin_student_history(sid, admin_req, db_conn)
    assert history["student"]["name"] == "Meera Nair"
    assert history["student"]["phone"] == "9811223344"
    assert history["summary"]["total_attempts"] == 2
    assert history["summary"]["submitted_count"] == 2
    assert history["summary"]["best_score_display"] == "5 / 5 (100%)"
    assert len(history["attempts"]) == 2
    assert [a["attempt_id"] for a in history["attempts"]] == [att2_id, att1_id]

    for att in history["attempts"]:
        assert len(att["questions"]) == 5
        for q in att["questions"]:
            assert "option_a" in q and "option_d" in q
            assert q["correct_option"] in ("A", "B", "C", "D")
            assert q["correct_answer_display"]

    # Admin Past Exam Paper PDF downloads cleanly for old attempt
    paper_pdf = api_admin_download_attempt_paper_pdf(att1_id, admin_req, db_conn)
    assert paper_pdf.media_type == "application/pdf"
    assert paper_pdf.body.startswith(b"%PDF-")
    assert len(paper_pdf.body) > 1000


def test_postgres_compat_helpers():
    assert is_postgres_dsn("postgresql://user:pass@192.168.1.10:5432/exam_portal") is True
    assert is_postgres_dsn("postgres://user:pass@host/db") is True
    assert is_postgres_dsn("C:/data/exam_portal.db") is False

    sql = "SELECT * FROM students WHERE student_id = ? AND name != 'What''s ?'"
    translated = translate_sql_for_postgres(sql, has_params=True)
    assert translated == "SELECT * FROM students WHERE student_id = %s AND name != 'What''s ?'"

    row = DualRow(["student_id", "name"], ["1050123456", "Aarav"])
    assert row["student_id"] == "1050123456"
    assert row[0] == "1050123456"
    assert row[1] == "Aarav"
    assert row.keys() == ["student_id", "name"]


def test_sqlite_backup_and_restore(tmp_path):
    src_db = str(tmp_path / "src.db")
    init_db(src_db)
    seed_if_empty(src_db)

    backup_file = str(tmp_path / "backup.db")
    backup_sqlite_db(src_db, backup_file)

    dst_db = str(tmp_path / "restored.db")
    restore_sqlite_db(backup_file, dst_db)
    conn = get_connection(dst_db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM students").fetchone()[0] > 0
    finally:
        conn.close()

    bad_file = str(tmp_path / "bad.db")
    init_conn = get_connection(bad_file)
    init_conn.execute("CREATE TABLE unrelated (id INTEGER)")
    init_conn.commit()
    init_conn.close()
    with pytest.raises(ValueError):
        restore_sqlite_db(bad_file, dst_db)
