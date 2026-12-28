import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Layout from "../components/Layout";
import AdminNav from "../components/AdminNav";
import { adminApi, downloadAuthenticatedFile } from "../api";
import { extractSortedClasses } from "../utils/classSort";

function UploadedQuestionCard({ question, displayNumber, onSave, onDelete }) {
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    class_name: question.class_name || "",
    board: question.board || "",
    chapter: question.chapter || "",
    sub_topic: question.sub_topic || "",
    question_text: question.question_text || "",
    option_a: question.option_a || "",
    option_b: question.option_b || "",
    option_c: question.option_c || "",
    option_d: question.option_d || "",
    correct_option: question.correct_option || "A",
    is_active: Boolean(question.is_active),
  });

  function startEdit() {
    setForm({
      class_name: question.class_name || "",
      board: question.board || "",
      chapter: question.chapter || "",
      sub_topic: question.sub_topic || "",
      question_text: question.question_text || "",
      option_a: question.option_a || "",
      option_b: question.option_b || "",
      option_c: question.option_c || "",
      option_d: question.option_d || "",
      correct_option: question.correct_option || "A",
      is_active: Boolean(question.is_active),
    });
    setEditing(true);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setSaving(true);
    const ok = await onSave(question.id, form, displayNumber);
    setSaving(false);
    if (ok) setEditing(false);
  }

  if (editing) {
    return (
      <div className="question-editor-card">
        <form onSubmit={handleSubmit}>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              marginBottom: "0.75rem",
            }}
          >
            <strong>Editing Question #{displayNumber}</strong>
            <button
              type="button"
              className="btn btn-outline btn-sm"
              onClick={() => setEditing(false)}
            >
              Cancel
            </button>
          </div>

          <div className="grid-2">
            <div className="form-group">
              <label>Class</label>
              <input
                type="text"
                value={form.class_name}
                onChange={(e) => setForm({ ...form, class_name: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label>Board</label>
              <select
                value={form.board}
                onChange={(e) => setForm({ ...form, board: e.target.value })}
                required
              >
                <option value="">Select Board</option>
                <option value="ICSE">ICSE</option>
                <option value="CBSE">CBSE</option>
              </select>
            </div>
            <div className="form-group">
              <label>Chapter</label>
              <input
                type="text"
                value={form.chapter}
                onChange={(e) => setForm({ ...form, chapter: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label>Sub Topic</label>
              <input
                type="text"
                value={form.sub_topic}
                onChange={(e) => setForm({ ...form, sub_topic: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label>Correct Answer</label>
              <select
                value={form.correct_option}
                onChange={(e) => setForm({ ...form, correct_option: e.target.value })}
              >
                {["A", "B", "C", "D"].map((opt) => (
                  <option key={opt} value={opt}>
                    {opt}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="form-group">
            <label>Question</label>
            <textarea
              rows={2}
              value={form.question_text}
              onChange={(e) => setForm({ ...form, question_text: e.target.value })}
              required
            />
          </div>

          <div className="grid-2">
            <div className="form-group">
              <label>Option A</label>
              <input
                type="text"
                value={form.option_a}
                onChange={(e) => setForm({ ...form, option_a: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label>Option B</label>
              <input
                type="text"
                value={form.option_b}
                onChange={(e) => setForm({ ...form, option_b: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label>Option C</label>
              <input
                type="text"
                value={form.option_c}
                onChange={(e) => setForm({ ...form, option_c: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label>Option D</label>
              <input
                type="text"
                value={form.option_d}
                onChange={(e) => setForm({ ...form, option_d: e.target.value })}
                required
              />
            </div>
          </div>

          <div className="actions-row" style={{ justifyContent: "space-between" }}>
            <label
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "0.45rem",
                margin: 0,
                cursor: "pointer",
              }}
            >
              <input
                type="checkbox"
                checked={form.is_active}
                onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
              />
              Active
            </label>
            <div className="actions-row">
              <button
                type="button"
                className="btn btn-outline btn-sm"
                onClick={() => setEditing(false)}
              >
                Cancel
              </button>
              <button
                type="submit"
                className="btn btn-primary btn-sm"
                disabled={saving}
              >
                {saving ? "Saving..." : "Save Changes"}
              </button>
            </div>
          </div>
        </form>
      </div>
    );
  }

  return (
    <div className="question-editor-card">
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "0.5rem",
          flexWrap: "wrap",
          marginBottom: "0.5rem",
        }}
      >
        <strong>
          #{displayNumber} · {question.class_name}
          {question.chapter ? ` · ${question.chapter}` : ""}
          {question.sub_topic ? ` · ${question.sub_topic}` : ""}
        </strong>
        <div className="actions-row" style={{ gap: "0.5rem" }}>
          <span className={`badge ${question.board ? "badge-neutral" : "badge-warning"}`}>
            {question.board || "No Board"}
          </span>
          <span className="badge badge-success">Ans: {question.correct_option}</span>
          {!question.is_active && <span className="badge badge-neutral">Inactive</span>}
          <button
            type="button"
            className="btn btn-outline btn-sm"
            onClick={startEdit}
          >
            Edit
          </button>
          <button
            type="button"
            className="btn btn-danger btn-sm"
            onClick={() => onDelete(question.id, displayNumber)}
          >
            Delete
          </button>
        </div>
      </div>
      <div className="question-text" style={{ marginBottom: "0.5rem" }}>
        {question.question_text}
      </div>
      <div className="muted" style={{ fontSize: "0.9rem" }}>
        <strong>A.</strong> {question.option_a} &nbsp;|&nbsp;{" "}
        <strong>B.</strong> {question.option_b} &nbsp;|&nbsp;{" "}
        <strong>C.</strong> {question.option_c} &nbsp;|&nbsp;{" "}
        <strong>D.</strong> {question.option_d}
      </div>
    </div>
  );
}

export default function AdminQuestionsPage({ examTitle, onLogout, onUnauthorized }) {
  const [questions, setQuestions] = useState([]);
  const [activeCount, setActiveCount] = useState(0);
  const [classFilter, setClassFilter] = useState("ALL");
  const [boardFilter, setBoardFilter] = useState("ALL");
  const [chapterFilter, setChapterFilter] = useState("ALL");
  const [subTopicFilter, setSubTopicFilter] = useState("ALL");
  const [excelFile, setExcelFile] = useState(null);
  const [replaceExisting, setReplaceExisting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const fileInputRef = useRef(null);

  const loadQuestions = useCallback(async () => {
    try {
      const res = await adminApi.getQuestions();
      const list = res.questions || [];
      setQuestions(list);
      setActiveCount(res.active_count || 0);
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized();
      } else {
        setError(err.message);
      }
    }
  }, [onUnauthorized]);

  useEffect(() => {
    loadQuestions();
  }, [loadQuestions]);

  async function handleExcelUpload(e) {
    e.preventDefault();
    if (!excelFile) {
      setError("Please select an .xlsx Excel file first.");
      return;
    }
    setError("");
    setMsg("");
    setUploading(true);
    try {
      const res = await adminApi.uploadQuestionsExcel(excelFile, replaceExisting);
      if (res.skipped_count > 0) {
        setMsg(
          `Imported ${res.imported_count} question(s). Skipped ${res.skipped_count} incomplete/invalid row(s): ${res.skipped_rows.join("; ")}.`
        );
      } else {
        setMsg(`Imported ${res.imported_count} question(s) from Excel.`);
      }
      setExcelFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      loadQuestions();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  }

  async function handleSaveEdit(id, payload, displayNumber) {
    setError("");
    setMsg("");
    try {
      await adminApi.updateQuestion(id, payload);
      setMsg(`Question #${displayNumber} updated.`);
      await loadQuestions();
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    }
  }

  async function handleDeleteAll() {
    if (
      !window.confirm(
        "Permanently delete all questions from the Question Bank? Submitted student exam results remain saved in JSON format and downloadable as PDF."
      )
    ) {
      return;
    }
    setError("");
    setMsg("");
    try {
      const res = await adminApi.deleteAllQuestions();
      setMsg(
        `Deleted all ${res.deleted} question(s). Submitted student results remain saved in JSON & PDF.`
      );
      loadQuestions();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDelete(id, displayNumber) {
    if (!window.confirm(`Delete Question #${displayNumber}?`)) return;
    setError("");
    setMsg("");
    try {
      await adminApi.deleteQuestion(id);
      setMsg(`Question #${displayNumber} deleted.`);
      loadQuestions();
    } catch (err) {
      setError(err.message);
    }
  }

  const classOptions = useMemo(() => extractSortedClasses(questions), [questions]);

  const chapterOptions = useMemo(() => {
    const set = new Set();
    for (const q of questions) {
      if (classFilter !== "ALL" && (q.class_name || "").trim() !== classFilter) continue;
      if (boardFilter !== "ALL" && (q.board || "").trim().toUpperCase() !== boardFilter) continue;
      const ch = (q.chapter || "").trim();
      if (ch) set.add(ch);
    }
    return Array.from(set).sort((a, b) =>
      a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" })
    );
  }, [questions, classFilter, boardFilter]);

  const subTopicOptions = useMemo(() => {
    const set = new Set();
    for (const q of questions) {
      if (classFilter !== "ALL" && (q.class_name || "").trim() !== classFilter) continue;
      if (boardFilter !== "ALL" && (q.board || "").trim().toUpperCase() !== boardFilter) continue;
      if (chapterFilter !== "ALL" && (q.chapter || "").trim() !== chapterFilter) continue;
      const st = (q.sub_topic || "").trim();
      if (st) set.add(st);
    }
    return Array.from(set).sort((a, b) =>
      a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" })
    );
  }, [questions, classFilter, boardFilter, chapterFilter]);

  const visibleQuestions = useMemo(
    () =>
      questions.filter((q) => {
        if (classFilter !== "ALL" && (q.class_name || "").trim() !== classFilter) {
          return false;
        }
        if (boardFilter !== "ALL" && (q.board || "").trim().toUpperCase() !== boardFilter) {
          return false;
        }
        if (chapterFilter !== "ALL" && (q.chapter || "").trim() !== chapterFilter) {
          return false;
        }
        if (subTopicFilter !== "ALL" && (q.sub_topic || "").trim() !== subTopicFilter) {
          return false;
        }
        return true;
      }),
    [questions, classFilter, boardFilter, chapterFilter, subTopicFilter]
  );

  return (
    <Layout title={examTitle} navLinks={<AdminNav onLogout={onLogout} />}>
      <div className="card">
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "1rem",
            flexWrap: "wrap",
          }}
        >
          <div>
            <h1>Question Bank</h1>
            <p className="muted" style={{ marginBottom: 0 }}>
              Upload questions in bulk using the Excel template. Each student receives a
              random sample of questions configured under the <strong>Exams</strong> tab.
              Active questions: <strong>{activeCount}</strong>.
            </p>
          </div>
          <div className="actions-row">
            <button
              type="button"
              className="btn btn-outline"
              onClick={() =>
                downloadAuthenticatedFile(
                  "/api/admin/questions/template.xlsx",
                  "question_bank_template.xlsx"
                ).catch((err) => setError(err.message))
              }
            >
              Download Excel Template
            </button>
            {questions.length > 0 && (
              <button
                type="button"
                className="btn btn-danger"
                onClick={handleDeleteAll}
              >
                Delete All Questions
              </button>
            )}
          </div>
        </div>

        {error && (
          <div className="alert alert-danger" style={{ marginTop: "1rem" }}>
            {error}
          </div>
        )}
        {msg && (
          <div className="alert alert-success" style={{ marginTop: "1rem" }}>
            {msg}
          </div>
        )}

        <hr style={{ border: 0, borderTop: "1px solid var(--border)", margin: "1.25rem 0" }} />

        <h2>Upload Questions Excel (.xlsx)</h2>
        <p className="muted" style={{ fontSize: "0.9rem" }}>
          Template columns: <code>Class</code>, <code>Board</code> (ICSE or CBSE),{" "}
          <code>Chapter</code>, <code>Sub Topic</code>, <code>Question</code>,{" "}
          <code>Option A</code>, <code>Option B</code>, <code>Option C</code>,{" "}
          <code>Option D</code>, <code>Correct Answer</code> (A–D). Any row with a blank
          field or invalid board will not be added as a question.
        </p>

        <form onSubmit={handleExcelUpload}>
          <div className="form-group">
            <label htmlFor="excel_upload">Select Excel File (.xlsx)</label>
            <input
              ref={fileInputRef}
              type="file"
              id="excel_upload"
              accept=".xlsx,.xlsm"
              onChange={(e) => setExcelFile(e.target.files?.[0] || null)}
            />
          </div>

          <div className="checkbox-row">
            <input
              type="checkbox"
              id="replace_existing"
              checked={replaceExisting}
              onChange={(e) => setReplaceExisting(e.target.checked)}
            />
            <label htmlFor="replace_existing">
              Replace all existing questions on upload
            </label>
          </div>

          <button
            type="submit"
            className="btn btn-primary"
            disabled={uploading || !excelFile}
          >
            {uploading ? "Uploading..." : "Upload Excel Questions"}
          </button>
        </form>
      </div>

      <div className="card">
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.75rem",
            flexWrap: "wrap",
            marginBottom: "1rem",
          }}
        >
          <h2 style={{ marginBottom: 0 }}>
            Uploaded Questions ({visibleQuestions.length})
          </h2>
          <div className="actions-row" style={{ gap: "0.5rem" }}>
            <select
              aria-label="Filter Questions by Class"
              value={classFilter}
              onChange={(e) => {
                setClassFilter(e.target.value);
                setChapterFilter("ALL");
                setSubTopicFilter("ALL");
              }}
              style={{ width: "auto", minWidth: "130px" }}
            >
              <option value="ALL">All Classes</option>
              {classOptions.map((cls) => (
                <option key={cls} value={cls}>
                  {cls}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter Questions by Board"
              value={boardFilter}
              onChange={(e) => {
                setBoardFilter(e.target.value);
                setChapterFilter("ALL");
                setSubTopicFilter("ALL");
              }}
              style={{ width: "auto", minWidth: "125px" }}
            >
              <option value="ALL">All Boards</option>
              <option value="ICSE">ICSE</option>
              <option value="CBSE">CBSE</option>
            </select>

            <select
              aria-label="Filter Questions by Chapter"
              value={chapterFilter}
              onChange={(e) => {
                setChapterFilter(e.target.value);
                setSubTopicFilter("ALL");
              }}
              style={{ width: "auto", minWidth: "145px" }}
            >
              <option value="ALL">All Chapters</option>
              {chapterOptions.map((ch) => (
                <option key={ch} value={ch}>
                  {ch}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter Questions by Sub Topic"
              value={subTopicFilter}
              onChange={(e) => setSubTopicFilter(e.target.value)}
              style={{ width: "auto", minWidth: "145px" }}
            >
              <option value="ALL">All Sub Topics</option>
              {subTopicOptions.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
          </div>
        </div>

        {visibleQuestions.length === 0 ? (
          <p className="muted" style={{ marginBottom: 0 }}>
            No questions uploaded yet. Download the Excel template above and upload your
            questions sheet.
          </p>
        ) : (
          visibleQuestions.map((q, idx) => (
            <UploadedQuestionCard
              key={q.id}
              question={q}
              displayNumber={idx + 1}
              onSave={handleSaveEdit}
              onDelete={handleDelete}
            />
          ))
        )}
      </div>
    </Layout>
  );
}
