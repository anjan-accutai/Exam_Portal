import os
import sys


def _load_dotenv_if_present() -> None:
    """Load key=value pairs from backend/.env into os.environ without overwriting existing vars."""
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    env_path = os.path.join(backend_dir, ".env")
    if not os.path.isfile(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key:
                os.environ.setdefault(key, val)


_load_dotenv_if_present()


def get_app_data_dir() -> str:
    """Return writable data directory (AppData when packaged, backend/ in dev)."""
    if getattr(sys, "frozen", False):
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        data_dir = os.path.join(base, "AccutaiExamPortal")
        os.makedirs(data_dir, exist_ok=True)
        return data_dir
    return os.path.dirname(os.path.abspath(__file__))


def get_frontend_dist_dir() -> str:
    """Return path to built React assets (bundled _MEIPASS in frozen builds, frontend/dist in dev)."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        bundled = os.path.join(meipass, "frontend_dist")
        if os.path.isdir(bundled):
            return bundled
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.abspath(os.path.join(backend_dir, "..", "frontend", "dist"))


class Config:
    APP_DATA_DIR = get_app_data_dir()
    SECRET_KEY = os.environ.get(
        "EXAM_PORTAL_SECRET_KEY", "dev-exam-portal-secret-change-in-prod"
    )
    EXAM_PORTAL_DB_URL = os.environ.get("EXAM_PORTAL_DB_URL", "").strip()
    ALLOW_SQLITE = os.environ.get("EXAM_PORTAL_ALLOW_SQLITE", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    DATABASE_PATH = (
        EXAM_PORTAL_DB_URL
        or os.environ.get("EXAM_PORTAL_DB_PATH", "").strip()
        or (os.path.join(APP_DATA_DIR, "exam_portal.db") if ALLOW_SQLITE else "")
    )
    ADMIN_PASSCODE = os.environ.get("EXAM_PORTAL_ADMIN_PASSCODE", "admin123")
    EXAM_TITLE = os.environ.get("EXAM_PORTAL_TITLE", "General Assessment Exam")
    EXAM_DURATION_SECONDS = 20 * 60  # 20 minutes
    QUESTIONS_PER_EXAM = 10
    MAX_VIOLATIONS = 3
    SHOW_CORRECT_ANSWERS_IN_PDF = False
    SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    SUPABASE_JWT_SECRET = os.environ.get("SUPABASE_JWT_SECRET", "").strip()
    SUPABASE_JWT_AUDIENCE = os.environ.get("SUPABASE_JWT_AUDIENCE", "authenticated").strip() or "authenticated"
