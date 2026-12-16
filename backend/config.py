import os


class Config:
    SECRET_KEY = os.environ.get("EXAM_PORTAL_SECRET_KEY", "dev-exam-portal-secret-change-in-prod")
    DATABASE_PATH = os.environ.get(
        "EXAM_PORTAL_DB_PATH",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "exam_portal.db"),
    )
    ADMIN_PASSCODE = os.environ.get("EXAM_PORTAL_ADMIN_PASSCODE", "admin123")
    EXAM_TITLE = os.environ.get("EXAM_PORTAL_TITLE", "General Assessment Exam")
    EXAM_DURATION_SECONDS = 20 * 60  # 20 minutes
    QUESTIONS_PER_EXAM = 10
    MAX_VIOLATIONS = 3
    SHOW_CORRECT_ANSWERS_IN_PDF = False
