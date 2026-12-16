import base64
import hashlib
import hmac
import json
from typing import Any, Dict, Optional
from fastapi import Request, Response


STUDENT_COOKIE_NAME = "exam_student_session"
ADMIN_COOKIE_NAME = "exam_admin_session"


def _sign(payload_b64: str, secret_key: str) -> str:
    mac = hmac.new(secret_key.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256)
    return base64.urlsafe_b64encode(mac.digest()).decode("ascii").rstrip("=")


def encode_session(data: Dict[str, Any], secret_key: str) -> str:
    raw = json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = _sign(payload_b64, secret_key)
    return f"{payload_b64}.{sig}"


def decode_session(token: Optional[str], secret_key: str) -> Optional[Dict[str, Any]]:
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig = token.rsplit(".", 1)
        expected_sig = _sign(payload_b64, secret_key)
        if not hmac.compare_digest(sig, expected_sig):
            return None
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def set_session_cookie(
    response: Response,
    cookie_name: str,
    data: Dict[str, Any],
    secret_key: str,
    max_age: int = 60 * 60 * 12,
) -> None:
    token = encode_session(data, secret_key)
    response.set_cookie(
        key=cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


def clear_session_cookie(response: Response, cookie_name: str) -> None:
    response.delete_cookie(key=cookie_name, path="/")


def get_student_id(request: Request) -> Optional[str]:
    token = request.cookies.get(STUDENT_COOKIE_NAME)
    data = decode_session(token, request.app.state.secret_key)
    if not data:
        return None
    return data.get("student_id")


def is_admin_authenticated(request: Request) -> bool:
    token = request.cookies.get(ADMIN_COOKIE_NAME)
    data = decode_session(token, request.app.state.secret_key)
    return bool(data and data.get("admin") is True)
