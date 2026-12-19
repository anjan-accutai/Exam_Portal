import io
import os
import sys
import time
from types import SimpleNamespace
from cryptography.hazmat.primitives.asymmetric import ec
import jwt
import openpyxl
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import create_app

TEST_SUPABASE_URL = "https://e2e-project.supabase.co"
_EC_PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())
_EC_PUBLIC_KEY = _EC_PRIVATE_KEY.public_key()


class _FakeJwksClient:
    def get_signing_key_from_jwt(self, _token: str):
        return SimpleNamespace(key=_EC_PUBLIC_KEY)


def _sign_es256_jwt(sub: str, role: str, student_id: str = None, email: str = "") -> str:
    now = int(time.time())
    app_meta = {"role": role}
    if student_id:
        app_meta["student_id"] = student_id
    payload = {
        "sub": sub,
        "aud": "authenticated",
        "iss": f"{TEST_SUPABASE_URL}/auth/v1",
        "iat": now,
        "exp": now + 3600,
        "email": email,
        "app_metadata": app_meta,
    }
    return jwt.encode(payload, _EC_PRIVATE_KEY, algorithm="ES256", headers={"kid": "test-kid-1"})


@pytest.fixture()
def client(tmp_path):
    db_file = str(tmp_path / "e2e_exam.db")
    application = create_app(
        db_path=db_file,
        seed_data=True,
        supabase_url=TEST_SUPABASE_URL,
        supabase_jwks_client=_FakeJwksClient(),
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
    admin_headers = {
        "Authorization": f"Bearer {_sign_es256_jwt('admin-1', 'admin', email='admin@example.com')}"
    }
    student_headers = {
        "Authorization": f"Bearer {_sign_es256_jwt('stu-108', 'student', student_id='STU108', email='stu108@example.com')}"
    }

    # Unauthenticated requests to protected routes are blocked (401)
    assert client.get("/api/admin/dashboard").status_code == 401
    assert client.post("/api/guidelines/accept", json={"accepted": True}).status_code == 401

    # Student token cannot access admin endpoints (403)
    assert client.get("/api/admin/dashboard", headers=student_headers).status_code == 403
    assert client.get("/api/admin/session", headers=student_headers).status_code == 403

    # Admin token cannot access student exam endpoints (403)
    assert client.get("/api/session", headers=admin_headers).status_code == 403

    assert client.get("/api/admin/session", headers=admin_headers).json()["authenticated"] is True

    r_tpl = client.get("/api/admin/questions/template.xlsx", headers=admin_headers)
    assert r_tpl.status_code == 200

    r_up = client.post(
        "/api/admin/questions/upload",
        headers=admin_headers,
        files={"file": ("q.xlsx", _sample_excel_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"replace_existing": "false"},
    )
    assert r_up.status_code == 200
    assert r_up.json()["imported_count"] == 20

    r_cfg = client.put(
        "/api/admin/exam-config",
        headers=admin_headers,
        json={"class_name": "Class 5", "chapters": ["Ch. 1", "Ch. 2"], "sub_topics": [], "question_count": 8},
    )
    assert r_cfg.status_code == 200

    r_assign = client.put(
        "/api/admin/students/STU108/exam",
        headers=admin_headers,
        json={"exam_enabled": True},
    )
    assert r_assign.status_code == 200

    r_sess = client.get("/api/session", headers=student_headers)
    assert r_sess.status_code == 200
    assert r_sess.json()["state"] == "pending"
    assert r_sess.json()["question_count"] == 8

    r_start = client.post("/api/guidelines/accept", headers=student_headers, json={"accepted": True})
    assert r_start.status_code == 200
    questions = r_start.json()["questions"]
    assert len(questions) == 8

    r_ans = client.post(
        "/api/exam/answer",
        headers=student_headers,
        json={"question_id": questions[0]["question_id"], "selected_option": "B"},
    )
    assert r_ans.status_code == 200

    r_sub = client.post("/api/exam/submit", headers=student_headers, json={"reason": "manual"})
    assert r_sub.status_code == 200
    assert r_sub.json()["result"]["score"] == 1

    r_pdf = client.get("/api/result/pdf", headers=student_headers)
    assert r_pdf.status_code == 200
    assert r_pdf.content.startswith(b"%PDF-")
