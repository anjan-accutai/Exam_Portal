import sqlite3
from typing import Iterator
from fastapi import Request


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    dob TEXT NOT NULL,
    class_name TEXT NOT NULL DEFAULT '',
    board TEXT NOT NULL DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    exam_enabled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question_text TEXT NOT NULL,
    option_a TEXT NOT NULL,
    option_b TEXT NOT NULL,
    option_c TEXT NOT NULL,
    option_d TEXT NOT NULL,
    correct_option TEXT NOT NULL CHECK(correct_option IN ('A', 'B', 'C', 'D')),
    class_name TEXT NOT NULL DEFAULT 'Class 5',
    chapter TEXT NOT NULL DEFAULT '',
    sub_topic TEXT NOT NULL DEFAULT '',
    display_order INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS exam_configs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    class_name TEXT NOT NULL UNIQUE,
    exam_name TEXT NOT NULL DEFAULT 'Assessment Exam',
    chapters_json TEXT NOT NULL DEFAULT '[]',
    sub_topics_json TEXT NOT NULL DEFAULT '[]',
    question_count INTEGER NOT NULL DEFAULT 10,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS exam_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    exam_name TEXT NOT NULL DEFAULT 'Assessment Exam',
    attempt_number INTEGER NOT NULL DEFAULT 1,
    start_time TEXT NOT NULL,
    deadline TEXT NOT NULL,
    end_time TEXT,
    status TEXT NOT NULL DEFAULT 'in_progress' CHECK(status IN ('in_progress', 'submitted')),
    submission_reason TEXT CHECK(submission_reason IN ('manual', 'time_up', 'tab_violations')),
    score INTEGER,
    total_questions INTEGER NOT NULL DEFAULT 10,
    violation_count INTEGER NOT NULL DEFAULT 0,
    guidelines_accepted_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_exam_attempts_student
    ON exam_attempts(student_id, id DESC);

CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id INTEGER NOT NULL REFERENCES exam_attempts(id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE RESTRICT,
    question_order INTEGER NOT NULL,
    question_text_snapshot TEXT NOT NULL,
    option_a_snapshot TEXT NOT NULL,
    option_b_snapshot TEXT NOT NULL,
    option_c_snapshot TEXT NOT NULL,
    option_d_snapshot TEXT NOT NULL,
    correct_option_snapshot TEXT NOT NULL CHECK(correct_option_snapshot IN ('A', 'B', 'C', 'D')),
    selected_option TEXT CHECK(selected_option IN ('A', 'B', 'C', 'D')),
    is_correct INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT,
    UNIQUE(attempt_id, question_id)
);

CREATE TABLE IF NOT EXISTS tab_violations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id INTEGER NOT NULL REFERENCES exam_attempts(id) ON DELETE CASCADE,
    student_id TEXT NOT NULL,
    event_type TEXT NOT NULL DEFAULT 'tab_switch',
    violated_at TEXT NOT NULL
);
"""


def get_connection(db_path: str) -> sqlite3.Connection:
    """Open a configured SQLite connection."""
    conn = sqlite3.connect(
        db_path,
        detect_types=sqlite3.PARSE_DECLTYPES,
        timeout=10.0,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
    except sqlite3.OperationalError:
        pass
    return conn


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    """FastAPI dependency yielding a per-request SQLite connection."""
    conn = get_connection(request.app.state.db_path)
    try:
        yield conn
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition};")


def _migrate_exam_attempts_multi(conn: sqlite3.Connection) -> None:
    """Drop legacy UNIQUE(student_id) on exam_attempts so students can take multiple exams over time."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'exam_attempts'"
    ).fetchone()
    if row is None or "UNIQUE" not in (row["sql"] or "").upper():
        return

    cols = {r["name"] for r in conn.execute("PRAGMA table_info(exam_attempts)").fetchall()}
    exam_name_expr = "exam_name" if "exam_name" in cols else "'Assessment Exam'"
    attempt_num_expr = "attempt_number" if "attempt_number" in cols else "1"

    conn.execute("PRAGMA foreign_keys = OFF;")
    conn.execute("BEGIN;")
    try:
        conn.execute(
            """
            CREATE TABLE exam_attempts_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
                exam_name TEXT NOT NULL DEFAULT 'Assessment Exam',
                attempt_number INTEGER NOT NULL DEFAULT 1,
                start_time TEXT NOT NULL,
                deadline TEXT NOT NULL,
                end_time TEXT,
                status TEXT NOT NULL DEFAULT 'in_progress' CHECK(status IN ('in_progress', 'submitted')),
                submission_reason TEXT CHECK(submission_reason IN ('manual', 'time_up', 'tab_violations')),
                score INTEGER,
                total_questions INTEGER NOT NULL DEFAULT 10,
                violation_count INTEGER NOT NULL DEFAULT 0,
                guidelines_accepted_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            f"""
            INSERT INTO exam_attempts_new (
                id, student_id, exam_name, attempt_number,
                start_time, deadline, end_time, status, submission_reason,
                score, total_questions, violation_count, guidelines_accepted_at
            )
            SELECT
                id, student_id, {exam_name_expr}, {attempt_num_expr},
                start_time, deadline, end_time, status, submission_reason,
                score, total_questions, violation_count, guidelines_accepted_at
            FROM exam_attempts;
            """
        )
        conn.execute("DROP TABLE exam_attempts;")
        conn.execute("ALTER TABLE exam_attempts_new RENAME TO exam_attempts;")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_exam_attempts_student ON exam_attempts(student_id, id DESC);"
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON;")


def init_db(db_path: str) -> None:
    """Initialize all database tables and apply lightweight migrations."""
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        _ensure_column(conn, "students", "email", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "students", "phone", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "students", "board", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "students", "is_active", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(conn, "students", "exam_enabled", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "questions", "class_name", "TEXT NOT NULL DEFAULT 'Class 5'")
        _ensure_column(conn, "questions", "chapter", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "questions", "sub_topic", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "exam_configs", "exam_name", "TEXT NOT NULL DEFAULT 'Assessment Exam'")
        _migrate_exam_attempts_multi(conn)
        _ensure_column(conn, "exam_attempts", "exam_name", "TEXT NOT NULL DEFAULT 'Assessment Exam'")
        _ensure_column(conn, "exam_attempts", "attempt_number", "INTEGER NOT NULL DEFAULT 1")
        conn.commit()
    finally:
        conn.close()
