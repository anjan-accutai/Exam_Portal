import io
import os
import sys
import openpyxl
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import create_app


@pytest.fixture()
def client(tmp_path):
    db_file = str(tmp_path / "e2e_exam.db")
    application = create_app(
        db_path=db_file,
        admin_passcode="secret-admin",
        secret_key="e2e-secret",
        seed_data=True,
    )
    with TestClient(application) as c:
        yield c


def _sample_excel_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Questions"
    ws.append([
        "Class", "Chapter", "Sub Topic", "Question",
        "Option A", "Option B", "Option C", "Option D", "Correct Answer"
    ])
    for i in range(1, 21):
        ws.append([
            "Class 5", f"Ch. {(i - 1) % 3 + 1}", f"Sub {(i - 1) % 2 + 1}", f"Sample Q{i}?",
            "A1", "B1", "C1", "D1", "B"
        ])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_http_student_and_admin_e2e(client: TestClient):
    r_admin = client.post("/api/admin/login", json={"passcode": "secret-admin"})
    assert r_admin.status_code == 200

    r_tpl = client.get("/api/admin/questions/template.xlsx")
    assert r_tpl.status_code == 200

    r_up = client.post(
        "/api/admin/questions/upload",
        files={"file": ("q.xlsx", _sample_excel_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"replace_existing": "false"},
    )
    assert r_up.status_code == 200
    assert r_up.json()["imported_count"] == 20

    r_cfg = client.put(
        "/api/admin/exam-config",
        json={"class_name": "Class 5", "chapters": ["Ch. 1", "Ch. 2"], "sub_topics": [], "question_count": 8},
    )
    assert r_cfg.status_code == 200

    r_assign = client.put("/api/admin/students/STU108/exam", json={"exam_enabled": True})
    assert r_assign.status_code == 200

    r_login = client.post(
        "/api/login", json={"student_id": "STU108", "dob": "2015-02-25"}
    )
    assert r_login.status_code == 200
    assert r_login.json()["state"] == "pending"
    assert r_login.json()["question_count"] == 8

    r_start = client.post("/api/guidelines/accept", json={"accepted": True})
    assert r_start.status_code == 200
    questions = r_start.json()["questions"]
    assert len(questions) == 8

    r_ans = client.post(
        "/api/exam/answer",
        json={"question_id": questions[0]["question_id"], "selected_option": "B"},
    )
    assert r_ans.status_code == 200

    r_sub = client.post("/api/exam/submit", json={"reason": "manual"})
    assert r_sub.status_code == 200
    assert r_sub.json()["result"]["score"] == 1

    r_pdf = client.get("/api/result/pdf")
    assert r_pdf.status_code == 200
    assert r_pdf.content.startswith(b"%PDF-")
