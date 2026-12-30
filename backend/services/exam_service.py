import json
import math
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from config import Config


REASON_LABELS = {
    "manual": "Manual submission",
    "time_up": "Time up",
    "tab_violations": "Tab violations",
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_iso(iso_str: str) -> datetime:
    dt = datetime.fromisoformat(iso_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def format_local_dt(iso_str: Optional[str]) -> str:
    if not iso_str:
        return "-"
    dt = parse_iso(iso_str).astimezone()
    return dt.strftime("%d %b %Y, %I:%M:%S %p")


def format_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    mins, secs = divmod(seconds, 60)
    return f"{mins}m {secs:02d}s"


def get_remaining_seconds(attempt: sqlite3.Row, now: Optional[datetime] = None) -> int:
    if attempt["status"] == "submitted":
        return 0
    now = now or utc_now()
    deadline = parse_iso(attempt["deadline"])
    diff = (deadline - now).total_seconds()
    if diff <= 0:
        return 0
    return int(math.ceil(diff))


def authenticate_student(
    db: sqlite3.Connection, student_id: str, dob: str
) -> Optional[sqlite3.Row]:
    clean_id = student_id.strip().upper()
    clean_dob = dob.strip()
    if not clean_id or not clean_dob:
        return None
    return db.execute(
        "SELECT * FROM students WHERE student_id = ? AND dob = ?",
        (clean_id, clean_dob),
    ).fetchone()


def get_student_by_id(db: sqlite3.Connection, student_id: str) -> Optional[sqlite3.Row]:
    return db.execute(
        "SELECT * FROM students WHERE student_id = ?",
        (student_id.strip().upper(),),
    ).fetchone()


def get_active_attempt_for_student(
    db: sqlite3.Connection, student_id: str
) -> Optional[sqlite3.Row]:
    row = db.execute(
        """
        SELECT * FROM exam_attempts
        WHERE student_id = ? AND status = 'in_progress'
        ORDER BY id DESC
        LIMIT 1
        """,
        (student_id.strip().upper(),),
    ).fetchone()
    if row is None:
        return None
    synced = sync_attempt_expiry(db, row)
    if synced is not None and synced["status"] == "in_progress":
        return synced
    return None


def get_latest_submitted_attempt(
    db: sqlite3.Connection, student_id: str
) -> Optional[sqlite3.Row]:
    return db.execute(
        """
        SELECT * FROM exam_attempts
        WHERE student_id = ? AND status = 'submitted'
        ORDER BY id DESC
        LIMIT 1
        """,
        (student_id.strip().upper(),),
    ).fetchone()


def get_attempt_for_student(
    db: sqlite3.Connection, student_id: str
) -> Optional[sqlite3.Row]:
    """Return active in-progress attempt if present, otherwise latest attempt."""
    active = get_active_attempt_for_student(db, student_id)
    if active is not None:
        return active
    return db.execute(
        """
        SELECT * FROM exam_attempts
        WHERE student_id = ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (student_id.strip().upper(),),
    ).fetchone()


def finalize_attempt(
    db: sqlite3.Connection,
    attempt_id: int,
    reason: str,
    now: Optional[datetime] = None,
) -> sqlite3.Row:
    now = now or utc_now()
    attempt = db.execute(
        "SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)
    ).fetchone()
    if attempt is None:
        raise ValueError("Attempt not found.")
    if attempt["status"] == "submitted":
        return attempt

    deadline = parse_iso(attempt["deadline"])
    if reason == "manual" and now >= deadline:
        reason = "time_up"

    if reason == "time_up":
        end_dt = min(now, deadline)
    else:
        end_dt = now

    score_row = db.execute(
        """
        SELECT COALESCE(SUM(
            CASE
                WHEN selected_option IS NOT NULL
                 AND selected_option = correct_option_snapshot
                THEN 1 ELSE 0
            END
        ), 0) AS score
        FROM answers
        WHERE attempt_id = ?
        """,
        (attempt_id,),
    ).fetchone()
    score = int(score_row["score"])

    db.execute(
        """
        UPDATE exam_attempts
        SET status = 'submitted',
            submission_reason = ?,
            end_time = ?,
            score = ?
        WHERE id = ? AND status = 'in_progress'
        """,
        (reason, end_dt.isoformat(), score, attempt_id),
    )
    # Reset exam_enabled so the student awaits the next Admin-assigned exam
    db.execute(
        "UPDATE students SET exam_enabled = 0 WHERE student_id = ?",
        (attempt["student_id"],),
    )

    attempt_row = db.execute(
        "SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)
    ).fetchone()
    student_row = get_student_by_id(db, attempt["student_id"])
    if attempt_row is not None and student_row is not None:
        result_payload = _build_summary_from_answers(
            db, student_row, attempt_row, include_paper=True
        )
        db.execute(
            "UPDATE exam_attempts SET result_json = ? WHERE id = ?",
            (json.dumps(result_payload), attempt_id),
        )
        db.execute("DELETE FROM answers WHERE attempt_id = ?", (attempt_id,))

    db.commit()

    return db.execute(
        "SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)
    ).fetchone()


def sync_attempt_expiry(
    db: sqlite3.Connection,
    attempt: Optional[sqlite3.Row],
    now: Optional[datetime] = None,
) -> Optional[sqlite3.Row]:
    if attempt is None or attempt["status"] == "submitted":
        return attempt
    now = now or utc_now()
    deadline = parse_iso(attempt["deadline"])
    if now >= deadline:
        return finalize_attempt(db, attempt["id"], "time_up", now=now)
    return attempt


def get_exam_config_for_class(
    db: sqlite3.Connection, class_name: str
) -> Dict[str, Any]:
    clean_class = (class_name or "").strip()
    row = None
    if clean_class:
        row = db.execute(
            "SELECT * FROM exam_configs WHERE LOWER(TRIM(class_name)) = LOWER(?)",
            (clean_class,),
        ).fetchone()
    if row is None:
        return {
            "class_name": clean_class,
            "exam_name": Config.EXAM_TITLE,
            "chapters": [],
            "sub_topics": [],
            "question_count": Config.QUESTIONS_PER_EXAM,
        }
    return {
        "class_name": row["class_name"],
        "exam_name": (row["exam_name"] or Config.EXAM_TITLE).strip() or Config.EXAM_TITLE,
        "chapters": json.loads(row["chapters_json"] or "[]"),
        "sub_topics": json.loads(row["sub_topics_json"] or "[]"),
        "question_count": max(1, int(row["question_count"] or Config.QUESTIONS_PER_EXAM)),
    }


def upsert_exam_config(
    db: sqlite3.Connection,
    class_name: str,
    chapters: List[str],
    sub_topics: List[str],
    question_count: int,
    exam_name: str = "",
) -> Dict[str, Any]:
    clean_class = class_name.strip()
    if not clean_class:
        raise ValueError("Class name is required.")
    if question_count < 1:
        raise ValueError("Number of questions must be at least 1.")

    clean_exam_name = (exam_name or "").strip() or Config.EXAM_TITLE
    clean_chapters = sorted({c.strip() for c in chapters if c and c.strip()})
    clean_subs = sorted({s.strip() for s in sub_topics if s and s.strip()})
    now = utc_now().isoformat()

    existing = db.execute(
        "SELECT id FROM exam_configs WHERE LOWER(TRIM(class_name)) = LOWER(?)",
        (clean_class,),
    ).fetchone()
    if existing:
        db.execute(
            """
            UPDATE exam_configs
            SET class_name = ?, exam_name = ?, chapters_json = ?, sub_topics_json = ?,
                question_count = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                clean_class,
                clean_exam_name,
                json.dumps(clean_chapters),
                json.dumps(clean_subs),
                int(question_count),
                now,
                existing["id"],
            ),
        )
    else:
        db.execute(
            """
            INSERT INTO exam_configs (
                class_name, exam_name, chapters_json, sub_topics_json, question_count, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                clean_class,
                clean_exam_name,
                json.dumps(clean_chapters),
                json.dumps(clean_subs),
                int(question_count),
                now,
            ),
        )
    db.commit()
    return get_exam_config_for_class(db, clean_class)


def get_matching_question_pool(
    db: sqlite3.Connection,
    class_name: str,
    chapters: Optional[List[str]] = None,
    sub_topics: Optional[List[str]] = None,
    board: Optional[str] = None,
) -> List[sqlite3.Row]:
    clean_class = (class_name or "").strip()
    if not clean_class:
        return []

    sql = """
        SELECT * FROM questions
        WHERE is_active = 1
          AND LOWER(TRIM(class_name)) = LOWER(?)
    """
    params: List[Any] = [clean_class]

    if board is not None:
        clean_board = board.strip().upper()
        if not clean_board:
            return []
        sql += " AND UPPER(TRIM(board)) = ?"
        params.append(clean_board)

    clean_chapters = [c.strip().lower() for c in (chapters or []) if c and c.strip()]
    if clean_chapters:
        placeholders = ",".join("?" for _ in clean_chapters)
        sql += f" AND LOWER(TRIM(chapter)) IN ({placeholders})"
        params.extend(clean_chapters)

    clean_subs = [s.strip().lower() for s in (sub_topics or []) if s and s.strip()]
    if clean_subs:
        placeholders = ",".join("?" for _ in clean_subs)
        sql += f" AND LOWER(TRIM(sub_topic)) IN ({placeholders})"
        params.extend(clean_subs)

    sql += " ORDER BY id ASC"
    return list(db.execute(sql, params).fetchall())


def start_exam_attempt(
    db: sqlite3.Connection,
    student_id: str,
    now: Optional[datetime] = None,
) -> sqlite3.Row:
    clean_id = student_id.strip().upper()
    active_existing = get_active_attempt_for_student(db, clean_id)
    if active_existing is not None:
        return active_existing

    student = get_student_by_id(db, clean_id)
    if student is None:
        raise ValueError("Student not found.")

    if not int(student["exam_enabled"]):
        raise ValueError("You currently have no exam assigned.")

    student_class = (student["class_name"] or "").strip()
    if not student_class:
        raise ValueError("Student has no class assigned.")

    student_board = (student["board"] or "").strip().upper()
    if student_board not in ("ICSE", "CBSE"):
        raise ValueError("Student must have a valid board (ICSE or CBSE) assigned.")

    cfg = get_exam_config_for_class(db, student_class)
    needed = cfg["question_count"]
    pool = get_matching_question_pool(
        db, student_class, cfg["chapters"], cfg["sub_topics"], board=student_board
    )

    if len(pool) < needed:
        raise ValueError(
            f"Not enough active {student_board} questions for {student_class} matching the configured "
            f"chapters/sub-topics (found {len(pool)}, need {needed})."
        )

    questions = random.sample(pool, needed)
    random.shuffle(questions)

    now = now or utc_now()
    deadline = now + timedelta(seconds=Config.EXAM_DURATION_SECONDS)

    try:
        db.execute("BEGIN IMMEDIATE;")
        recheck = db.execute(
            "SELECT * FROM exam_attempts WHERE student_id = ? AND status = 'in_progress' ORDER BY id DESC LIMIT 1",
            (clean_id,),
        ).fetchone()
        if recheck is not None:
            db.rollback()
            synced = sync_attempt_expiry(db, recheck, now=now)
            if synced is not None and synced["status"] == "in_progress":
                return synced
            db.execute("BEGIN IMMEDIATE;")

        next_num_row = db.execute(
            "SELECT COALESCE(MAX(attempt_number), 0) + 1 FROM exam_attempts WHERE student_id = ?",
            (clean_id,),
        ).fetchone()
        attempt_number = int(next_num_row[0])

        cursor = db.execute(
            """
            INSERT INTO exam_attempts (
                student_id, exam_name, attempt_number, start_time, deadline, status,
                total_questions, violation_count, guidelines_accepted_at
            )
            VALUES (?, ?, ?, ?, ?, 'in_progress', ?, 0, ?)
            """,
            (
                clean_id,
                cfg["exam_name"],
                attempt_number,
                now.isoformat(),
                deadline.isoformat(),
                len(questions),
                now.isoformat(),
            ),
        )
        attempt_id = cursor.lastrowid

        db.executemany(
            """
            INSERT INTO answers (
                attempt_id, question_id, question_order,
                question_text_snapshot, option_a_snapshot, option_b_snapshot,
                option_c_snapshot, option_d_snapshot, correct_option_snapshot,
                selected_option, is_correct, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, 0, NULL)
            """,
            [
                (
                    attempt_id,
                    q["id"],
                    idx,
                    q["question_text"],
                    q["option_a"],
                    q["option_b"],
                    q["option_c"],
                    q["option_d"],
                    q["correct_option"],
                )
                for idx, q in enumerate(questions, start=1)
            ],
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return db.execute(
        "SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)
    ).fetchone()


def get_attempt_questions(db: sqlite3.Connection, attempt_id: int) -> List[sqlite3.Row]:
    return db.execute(
        """
        SELECT * FROM answers
        WHERE attempt_id = ?
        ORDER BY question_order ASC, id ASC
        """,
        (attempt_id,),
    ).fetchall()


def save_answer(
    db: sqlite3.Connection,
    attempt_id: int,
    question_id: int,
    selected_option: str,
    now: Optional[datetime] = None,
) -> Tuple[bool, sqlite3.Row, str]:
    now = now or utc_now()
    option = selected_option.strip().upper()
    if option not in ("A", "B", "C", "D"):
        raise ValueError("Invalid option. Must be A, B, C, or D.")

    attempt = db.execute(
        "SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)
    ).fetchone()
    if attempt is None:
        raise ValueError("Attempt not found.")

    attempt = sync_attempt_expiry(db, attempt, now=now)
    if attempt["status"] == "submitted":
        return False, attempt, "Exam time expired or exam already submitted."

    ans_row = db.execute(
        "SELECT * FROM answers WHERE attempt_id = ? AND question_id = ?",
        (attempt_id, question_id),
    ).fetchone()
    if ans_row is None:
        raise ValueError("Question does not belong to this exam attempt.")

    is_correct = 1 if option == ans_row["correct_option_snapshot"] else 0
    db.execute(
        """
        UPDATE answers
        SET selected_option = ?, is_correct = ?, updated_at = ?
        WHERE attempt_id = ? AND question_id = ?
        """,
        (option, is_correct, now.isoformat(), attempt_id, question_id),
    )
    db.commit()
    return True, attempt, "Saved"


def record_tab_violation(
    db: sqlite3.Connection,
    attempt_id: int,
    event_type: str = "tab_switch",
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    now = now or utc_now()
    attempt = db.execute(
        "SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)
    ).fetchone()
    if attempt is None:
        raise ValueError("Attempt not found.")

    attempt = sync_attempt_expiry(db, attempt, now=now)
    if attempt["status"] == "submitted":
        return {
            "already_submitted": True,
            "auto_submitted": False,
            "violation_count": attempt["violation_count"],
            "attempt": attempt,
        }

    clean_event = (event_type or "tab_switch")[:50]
    db.execute("BEGIN IMMEDIATE;")
    try:
        latest = db.execute(
            "SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)
        ).fetchone()
        if latest["status"] == "submitted":
            db.rollback()
            return {
                "already_submitted": True,
                "auto_submitted": False,
                "violation_count": latest["violation_count"],
                "attempt": latest,
            }

        db.execute(
            """
            INSERT INTO tab_violations (attempt_id, student_id, event_type, violated_at)
            VALUES (?, ?, ?, ?)
            """,
            (attempt_id, latest["student_id"], clean_event, now.isoformat()),
        )
        new_count = int(latest["violation_count"]) + 1
        db.execute(
            "UPDATE exam_attempts SET violation_count = ? WHERE id = ?",
            (new_count, attempt_id),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    if new_count >= Config.MAX_VIOLATIONS:
        finalized = finalize_attempt(db, attempt_id, "tab_violations", now=now)
        return {
            "already_submitted": False,
            "auto_submitted": True,
            "violation_count": new_count,
            "attempt": finalized,
        }

    updated = db.execute(
        "SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)
    ).fetchone()
    return {
        "already_submitted": False,
        "auto_submitted": False,
        "violation_count": new_count,
        "attempt": updated,
    }


def _option_text_for(ans_row: sqlite3.Row, option_letter: Optional[str]) -> str:
    if not option_letter:
        return "Skipped"
    mapping = {
        "A": ans_row["option_a_snapshot"],
        "B": ans_row["option_b_snapshot"],
        "C": ans_row["option_c_snapshot"],
        "D": ans_row["option_d_snapshot"],
    }
    text = mapping.get(option_letter, "")
    return f"{option_letter}. {text}"


def _build_summary_from_answers(
    db: sqlite3.Connection,
    student: sqlite3.Row,
    attempt: sqlite3.Row,
    include_paper: bool = False,
) -> Dict[str, Any]:
    answers = get_attempt_questions(db, attempt["id"])
    start_dt = parse_iso(attempt["start_time"])
    end_dt = parse_iso(attempt["end_time"]) if attempt["end_time"] else start_dt
    time_taken_sec = max(0, int((end_dt - start_dt).total_seconds()))

    total_q = int(attempt["total_questions"] or len(answers) or 10)
    score = int(attempt["score"] or 0)
    percentage = round((score / total_q) * 100, 1) if total_q > 0 else 0.0
    percentage_str = f"{int(percentage)}%" if percentage.is_integer() else f"{percentage}%"

    question_rows = []
    correct_count = 0
    wrong_count = 0
    skipped_count = 0

    for a in answers:
        sel = a["selected_option"]
        if sel is None:
            outcome = "Skipped"
            skipped_count += 1
        elif sel == a["correct_option_snapshot"]:
            outcome = "Correct"
            correct_count += 1
        else:
            outcome = "Wrong"
            wrong_count += 1

        q_item: Dict[str, Any] = {
            "question_order": a["question_order"],
            "question_text": a["question_text_snapshot"],
            "selected_option": sel,
            "selected_answer_display": _option_text_for(a, sel),
            "outcome": outcome,
        }
        if include_paper:
            corr = a["correct_option_snapshot"]
            q_item.update(
                {
                    "option_a": a["option_a_snapshot"],
                    "option_b": a["option_b_snapshot"],
                    "option_c": a["option_c_snapshot"],
                    "option_d": a["option_d_snapshot"],
                    "correct_option": corr,
                    "correct_answer_display": _option_text_for(a, corr),
                }
            )
        question_rows.append(q_item)

    reason = attempt["submission_reason"] or "manual"
    return {
        "student_id": student["student_id"],
        "student_name": student["name"],
        "email": student["email"],
        "phone": student["phone"],
        "class_name": student["class_name"],
        "board": student["board"],
        "attempt_id": attempt["id"],
        "attempt_number": int(attempt["attempt_number"] or 1),
        "exam_name": attempt["exam_name"] or Config.EXAM_TITLE,
        "status": attempt["status"],
        "score": score,
        "total_questions": total_q,
        "percentage": percentage,
        "percentage_display": percentage_str,
        "start_time": attempt["start_time"],
        "end_time": attempt["end_time"],
        "start_time_display": format_local_dt(attempt["start_time"]),
        "end_time_display": format_local_dt(attempt["end_time"]),
        "time_taken_seconds": time_taken_sec,
        "time_taken_display": format_duration(time_taken_sec),
        "submission_reason": reason,
        "submission_reason_label": REASON_LABELS.get(reason, reason),
        "violation_count": int(attempt["violation_count"]),
        "correct_count": correct_count,
        "wrong_count": wrong_count,
        "skipped_count": skipped_count,
        "questions": question_rows,
    }


def backfill_submitted_results_json(db: Any) -> int:
    """Persist canonical JSON results and prune per-question answer rows for any legacy submitted attempts."""
    rows = db.execute(
        """
        SELECT * FROM exam_attempts
        WHERE status = 'submitted'
          AND (result_json IS NULL OR NULLIF(CAST(result_json AS TEXT), '') IS NULL)
        """
    ).fetchall()
    updated = 0
    for attempt in rows:
        student = get_student_by_id(db, attempt["student_id"])
        if student is None:
            continue
        summary = _build_summary_from_answers(db, student, attempt, include_paper=True)
        db.execute(
            "UPDATE exam_attempts SET result_json = ? WHERE id = ?",
            (json.dumps(summary), attempt["id"]),
        )
        db.execute("DELETE FROM answers WHERE attempt_id = ?", (attempt["id"],))
        updated += 1
    return updated


def _build_summary_from_rows(
    db: sqlite3.Connection,
    student: sqlite3.Row,
    attempt: sqlite3.Row,
    include_paper: bool = False,
) -> Dict[str, Any]:
    raw_json = attempt["result_json"] if "result_json" in attempt.keys() else None
    if raw_json:
        stored = json.loads(raw_json) if isinstance(raw_json, str) else dict(raw_json)
        stored["student_name"] = student["name"]
        stored["email"] = student["email"]
        stored["phone"] = student["phone"]
        stored["class_name"] = student["class_name"]
        stored["board"] = student["board"]
        start_iso = stored.get("start_time") or attempt["start_time"]
        end_iso = stored.get("end_time") or attempt["end_time"]
        stored.setdefault("start_time", start_iso)
        stored.setdefault("end_time", end_iso)
        stored.setdefault(
            "start_time_display", format_local_dt(start_iso) if start_iso else "-"
        )
        stored.setdefault(
            "end_time_display", format_local_dt(end_iso) if end_iso else "-"
        )
        if "time_taken_display" not in stored:
            sec = stored.get("time_taken_seconds")
            if sec is None and start_iso and end_iso:
                sec = max(0, int((parse_iso(end_iso) - parse_iso(start_iso)).total_seconds()))
                stored["time_taken_seconds"] = sec
            stored["time_taken_display"] = format_duration(int(sec or 0))
        if not include_paper:
            stored["questions"] = [
                {
                    "question_order": q.get("question_order"),
                    "question_text": q.get("question_text"),
                    "selected_option": q.get("selected_option"),
                    "selected_answer_display": q.get("selected_answer_display"),
                    "outcome": q.get("outcome"),
                }
                for q in stored.get("questions", [])
            ]
        return stored
    return _build_summary_from_answers(db, student, attempt, include_paper=include_paper)


def build_result_summary(
    db: sqlite3.Connection, student_id: str, attempt_id: Optional[int] = None
) -> Optional[Dict[str, Any]]:
    student = get_student_by_id(db, student_id)
    if student is None:
        return None
    if attempt_id is not None:
        attempt = db.execute(
            "SELECT * FROM exam_attempts WHERE id = ? AND student_id = ?",
            (attempt_id, student["student_id"]),
        ).fetchone()
    else:
        attempt = get_latest_submitted_attempt(db, student["student_id"])
    if attempt is None:
        return None

    attempt = sync_attempt_expiry(db, attempt)
    if attempt["status"] != "submitted":
        return None
    return _build_summary_from_rows(db, student, attempt)


def build_result_summary_by_attempt_id(
    db: sqlite3.Connection, attempt_id: int, include_paper: bool = True
) -> Optional[Dict[str, Any]]:
    attempt = db.execute(
        "SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)
    ).fetchone()
    if attempt is None:
        return None
    attempt = sync_attempt_expiry(db, attempt)
    if attempt["status"] != "submitted":
        return None
    student = get_student_by_id(db, attempt["student_id"])
    if student is None:
        return None
    return _build_summary_from_rows(db, student, attempt, include_paper=include_paper)


def build_student_exam_history(
    db: sqlite3.Connection, student_id: str
) -> Optional[Dict[str, Any]]:
    """Return full profile, all past/active attempts with full exam papers, and violations."""
    student = get_student_by_id(db, student_id)
    if student is None:
        return None

    attempt_rows = db.execute(
        """
        SELECT * FROM exam_attempts
        WHERE student_id = ?
        ORDER BY id DESC
        """,
        (student["student_id"],),
    ).fetchall()

    attempts: List[Dict[str, Any]] = []
    submitted_percentages: List[float] = []
    submitted_scores: List[int] = []
    best_attempt: Optional[Dict[str, Any]] = None
    in_progress_count = 0
    total_violations = 0

    for raw_attempt in attempt_rows:
        attempt = sync_attempt_expiry(db, raw_attempt)
        total_violations += int(attempt["violation_count"] or 0)
        if attempt["status"] == "submitted":
            summary = _build_summary_from_rows(db, student, attempt, include_paper=True)
            attempts.append(summary)
            submitted_scores.append(int(summary["score"]))
            submitted_percentages.append(float(summary["percentage"]))
            if best_attempt is None or summary["percentage"] > best_attempt["percentage"]:
                best_attempt = summary
        else:
            in_progress_count += 1
            answers = get_attempt_questions(db, attempt["id"])
            q_rows = [
                {
                    "question_order": a["question_order"],
                    "question_text": a["question_text_snapshot"],
                    "option_a": a["option_a_snapshot"],
                    "option_b": a["option_b_snapshot"],
                    "option_c": a["option_c_snapshot"],
                    "option_d": a["option_d_snapshot"],
                    "selected_option": a["selected_option"],
                    "selected_answer_display": _option_text_for(a, a["selected_option"]),
                    "correct_option": a["correct_option_snapshot"],
                    "correct_answer_display": _option_text_for(a, a["correct_option_snapshot"]),
                    "outcome": "In Progress",
                }
                for a in answers
            ]
            attempts.append(
                {
                    "student_id": student["student_id"],
                    "student_name": student["name"],
                    "email": student["email"],
                    "phone": student["phone"],
                    "class_name": student["class_name"],
                    "board": student["board"],
                    "attempt_id": attempt["id"],
                    "attempt_number": int(attempt["attempt_number"] or 1),
                    "exam_name": attempt["exam_name"] or Config.EXAM_TITLE,
                    "status": "in_progress",
                    "score": None,
                    "total_questions": int(attempt["total_questions"] or len(answers) or 10),
                    "percentage": None,
                    "percentage_display": "-",
                    "start_time_display": format_local_dt(attempt["start_time"]),
                    "end_time_display": "-",
                    "time_taken_display": "-",
                    "submission_reason_label": "In Progress",
                    "violation_count": int(attempt["violation_count"] or 0),
                    "correct_count": 0,
                    "wrong_count": 0,
                    "skipped_count": 0,
                    "questions": q_rows,
                }
            )

    viol_rows = db.execute(
        """
        SELECT v.id, v.attempt_id, a.exam_name, v.event_type, v.violated_at
        FROM tab_violations v
        LEFT JOIN exam_attempts a ON a.id = v.attempt_id
        WHERE v.student_id = ?
        ORDER BY v.violated_at DESC
        """,
        (student["student_id"],),
    ).fetchall()
    violations = [
        {
            "id": v["id"],
            "attempt_id": v["attempt_id"],
            "exam_name": v["exam_name"] or Config.EXAM_TITLE,
            "event_type": v["event_type"],
            "violated_at": format_local_dt(v["violated_at"]),
        }
        for v in viol_rows
    ]

    submitted_count = len(submitted_scores)
    avg_score = round(sum(submitted_scores) / submitted_count, 1) if submitted_count else 0.0
    avg_pct = (
        round(sum(submitted_percentages) / submitted_count, 1) if submitted_count else 0.0
    )
    avg_pct_display = (
        f"{int(avg_pct)}%" if float(avg_pct).is_integer() else f"{avg_pct}%"
    ) if submitted_count else "-"
    best_score_display = (
        f"{best_attempt['score']} / {best_attempt['total_questions']} ({best_attempt['percentage_display']})"
        if best_attempt is not None
        else "-"
    )

    return {
        "student": {
            "student_id": student["student_id"],
            "name": student["name"],
            "email": student["email"],
            "phone": student["phone"],
            "dob": student["dob"],
            "class_name": student["class_name"],
            "board": student["board"],
            "is_active": bool(student["is_active"]),
            "exam_enabled": bool(student["exam_enabled"]),
        },
        "summary": {
            "total_attempts": len(attempts),
            "submitted_count": submitted_count,
            "in_progress_count": in_progress_count,
            "avg_score": avg_score,
            "avg_percentage_display": avg_pct_display,
            "best_score_display": best_score_display,
            "total_violations": total_violations,
        },
        "attempts": attempts,
        "violations": violations,
    }


def get_submitted_attempts_for_student(
    db: sqlite3.Connection, student_id: str
) -> List[Dict[str, Any]]:
    rows = db.execute(
        """
        SELECT * FROM exam_attempts
        WHERE student_id = ? AND status = 'submitted'
        ORDER BY id DESC
        """,
        (student_id.strip().upper(),),
    ).fetchall()
    items = []
    for a in rows:
        start_dt = parse_iso(a["start_time"])
        end_dt = parse_iso(a["end_time"]) if a["end_time"] else start_dt
        sec = max(0, int((end_dt - start_dt).total_seconds()))
        total_q = int(a["total_questions"] or 10)
        score = int(a["score"] or 0)
        pct = round((score / total_q) * 100, 1) if total_q else 0.0
        pct_str = f"{int(pct)}%" if pct.is_integer() else f"{pct}%"
        reason = a["submission_reason"] or "manual"
        items.append(
            {
                "attempt_id": a["id"],
                "attempt_number": int(a["attempt_number"] or 1),
                "exam_name": a["exam_name"] or Config.EXAM_TITLE,
                "score": score,
                "total_questions": total_q,
                "percentage_display": pct_str,
                "start_time_display": format_local_dt(a["start_time"]),
                "end_time_display": format_local_dt(a["end_time"]),
                "time_taken_display": format_duration(sec),
                "submission_reason_label": REASON_LABELS.get(reason, reason),
                "violation_count": int(a["violation_count"]),
            }
        )
    return items
