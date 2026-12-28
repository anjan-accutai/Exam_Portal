import os
import re
import sqlite3
from typing import Any, Iterable, Iterator, Optional, Sequence
from fastapi import Request

try:
    import psycopg
except ImportError:  # Optional until PostgreSQL mode is used
    psycopg = None


DB_INTEGRITY_ERRORS = (
    (sqlite3.IntegrityError, psycopg.IntegrityError)
    if psycopg is not None
    else (sqlite3.IntegrityError,)
)


def is_postgres_dsn(target: Optional[str]) -> bool:
    if not target:
        return False
    return target.strip().lower().startswith(("postgresql://", "postgres://"))


def translate_sql_for_postgres(sql: str, has_params: bool = False) -> str:
    """Convert SQLite '?' placeholders (outside string literals) to PostgreSQL '%s'."""
    out = []
    in_single_quote = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            if in_single_quote and i + 1 < n and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_single_quote = not in_single_quote
        elif not in_single_quote and ch == "?":
            out.append("%s")
        elif has_params and ch == "%":
            out.append("%%")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


class DualRow:
    """Row wrapper supporting both dict-key access (row['col']) and positional access (row[0])."""

    __slots__ = ("_cols", "_vals", "_map")

    def __init__(self, cols: Sequence[str], vals: Sequence[Any]):
        self._cols = tuple(cols)
        self._vals = tuple(vals)
        self._map = dict(zip(self._cols, self._vals))

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, (int, slice)):
            return self._vals[key]
        return self._map[key]

    def keys(self):
        return list(self._cols)

    def __iter__(self):
        return iter(self._vals)

    def __len__(self) -> int:
        return len(self._vals)


class PostgresCompatCursor:
    """Wraps a psycopg cursor so callers can use sqlite3-compatible APIs."""

    def __init__(self, cur: Any):
        self._cur = cur
        self.lastrowid: Optional[int] = None

    @property
    def rowcount(self) -> int:
        return int(self._cur.rowcount or 0)

    @property
    def description(self):
        return self._cur.description

    def _cols(self):
        desc = self._cur.description
        return [d.name if hasattr(d, "name") else d[0] for d in desc] if desc else []

    def fetchone(self) -> Optional[DualRow]:
        row = self._cur.fetchone()
        if row is None:
            return None
        return DualRow(self._cols(), row)

    def fetchall(self):
        rows = self._cur.fetchall()
        if not rows:
            return []
        cols = self._cols()
        return [DualRow(cols, r) for r in rows]


class PostgresCompatConnection:
    """Wraps a psycopg connection with sqlite3-compatible execute/executemany/commit/rollback."""

    is_postgres = True

    def __init__(self, raw_conn: Any):
        self._conn = raw_conn

    def _maybe_append_returning_id(self, sql: str) -> tuple[str, bool]:
        stripped = sql.strip().rstrip(";")
        if (
            re.match(r"^INSERT\s+INTO\s+(exam_attempts|questions|students|tab_violations)\b", stripped, re.IGNORECASE)
            and not re.search(r"\bRETURNING\b", stripped, re.IGNORECASE)
        ):
            return f"{stripped} RETURNING id", True
        return sql, False

    def execute(self, sql: str, params: Optional[Sequence[Any]] = None) -> PostgresCompatCursor:
        cmd_upper = sql.strip().rstrip(";").upper()
        if cmd_upper in ("BEGIN", "BEGIN IMMEDIATE"):
            # psycopg starts a transaction automatically on first statement when autocommit=False
            cur = self._conn.cursor()
            if psycopg is not None and self._conn.info.transaction_status == psycopg.pq.TransactionStatus.IDLE:
                cur.execute("BEGIN")
            return PostgresCompatCursor(cur)

        has_params = params is not None
        sql_pg = translate_sql_for_postgres(sql, has_params=has_params)
        sql_pg, added_returning = self._maybe_append_returning_id(sql_pg)
        cur = self._conn.cursor()
        if has_params:
            cur.execute(sql_pg, tuple(params))
        else:
            cur.execute(sql_pg)
        compat = PostgresCompatCursor(cur)
        if added_returning:
            row = cur.fetchone()
            compat.lastrowid = int(row[0]) if row is not None else None
        return compat

    def executemany(self, sql: str, seq_of_params: Iterable[Sequence[Any]]) -> PostgresCompatCursor:
        params_list = [tuple(p) for p in seq_of_params]
        sql_pg = translate_sql_for_postgres(sql, has_params=True)
        cur = self._conn.cursor()
        if params_list:
            cur.executemany(sql_pg, params_list)
        return PostgresCompatCursor(cur)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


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
    supabase_user_id TEXT,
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
    board TEXT NOT NULL DEFAULT '',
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
    guidelines_accepted_at TEXT NOT NULL,
    result_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_exam_attempts_student
    ON exam_attempts(student_id, id DESC);

CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id INTEGER NOT NULL REFERENCES exam_attempts(id) ON DELETE CASCADE,
    question_id INTEGER REFERENCES questions(id) ON DELETE SET NULL,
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


POSTGRES_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS students (
        id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        student_id TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        email TEXT NOT NULL DEFAULT '',
        phone TEXT NOT NULL DEFAULT '',
        dob TEXT NOT NULL,
        class_name TEXT NOT NULL DEFAULT '',
        board TEXT NOT NULL DEFAULT '',
        is_active INTEGER NOT NULL DEFAULT 1,
        exam_enabled INTEGER NOT NULL DEFAULT 0,
        supabase_user_id TEXT,
        created_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS questions (
        id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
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
    """,
    """
    CREATE TABLE IF NOT EXISTS exam_configs (
        id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        class_name TEXT NOT NULL UNIQUE,
        exam_name TEXT NOT NULL DEFAULT 'Assessment Exam',
        chapters_json TEXT NOT NULL DEFAULT '[]',
        sub_topics_json TEXT NOT NULL DEFAULT '[]',
        question_count INTEGER NOT NULL DEFAULT 10,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS exam_attempts (
        id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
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
        guidelines_accepted_at TEXT NOT NULL,
        result_json JSONB
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_exam_attempts_student ON exam_attempts(student_id, id DESC);",
    "CREATE INDEX IF NOT EXISTS idx_questions_active_class ON questions(is_active, class_name);",
    """
    CREATE TABLE IF NOT EXISTS answers (
        id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        attempt_id INTEGER NOT NULL REFERENCES exam_attempts(id) ON DELETE CASCADE,
        question_id INTEGER REFERENCES questions(id) ON DELETE SET NULL,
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
    """,
    """
    CREATE TABLE IF NOT EXISTS tab_violations (
        id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        attempt_id INTEGER NOT NULL REFERENCES exam_attempts(id) ON DELETE CASCADE,
        student_id TEXT NOT NULL,
        event_type TEXT NOT NULL DEFAULT 'tab_switch',
        violated_at TEXT NOT NULL
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_tab_violations_student ON tab_violations(student_id, violated_at DESC);",
]


def get_connection(db_path: str) -> Any:
    """Open a configured SQLite or PostgreSQL connection."""
    if is_postgres_dsn(db_path):
        if psycopg is None:
            raise RuntimeError(
                "PostgreSQL support requires psycopg. Install with: pip install psycopg[binary]"
            )
        raw_conn = psycopg.connect(db_path, connect_timeout=5)
        return PostgresCompatConnection(raw_conn)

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


def get_db(request: Request) -> Iterator[Any]:
    """FastAPI dependency yielding a per-request database connection."""
    conn = get_connection(request.app.state.db_path)
    try:
        yield conn
    finally:
        conn.close()


def _ensure_column(conn: Any, table: str, column: str, definition: str) -> None:
    if getattr(conn, "is_postgres", False):
        row = conn.execute(
            """
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = current_schema() AND table_name = ? AND column_name = ?
            """,
            (table, column),
        ).fetchone()
        if row is None:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition};")
        return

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


def _migrate_answers_fk_set_null(conn: sqlite3.Connection) -> None:
    """Allow deleting questions cleanly while preserving in-progress answer snapshots."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'answers'"
    ).fetchone()
    if row is None:
        return
    ddl = (row["sql"] or "").upper()
    if "ON DELETE SET NULL" in ddl and "QUESTION_ID INTEGER NOT NULL" not in ddl:
        return

    conn.execute("PRAGMA foreign_keys = OFF;")
    conn.execute("BEGIN;")
    try:
        conn.execute(
            """
            CREATE TABLE answers_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                attempt_id INTEGER NOT NULL REFERENCES exam_attempts(id) ON DELETE CASCADE,
                question_id INTEGER REFERENCES questions(id) ON DELETE SET NULL,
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
            """
        )
        conn.execute(
            """
            INSERT INTO answers_new (
                id, attempt_id, question_id, question_order,
                question_text_snapshot, option_a_snapshot, option_b_snapshot,
                option_c_snapshot, option_d_snapshot, correct_option_snapshot,
                selected_option, is_correct, updated_at
            )
            SELECT
                id, attempt_id, question_id, question_order,
                question_text_snapshot, option_a_snapshot, option_b_snapshot,
                option_c_snapshot, option_d_snapshot, correct_option_snapshot,
                selected_option, is_correct, updated_at
            FROM answers;
            """
        )
        conn.execute("DROP TABLE answers;")
        conn.execute("ALTER TABLE answers_new RENAME TO answers;")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON;")


def _migrate_postgres_answers_fk_set_null(conn: Any) -> None:
    """Relax answers.question_id FK in Postgres to ON DELETE SET NULL."""
    conn.execute("ALTER TABLE answers ALTER COLUMN question_id DROP NOT NULL;")
    fk_row = conn.execute(
        """
        SELECT tc.constraint_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON tc.constraint_name = kcu.constraint_name
         AND tc.table_schema = kcu.table_schema
        WHERE tc.table_schema = current_schema()
          AND tc.table_name = 'answers'
          AND tc.constraint_type = 'FOREIGN KEY'
          AND kcu.column_name = 'question_id'
        """
    ).fetchone()
    if fk_row is not None:
        cname = fk_row["constraint_name"]
        conn.execute(f"ALTER TABLE answers DROP CONSTRAINT IF EXISTS {cname};")
    conn.execute(
        """
        ALTER TABLE answers
        ADD CONSTRAINT answers_question_id_fkey
        FOREIGN KEY (question_id) REFERENCES questions(id) ON DELETE SET NULL;
        """
    )


def reset_questions_sequence_if_empty(conn: Any) -> None:
    """Reset the auto-increment sequence on questions when the table is completely empty."""
    if conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0] != 0:
        return
    if getattr(conn, "is_postgres", False):
        conn.execute("SELECT setval(pg_get_serial_sequence('questions', 'id'), 1, false)")
    else:
        conn.execute("DELETE FROM sqlite_sequence WHERE name = 'questions'")


def backup_sqlite_db(source_path: str, dest_path: str) -> None:
    """Create a consistent SQLite backup safe even while WAL transactions are active."""
    if not os.path.isfile(source_path):
        raise FileNotFoundError(f"Database file not found: {source_path}")
    src = sqlite3.connect(source_path, timeout=10.0)
    dst = sqlite3.connect(dest_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def restore_sqlite_db(backup_path: str, target_path: str) -> None:
    """Validate and restore a SQLite backup file into target_path."""
    if not os.path.isfile(backup_path):
        raise FileNotFoundError(f"Backup file not found: {backup_path}")
    check_conn = sqlite3.connect(backup_path)
    try:
        tables = {
            r[0]
            for r in check_conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        required = {"students", "questions", "exam_attempts"}
        if not required.issubset(tables):
            raise ValueError("Selected file is not a valid Accutai Exam Portal backup.")
    finally:
        check_conn.close()

    for sidecar in (target_path + "-wal", target_path + "-shm"):
        if os.path.isfile(sidecar):
            os.remove(sidecar)

    src = sqlite3.connect(backup_path)
    dst = sqlite3.connect(target_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    init_db(target_path)


def migrate_sqlite_to_postgres(sqlite_path: str, pg_dsn: str) -> dict:
    """Copy all local SQLite data into a PostgreSQL database without duplicating existing rows."""
    if not is_postgres_dsn(pg_dsn):
        raise ValueError("Invalid PostgreSQL URL.")
    if not os.path.isfile(sqlite_path):
        raise FileNotFoundError(f"Local database not found: {sqlite_path}")

    init_db(pg_dsn)
    src = get_connection(sqlite_path)
    dst = get_connection(pg_dsn)
    counts = {}
    table_specs = [
        (
            "students",
            [
                "id", "student_id", "name", "email", "phone", "dob",
                "class_name", "board", "is_active", "exam_enabled",
                "supabase_user_id", "created_at",
            ],
        ),
        (
            "questions",
            [
                "id", "question_text", "option_a", "option_b", "option_c", "option_d",
                "correct_option", "class_name", "chapter", "sub_topic",
                "display_order", "is_active", "created_at",
            ],
        ),
        (
            "exam_configs",
            [
                "id", "class_name", "exam_name", "chapters_json",
                "sub_topics_json", "question_count", "updated_at",
            ],
        ),
        (
            "exam_attempts",
            [
                "id", "student_id", "exam_name", "attempt_number", "start_time",
                "deadline", "end_time", "status", "submission_reason",
                "score", "total_questions", "violation_count", "guidelines_accepted_at",
                "result_json",
            ],
        ),
        (
            "answers",
            [
                "id", "attempt_id", "question_id", "question_order",
                "question_text_snapshot", "option_a_snapshot", "option_b_snapshot",
                "option_c_snapshot", "option_d_snapshot", "correct_option_snapshot",
                "selected_option", "is_correct", "updated_at",
            ],
        ),
        (
            "tab_violations",
            ["id", "attempt_id", "student_id", "event_type", "violated_at"],
        ),
    ]

    try:
        for table, cols in table_specs:
            rows = src.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall()
            counts[table] = len(rows)
            if not rows:
                continue
            placeholders = ", ".join("?" for _ in cols)
            col_list = ", ".join(cols)
            dst.executemany(
                f"INSERT INTO {table} ({col_list}) VALUES ({placeholders}) ON CONFLICT DO NOTHING",
                [tuple(r[c] for c in cols) for r in rows],
            )

        for table, _cols in table_specs:
            max_id = dst.execute(f"SELECT COALESCE(MAX(id), 0) FROM {table}").fetchone()[0]
            if int(max_id) > 0:
                dst.execute(
                    f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), ?, true)",
                    (int(max_id),),
                )
        dst.commit()
    except Exception:
        dst.rollback()
        raise
    finally:
        src.close()
        dst.close()

    return counts


def init_db(db_path: str) -> None:
    """Initialize all database tables and apply lightweight migrations."""
    conn = get_connection(db_path)
    try:
        if getattr(conn, "is_postgres", False):
            for stmt in POSTGRES_STATEMENTS:
                conn.execute(stmt)
        else:
            conn.executescript(SCHEMA_SQL)
        _ensure_column(conn, "students", "email", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "students", "phone", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "students", "board", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "students", "is_active", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(conn, "students", "exam_enabled", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "students", "supabase_user_id", "TEXT")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_students_supabase_user_id ON students(supabase_user_id)"
        )
        _ensure_column(conn, "questions", "class_name", "TEXT NOT NULL DEFAULT 'Class 5'")
        _ensure_column(conn, "questions", "board", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "questions", "chapter", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "questions", "sub_topic", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "exam_configs", "exam_name", "TEXT NOT NULL DEFAULT 'Assessment Exam'")
        if not getattr(conn, "is_postgres", False):
            _migrate_exam_attempts_multi(conn)
            _migrate_answers_fk_set_null(conn)
        else:
            _migrate_postgres_answers_fk_set_null(conn)
        _ensure_column(conn, "exam_attempts", "exam_name", "TEXT NOT NULL DEFAULT 'Assessment Exam'")
        _ensure_column(conn, "exam_attempts", "attempt_number", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(
            conn,
            "exam_attempts",
            "result_json",
            "JSONB" if getattr(conn, "is_postgres", False) else "TEXT",
        )
        conn.commit()
    finally:
        conn.close()
