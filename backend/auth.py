import base64
import hashlib
import hmac
import json
from functools import lru_cache
from typing import Any, Dict, Optional, Tuple
import jwt
from jwt import PyJWKClient
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from config import Config

ALLOWED_ASYMMETRIC_ALGS = ("ES256", "RS256", "EdDSA")
ALLOWED_SYMMETRIC_ALGS = ("HS256",)
ADMIN_COOKIE_NAME = "exam_admin_session"
STUDENT_COOKIE_NAME = "exam_student_session"


def _sign_cookie(payload_b64: str, secret_key: str) -> str:
    mac = hmac.new(secret_key.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256)
    return base64.urlsafe_b64encode(mac.digest()).decode("ascii").rstrip("=")


def encode_session(data: Dict[str, Any], secret_key: str) -> str:
    raw = json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = _sign_cookie(payload_b64, secret_key)
    return f"{payload_b64}.{sig}"


def decode_session(token: Optional[str], secret_key: str) -> Optional[Dict[str, Any]]:
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig = token.rsplit(".", 1)
        expected_sig = _sign_cookie(payload_b64, secret_key)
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


def is_admin_cookie_authenticated(request: Request) -> bool:
    cookies = getattr(request, "cookies", None)
    if not cookies:
        return False
    token = cookies.get(ADMIN_COOKIE_NAME)
    secret_key = getattr(getattr(getattr(request, "app", None), "state", None), "secret_key", None) or Config.SECRET_KEY
    data = decode_session(token, secret_key)
    return bool(data and data.get("admin") is True)


def get_student_cookie_id(request: Request) -> Optional[str]:
    cookies = getattr(request, "cookies", None)
    if not cookies:
        return None
    token = cookies.get(STUDENT_COOKIE_NAME)
    secret_key = (
        getattr(getattr(getattr(request, "app", None), "state", None), "secret_key", None)
        or Config.SECRET_KEY
    )
    data = decode_session(token, secret_key)
    if data and isinstance(data.get("student_id"), str) and data["student_id"].strip():
        return data["student_id"].strip().upper()
    return None


class AuthError(Exception):
    """Raised when a Supabase JWT is missing, invalid, or lacks permissions."""

    def __init__(self, detail: str, status_code: int = 401):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


@lru_cache(maxsize=8)
def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True)


def _get_supabase_settings(request: Request) -> Tuple[str, str, str, Optional[Any]]:
    state = getattr(getattr(request, "app", None), "state", None)
    supabase_url = (
        getattr(state, "supabase_url", None) or Config.SUPABASE_URL or ""
    ).strip().rstrip("/")
    jwt_secret = (
        getattr(state, "supabase_jwt_secret", None) or Config.SUPABASE_JWT_SECRET or ""
    ).strip()
    audience = (
        getattr(state, "supabase_jwt_audience", None)
        or Config.SUPABASE_JWT_AUDIENCE
        or "authenticated"
    ).strip()
    custom_jwks = getattr(state, "supabase_jwks_client", None)
    return supabase_url, jwt_secret, audience, custom_jwks


def extract_bearer_token(request: Request) -> Optional[str]:
    headers = getattr(request, "headers", None)
    if not headers:
        return None
    auth_header = headers.get("authorization") or headers.get("Authorization")
    if not auth_header:
        return None
    parts = auth_header.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise AuthError("Invalid Authorization header format. Expected Bearer token.", 401)
    token = parts[1].strip()
    if not token:
        raise AuthError("Empty Bearer token.", 401)
    return token


def verify_supabase_jwt(token: str, request: Request) -> Dict[str, Any]:
    """Verify a Supabase access token via JWKS (asymmetric) or JWT secret (HS256)."""
    supabase_url, jwt_secret, audience, custom_jwks = _get_supabase_settings(request)

    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise AuthError(f"Invalid access token header: {exc}", 401) from exc

    alg = (header.get("alg") or "").strip()
    if alg in ALLOWED_SYMMETRIC_ALGS:
        if not jwt_secret:
            raise AuthError(
                "Supabase HS256 JWT verification is not configured (missing SUPABASE_JWT_SECRET).",
                401,
            )
        verify_key: Any = jwt_secret
        algorithms = list(ALLOWED_SYMMETRIC_ALGS)
    elif alg in ALLOWED_ASYMMETRIC_ALGS:
        if custom_jwks is not None:
            jwks_client = custom_jwks
        elif supabase_url:
            jwks_url = f"{supabase_url}/auth/v1/.well-known/jwks.json"
            jwks_client = _get_jwks_client(jwks_url)
        else:
            raise AuthError(
                "Supabase JWKS verification is not configured (missing SUPABASE_URL).",
                401,
            )
        try:
            verify_key = jwks_client.get_signing_key_from_jwt(token).key
        except Exception as exc:
            raise AuthError(f"Unable to resolve token signing key: {exc}", 401) from exc
        algorithms = list(ALLOWED_ASYMMETRIC_ALGS)
    else:
        raise AuthError(f"Unsupported JWT signing algorithm: {alg or 'none'}", 401)

    decode_kwargs: Dict[str, Any] = {
        "algorithms": algorithms,
        "audience": audience,
        "options": {"verify_aud": bool(audience), "require": ["sub", "exp"]},
    }
    if supabase_url:
        decode_kwargs["issuer"] = f"{supabase_url}/auth/v1"

    try:
        claims = jwt.decode(token, verify_key, **decode_kwargs)
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("Session expired. Please sign in again.", 401) from exc
    except jwt.PyJWTError as exc:
        raise AuthError(f"Invalid access token: {exc}", 401) from exc

    if not isinstance(claims, dict) or not claims.get("sub"):
        raise AuthError("Invalid access token claims.", 401)
    return claims


def get_app_role(claims: Dict[str, Any]) -> Optional[str]:
    """Read authorization role strictly from app_metadata (never user_metadata)."""
    app_meta = claims.get("app_metadata")
    if not isinstance(app_meta, dict):
        return None
    role = app_meta.get("role")
    if isinstance(role, str) and role.strip():
        return role.strip().lower()
    roles = app_meta.get("roles")
    if isinstance(roles, list):
        lowered = [str(r).strip().lower() for r in roles]
        if "admin" in lowered:
            return "admin"
        if "student" in lowered:
            return "student"
    return None


def get_optional_claims(request: Request) -> Optional[Dict[str, Any]]:
    token = extract_bearer_token(request)
    if not token:
        return None
    return verify_supabase_jwt(token, request)


def require_claims(request: Request) -> Dict[str, Any]:
    token = extract_bearer_token(request)
    if not token:
        raise AuthError("Not authenticated.", 401)
    return verify_supabase_jwt(token, request)


def require_admin_claims(request: Request) -> Dict[str, Any]:
    claims = require_claims(request)
    if get_app_role(claims) != "admin":
        raise AuthError("Admin privileges required.", 403)
    return claims


def is_admin_authenticated(request: Request) -> bool:
    if is_admin_cookie_authenticated(request):
        return True
    try:
        require_admin_claims(request)
        return True
    except AuthError:
        return False


def check_admin_access(request: Request) -> Optional[JSONResponse]:
    """Return a 401/403 JSONResponse if the request is not an authenticated admin, else None."""
    if is_admin_cookie_authenticated(request):
        return None
    try:
        require_admin_claims(request)
        return None
    except AuthError as exc:
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


def resolve_student_from_claims(db: Any, claims: Dict[str, Any]) -> Any:
    """Resolve an active student row from verified Supabase JWT claims."""
    role = get_app_role(claims)
    if role == "admin":
        raise AuthError("Admin accounts cannot access student exam routes.", 403)
    if role is not None and role != "student":
        raise AuthError("Student role required.", 403)

    sub = str(claims.get("sub") or "").strip()
    app_meta = claims.get("app_metadata") if isinstance(claims.get("app_metadata"), dict) else {}
    meta_student_id = str(app_meta.get("student_id") or "").strip().upper()
    email = str(claims.get("email") or "").strip().lower()

    student = None
    if sub:
        student = db.execute(
            "SELECT * FROM students WHERE supabase_user_id = ?", (sub,)
        ).fetchone()

    if student is None and meta_student_id:
        student = db.execute(
            "SELECT * FROM students WHERE student_id = ?", (meta_student_id,)
        ).fetchone()

    if student is None and email:
        student = db.execute(
            "SELECT * FROM students WHERE LOWER(TRIM(email)) = ? ORDER BY id DESC LIMIT 1",
            (email,),
        ).fetchone()

    if student is None:
        raise AuthError(
            "No registered student profile matches this account. Contact the administrator.",
            403,
        )

    if not int(student["is_active"]):
        raise AuthError(
            "Your student account is marked as having left the institute. Contact the administrator.",
            403,
        )

    if sub and not (student["supabase_user_id"] or "").strip():
        db.execute(
            "UPDATE students SET supabase_user_id = ? WHERE student_id = ?",
            (sub, student["student_id"]),
        )
        db.commit()
        student = db.execute(
            "SELECT * FROM students WHERE student_id = ?", (student["student_id"],)
        ).fetchone()

    return student
