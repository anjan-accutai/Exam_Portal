from io import BytesIO
from typing import Any, Dict
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from config import Config
from services.exam_service import format_local_dt, utc_now


def generate_result_pdf(result: Dict[str, Any]) -> bytes:
    """Generate a PDF result report hiding correct answers per policy."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"Exam Result - {result['student_id']}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "PortalTitle",
        parent=styles["Heading1"],
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#1E3A5F"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "PortalSubtitle",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#4B5563"),
        spaceAfter=14,
    )
    section_style = ParagraphStyle(
        "SectionHeader",
        parent=styles["Heading2"],
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#1E3A5F"),
        spaceBefore=8,
        spaceAfter=6,
    )
    cell_style = ParagraphStyle(
        "CellText",
        parent=styles["Normal"],
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#111827"),
    )
    bold_cell_style = ParagraphStyle(
        "BoldCellText",
        parent=cell_style,
        fontName="Helvetica-Bold",
    )

    exam_heading = result.get("exam_name") or Config.EXAM_TITLE
    attempt_num = result.get("attempt_number") or 1
    elements = []
    elements.append(
        Paragraph(
            f"{escape(exam_heading)} (Attempt #{attempt_num}) — Result Report",
            title_style,
        )
    )
    elements.append(
        Paragraph(
            f"Generated on {escape(format_local_dt(utc_now().isoformat()))}",
            subtitle_style,
        )
    )

    student_display = result["student_name"]
    if result.get("class_name"):
        student_display = f"{student_display} ({result['class_name']})"

    summary_data = [
        [
            Paragraph("<b>Student Name</b>", cell_style),
            Paragraph(escape(student_display), cell_style),
            Paragraph("<b>Student ID</b>", cell_style),
            Paragraph(escape(result["student_id"]), cell_style),
        ],
        [
            Paragraph("<b>Score</b>", cell_style),
            Paragraph(f"{result['score']} / {result['total_questions']}", bold_cell_style),
            Paragraph("<b>Percentage</b>", cell_style),
            Paragraph(result["percentage_display"], bold_cell_style),
        ],
        [
            Paragraph("<b>Exam Start Time</b>", cell_style),
            Paragraph(result["start_time_display"], cell_style),
            Paragraph("<b>Exam Finish Time</b>", cell_style),
            Paragraph(result["end_time_display"], cell_style),
        ],
        [
            Paragraph("<b>Time Taken</b>", cell_style),
            Paragraph(result["time_taken_display"], cell_style),
            Paragraph("<b>How Exam Ended</b>", cell_style),
            Paragraph(result["submission_reason_label"], cell_style),
        ],
        [
            Paragraph("<b>Tab Violations</b>", cell_style),
            Paragraph(str(result["violation_count"]), cell_style),
            Paragraph("<b>Summary</b>", cell_style),
            Paragraph(
                f"Correct: {result['correct_count']} | Wrong: {result['wrong_count']} | Skipped: {result['skipped_count']}",
                cell_style,
            ),
        ],
    ]

    summary_table = Table(summary_data, colWidths=[35 * mm, 55 * mm, 35 * mm, 53 * mm])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F3F6FA")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F3F6FA")),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    elements.append(summary_table)
    elements.append(Spacer(1, 10))
    elements.append(Paragraph("Question-by-Question Breakdown", section_style))

    outcome_colors = {
        "Correct": "#15803D",
        "Wrong": "#B91C1C",
        "Skipped": "#B45309",
    }

    q_rows = [
        [
            Paragraph("<b>#</b>", cell_style),
            Paragraph("<b>Question</b>", cell_style),
            Paragraph("<b>Your Answer</b>", cell_style),
            Paragraph("<b>Status</b>", cell_style),
        ]
    ]

    for q in result["questions"]:
        outcome = q["outcome"]
        color_hex = outcome_colors.get(outcome, "#111827")
        q_html = escape(q["question_text"]).replace("\n", "<br/>")
        q_rows.append(
            [
                Paragraph(str(q["question_order"]), cell_style),
                Paragraph(q_html, cell_style),
                Paragraph(escape(q["selected_answer_display"]), cell_style),
                Paragraph(f"<font color='{color_hex}'><b>{escape(outcome)}</b></font>", cell_style),
            ]
        )

    q_table = Table(q_rows, colWidths=[10 * mm, 92 * mm, 52 * mm, 24 * mm], repeatRows=1)
    q_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(q_table)
    elements.append(Spacer(1, 10))
    elements.append(
        Paragraph(
            "Note: Correct answers are intentionally hidden to maintain assessment integrity.",
            subtitle_style,
        )
    )

    doc.build(elements)
    return buffer.getvalue()


def generate_exam_paper_pdf(result: Dict[str, Any]) -> bytes:
    """Generate an Admin PDF containing the full past exam paper, options, student answer, and answer key."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"Exam Paper - {result['student_id']} - Attempt {result.get('attempt_number', 1)}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "PaperTitle",
        parent=styles["Heading1"],
        fontSize=17,
        leading=21,
        textColor=colors.HexColor("#1E3A5F"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "PaperSubtitle",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#4B5563"),
        spaceAfter=12,
    )
    cell_style = ParagraphStyle(
        "PaperCell",
        parent=styles["Normal"],
        fontSize=9,
        leading=12.5,
        textColor=colors.HexColor("#111827"),
    )
    bold_cell = ParagraphStyle("PaperBoldCell", parent=cell_style, fontName="Helvetica-Bold")

    exam_heading = result.get("exam_name") or Config.EXAM_TITLE
    attempt_num = result.get("attempt_number") or 1
    elements = [
        Paragraph(
            f"{escape(exam_heading)} (Attempt #{attempt_num}) — Past Exam Paper & Key",
            title_style,
        ),
        Paragraph(
            f"Admin Record Exported on {escape(format_local_dt(utc_now().isoformat()))}",
            subtitle_style,
        ),
    ]

    student_display = result["student_name"]
    if result.get("class_name"):
        student_display = f"{student_display} ({result['class_name']})"
    if result.get("board"):
        student_display = f"{student_display} · {result['board']}"

    summary_data = [
        [
            Paragraph("<b>Student</b>", cell_style),
            Paragraph(escape(student_display), cell_style),
            Paragraph("<b>Student ID</b>", cell_style),
            Paragraph(escape(result["student_id"]), cell_style),
        ],
        [
            Paragraph("<b>Phone</b>", cell_style),
            Paragraph(escape(result.get("phone") or "-"), cell_style),
            Paragraph("<b>Email</b>", cell_style),
            Paragraph(escape(result.get("email") or "-"), cell_style),
        ],
        [
            Paragraph("<b>Score</b>", cell_style),
            Paragraph(
                f"{result['score']} / {result['total_questions']} ({result['percentage_display']})",
                bold_cell,
            ),
            Paragraph("<b>Date Finished</b>", cell_style),
            Paragraph(escape(result.get("end_time_display") or "-"), cell_style),
        ],
    ]

    summary_table = Table(summary_data, colWidths=[30 * mm, 62 * mm, 30 * mm, 56 * mm])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F3F6FA")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F3F6FA")),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(summary_table)
    elements.append(Spacer(1, 10))

    outcome_colors = {
        "Correct": "#15803D",
        "Wrong": "#B91C1C",
        "Skipped": "#B45309",
    }

    q_rows = [
        [
            Paragraph("<b>#</b>", cell_style),
            Paragraph("<b>Question & Options</b>", cell_style),
            Paragraph("<b>Student Answer</b>", cell_style),
            Paragraph("<b>Correct Answer</b>", cell_style),
            Paragraph("<b>Result</b>", cell_style),
        ]
    ]

    for q in result["questions"]:
        outcome = q["outcome"]
        color_hex = outcome_colors.get(outcome, "#111827")
        q_html = escape(q["question_text"]).replace("\n", "<br/>")
        opts_lines = []
        for opt_key, field_key in [
            ("A", "option_a"),
            ("B", "option_b"),
            ("C", "option_c"),
            ("D", "option_d"),
        ]:
            if field_key in q:
                opts_lines.append(f"{opt_key}. {escape(str(q[field_key]))}")
        full_q_html = q_html + ("<br/>" + "<br/>".join(opts_lines) if opts_lines else "")

        q_rows.append(
            [
                Paragraph(str(q["question_order"]), cell_style),
                Paragraph(full_q_html, cell_style),
                Paragraph(escape(q.get("selected_answer_display") or "Skipped"), cell_style),
                Paragraph(escape(q.get("correct_answer_display") or "-"), cell_style),
                Paragraph(f"<font color='{color_hex}'><b>{escape(outcome)}</b></font>", cell_style),
            ]
        )

    q_table = Table(q_rows, colWidths=[9 * mm, 87 * mm, 32 * mm, 32 * mm, 18 * mm], repeatRows=1)
    q_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(q_table)
    doc.build(elements)
    return buffer.getvalue()
