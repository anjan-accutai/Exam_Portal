from io import BytesIO
import re
from typing import Any, Dict, List
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation


TEMPLATE_HEADERS = [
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

ALLOWED_BOARDS = ("ICSE", "CBSE")

HEADER_ALIASES = {
    "class": "class_name",
    "classname": "class_name",
    "grade": "class_name",
    "board": "board",
    "boardname": "board",
    "chapter": "chapter",
    "chaptername": "chapter",
    "subtopic": "sub_topic",
    "subtopics": "sub_topic",
    "topic": "sub_topic",
    "question": "question_text",
    "questiontext": "question_text",
    "optiona": "option_a",
    "opta": "option_a",
    "a": "option_a",
    "optionb": "option_b",
    "optb": "option_b",
    "b": "option_b",
    "optionc": "option_c",
    "optc": "option_c",
    "c": "option_c",
    "optiond": "option_d",
    "optd": "option_d",
    "d": "option_d",
    "options": "options_combined",
    "correctanswer": "correct_option",
    "correctoption": "correct_option",
    "answer": "correct_option",
    "correct": "correct_option",
}


def _normalize_header(val: Any) -> str:
    if val is None:
        return ""
    return re.sub(r"[^a-z0-9]", "", str(val).strip().lower())


def _cell_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _normalize_correct_option(raw: str) -> str:
    cleaned = raw.strip().upper()
    if cleaned in ("A", "B", "C", "D"):
        return cleaned
    m = re.match(r"^(?:OPTION\s+)?([ABCD])[\).:\s]*$", cleaned)
    if m:
        return m.group(1)
    return ""


def _split_combined_options(raw: str) -> List[str]:
    parts = [p.strip() for p in re.split(r"[\r\n]+|\s*\|\s*", raw) if p.strip()]
    return [re.sub(r"^[ABCD][\).:\-\s]+", "", p, flags=re.IGNORECASE).strip() for p in parts]


def generate_question_template_xlsx() -> bytes:
    """Create a downloadable Excel template (.xlsx) for uploading questions."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Questions"

    header_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)

    ws.append(TEMPLATE_HEADERS)
    for col_idx in range(1, len(TEMPLATE_HEADERS) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    col_widths = [14, 12, 20, 24, 48, 24, 24, 24, 24, 16]
    for idx, width in enumerate(col_widths, start=1):
        col_letter = openpyxl.utils.get_column_letter(idx)
        ws.column_dimensions[col_letter].width = width

    ws.freeze_panes = "A2"

    board_dv = DataValidation(type="list", formula1='"ICSE,CBSE"', allow_blank=False)
    ws.add_data_validation(board_dv)
    board_dv.add("B2:B2000")

    ans_dv = DataValidation(type="list", formula1='"A,B,C,D"', allow_blank=False)
    ws.add_data_validation(ans_dv)
    ans_dv.add("J2:J2000")

    inst = wb.create_sheet(title="Instructions")
    inst.append(["How to Fill the Questions Sheet"])
    inst["A1"].font = Font(bold=True, size=13, color="1E3A5F")
    inst.append(["1. Enter your questions starting on row 2 of the 'Questions' sheet."])
    inst.append(["2. All 10 columns are required: Class, Board (ICSE or CBSE), Chapter, Sub Topic, Question, Option A, Option B, Option C, Option D, Correct Answer (A, B, C, or D)."])
    inst.append(["3. If any field in a row is blank or Board is not ICSE/CBSE, that row will not be added as a question."])
    inst.append([])
    inst.append(TEMPLATE_HEADERS)
    for col_idx in range(1, len(TEMPLATE_HEADERS) + 1):
        c = inst.cell(row=6, column=col_idx)
        c.fill = header_fill
        c.font = header_font
    inst.append([
        "Class 5",
        "ICSE",
        "Chapter 1: Evolution of Computers",
        "Mechanical Counting Devices",
        "Which of the following is one of the earliest mechanical counting devices?",
        "Microprocessor",
        "Abacus",
        "ENIAC",
        "Vacuum Tube",
        "B",
    ])
    for idx, width in enumerate(col_widths, start=1):
        inst.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = width

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def parse_questions_excel(file_bytes: bytes) -> Dict[str, Any]:
    """Parse and validate questions from an uploaded .xlsx file.

    Rows with any blank required field are not imported as questions.
    """
    try:
        wb = openpyxl.load_workbook(BytesIO(file_bytes), data_only=True)
    except Exception as exc:
        raise ValueError(f"Could not read Excel file: {exc}") from exc

    ws = wb["Questions"] if "Questions" in wb.sheetnames else wb.active
    rows_iter = list(ws.iter_rows(values_only=True))
    if not rows_iter:
        raise ValueError("The uploaded Excel file is empty.")

    raw_headers = rows_iter[0]
    col_map: Dict[str, int] = {}
    for idx, h in enumerate(raw_headers):
        key = HEADER_ALIASES.get(_normalize_header(h))
        if key and key not in col_map:
            col_map[key] = idx

    required_headers = ("class_name", "board", "chapter", "sub_topic", "question_text", "correct_option")
    has_options = all(k in col_map for k in ("option_a", "option_b", "option_c", "option_d")) or (
        "options_combined" in col_map
    )
    if any(k not in col_map for k in required_headers) or not has_options:
        raise ValueError(
            "Missing required columns. Download the Excel template and use columns: "
            "Class, Board, Chapter, Sub Topic, Question, Option A, Option B, Option C, Option D, Correct Answer."
        )

    parsed: List[Dict[str, Any]] = []
    skipped_rows: List[str] = []

    for row_num, row in enumerate(rows_iter[1:], start=2):
        if all(_cell_str(v) == "" for v in row):
            continue

        def get_field(name: str) -> str:
            idx = col_map.get(name)
            return _cell_str(row[idx]) if idx is not None and idx < len(row) else ""

        class_name = get_field("class_name")
        board_raw = get_field("board")
        board = board_raw.strip().upper()
        chapter = get_field("chapter")
        sub_topic = get_field("sub_topic")
        question_text = get_field("question_text")

        opt_a = get_field("option_a")
        opt_b = get_field("option_b")
        opt_c = get_field("option_c")
        opt_d = get_field("option_d")

        if not (opt_a and opt_b and opt_c and opt_d) and "options_combined" in col_map:
            split_opts = _split_combined_options(get_field("options_combined"))
            if len(split_opts) == 4:
                opt_a, opt_b, opt_c, opt_d = split_opts

        correct_raw = get_field("correct_option")
        correct_option = _normalize_correct_option(correct_raw)

        # If ANY field is blank, the row is NOT set as a question
        missing_fields = []
        if not class_name:
            missing_fields.append("Class")
        if not board_raw:
            missing_fields.append("Board")
        elif board not in ALLOWED_BOARDS:
            missing_fields.append("Board must be ICSE or CBSE")
        if not chapter:
            missing_fields.append("Chapter")
        if not sub_topic:
            missing_fields.append("Sub Topic")
        if not question_text:
            missing_fields.append("Question")
        if not (opt_a and opt_b and opt_c and opt_d):
            missing_fields.append("Options A-D")
        if not correct_raw:
            missing_fields.append("Correct Answer")
        elif not correct_option:
            missing_fields.append("Correct Answer must be A, B, C, or D")

        if missing_fields:
            skipped_rows.append(f"Row {row_num} ({', '.join(missing_fields)})")
            continue

        parsed.append(
            {
                "class_name": class_name,
                "board": board,
                "chapter": chapter,
                "sub_topic": sub_topic,
                "question_text": question_text,
                "option_a": opt_a,
                "option_b": opt_b,
                "option_c": opt_c,
                "option_d": opt_d,
                "correct_option": correct_option,
            }
        )

    if not parsed:
        if skipped_rows:
            preview = "; ".join(skipped_rows[:5])
            suffix = f" (and {len(skipped_rows) - 5} more)" if len(skipped_rows) > 5 else ""
            raise ValueError(
                f"No valid questions imported because rows had blank or invalid fields: {preview}{suffix}"
            )
        raise ValueError("No question rows found in the uploaded Excel sheet.")

    return {"questions": parsed, "skipped_rows": skipped_rows}
