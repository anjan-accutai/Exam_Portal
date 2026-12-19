import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import Layout from "../components/Layout";
import AdminNav from "../components/AdminNav";
import { adminApi, downloadAuthenticatedFile } from "../api";
import { extractSortedClasses } from "../utils/classSort";
import { matchesNameOrId } from "../utils/studentSearch";

function matchesStudentFilter(item, nameQuery, phoneQuery) {
  if (!matchesNameOrId(item, nameQuery)) {
    return false;
  }
  const cleanPhone = phoneQuery.trim().toLowerCase();
  if (cleanPhone) {
    const phoneDigits = cleanPhone.replace(/\D/g, "");
    const itemPhoneRaw = (item.phone || "").toLowerCase();
    const itemPhoneDigits = itemPhoneRaw.replace(/\D/g, "");
    if (phoneDigits) {
      if (!itemPhoneDigits.includes(phoneDigits)) return false;
    } else if (!itemPhoneRaw.includes(cleanPhone)) {
      return false;
    }
  }
  return true;
}

function ExamPaperTable({ questions }) {
  if (!questions || questions.length === 0) {
    return <p className="muted">No questions recorded for this attempt.</p>;
  }

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th style={{ width: "44px" }}>#</th>
            <th>Question &amp; Options</th>
            <th style={{ width: "160px" }}>Student Answer</th>
            <th style={{ width: "160px" }}>Correct Answer</th>
            <th style={{ width: "96px" }}>Status</th>
          </tr>
        </thead>
        <tbody>
          {questions.map((q) => (
            <tr key={q.question_order}>
              <td>{q.question_order}</td>
              <td>
                <div style={{ fontWeight: 600, marginBottom: "0.35rem" }}>
                  {q.question_text}
                </div>
                {q.option_a !== undefined && (
                  <div style={{ fontSize: "0.86rem", display: "grid", gap: "0.18rem" }}>
                    {[
                      ["A", q.option_a],
                      ["B", q.option_b],
                      ["C", q.option_c],
                      ["D", q.option_d],
                    ].map(([letter, text]) => {
                      const isCorrect = q.correct_option === letter;
                      const isSelectedWrong =
                        q.selected_option === letter && q.correct_option !== letter;
                      return (
                        <div
                          key={letter}
                          style={{
                            color: isCorrect
                              ? "var(--success)"
                              : isSelectedWrong
                              ? "var(--danger)"
                              : "var(--muted)",
                            fontWeight: isCorrect || isSelectedWrong ? 600 : 400,
                          }}
                        >
                          {letter}. {text}
                          {isCorrect ? " (Correct)" : ""}
                          {isSelectedWrong ? " (Selected)" : ""}
                        </div>
                      );
                    })}
                  </div>
                )}
              </td>
              <td>{q.selected_answer_display}</td>
              <td>{q.correct_answer_display || "-"}</td>
              <td>
                {q.outcome === "Correct" && (
                  <span className="badge badge-success">Correct</span>
                )}
                {q.outcome === "Wrong" && (
                  <span className="badge badge-danger">Wrong</span>
                )}
                {q.outcome === "Skipped" && (
                  <span className="badge badge-warning">Skipped</span>
                )}
                {q.outcome === "In Progress" && (
                  <span className="badge badge-neutral">In Progress</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function AdminDashboardPage({ examTitle, onLogout, onUnauthorized }) {
  const [data, setData] = useState(null);
  const [classFilter, setClassFilter] = useState("ALL");
  const [examFilter, setExamFilter] = useState("ALL");
  const [enrollmentFilter, setEnrollmentFilter] = useState("ALL");
  const [nameSearch, setNameSearch] = useState("");
  const [phoneSearch, setPhoneSearch] = useState("");
  const [statusBusyId, setStatusBusyId] = useState("");

  const [selectedHistoryStudentId, setSelectedHistoryStudentId] = useState("");
  const [historyData, setHistoryData] = useState(null);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [expandedAttemptIds, setExpandedAttemptIds] = useState({});
  const historyCardRef = useRef(null);

  const [error, setError] = useState("");
  const [flash, setFlash] = useState("");

  const loadDashboard = useCallback(async () => {
    try {
      const res = await adminApi.getDashboard();
      setData(res);
      setError("");
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized();
      } else {
        setError(err.message);
      }
    }
  }, [onUnauthorized]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const loadStudentHistory = useCallback(async (studentId, shouldScroll = false) => {
    if (!studentId) {
      setHistoryData(null);
      return;
    }
    setSelectedHistoryStudentId(studentId);
    setLoadingHistory(true);
    setError("");
    try {
      const res = await adminApi.getStudentHistory(studentId);
      setHistoryData(res);
      setExpandedAttemptIds({});
      if (shouldScroll) {
        setTimeout(() => {
          historyCardRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
        }, 50);
      }
    } catch (err) {
      setError(err.message);
      setHistoryData(null);
    } finally {
      setLoadingHistory(false);
    }
  }, []);

  const hasLookupQuery = Boolean(nameSearch.trim() || phoneSearch.trim());

  const matchedLookupStudents = useMemo(() => {
    if (!hasLookupQuery) return [];
    return (data?.records || []).filter((r) =>
      matchesStudentFilter(r, nameSearch, phoneSearch)
    );
  }, [data, hasLookupQuery, nameSearch, phoneSearch]);

  function handleClearLookup() {
    setNameSearch("");
    setPhoneSearch("");
    setSelectedHistoryStudentId("");
    setHistoryData(null);
    setExpandedAttemptIds({});
  }

  function toggleAttemptPaper(attemptId) {
    setExpandedAttemptIds((prev) => ({
      ...prev,
      [attemptId]: !prev[attemptId],
    }));
  }

  async function handleToggleStudentStatus(record) {
    const nextActive = !record.is_active;
    setStatusBusyId(record.student_id);
    setError("");
    setFlash("");
    try {
      await adminApi.setStudentStatus(record.student_id, nextActive);
      setFlash(
        `${record.name} (${record.student_id}) marked as ${
          nextActive ? "Currently Studying" : "Left Institute"
        }.`
      );
      await loadDashboard();
      if (selectedHistoryStudentId === record.student_id) {
        await loadStudentHistory(record.student_id);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setStatusBusyId("");
    }
  }

  async function handleDeleteAttempt(attemptId, studentId, examName) {
    if (
      !window.confirm(
        `Delete exam record (#${attemptId} - ${examName}) for ${studentId}? This permanently removes this stored result.`
      )
    ) {
      return;
    }
    try {
      await adminApi.resetAttempt(attemptId);
      setFlash(`Deleted exam attempt #${attemptId} for ${studentId}.`);
      await loadDashboard();
      if (selectedHistoryStudentId === studentId) {
        await loadStudentHistory(studentId);
      }
    } catch (err) {
      setError(err.message);
    }
  }

  const classOptions = useMemo(
    () => extractSortedClasses(data?.records || []),
    [data]
  );

  const examNameOptions = useMemo(() => data?.exam_names || [], [data]);

  const filteredAttempts = useMemo(() => {
    const list = data?.attempts || [];
    return list.filter((a) => {
      if (classFilter !== "ALL" && (a.class_name || "").trim() !== classFilter) {
        return false;
      }
      if (examFilter !== "ALL" && (a.exam_name || "") !== examFilter) {
        return false;
      }
      if (enrollmentFilter === "STUDYING" && !a.student_is_active) {
        return false;
      }
      if (enrollmentFilter === "LEFT" && a.student_is_active) {
        return false;
      }
      if (!matchesStudentFilter(a, nameSearch, phoneSearch)) {
        return false;
      }
      return true;
    });
  }, [data, classFilter, examFilter, enrollmentFilter, nameSearch, phoneSearch]);

  const filteredStudentsSection = useMemo(() => {
    const list = data?.records || [];
    return list.filter((r) => {
      if (classFilter !== "ALL" && (r.class_name || "").trim() !== classFilter) {
        return false;
      }
      if (enrollmentFilter === "STUDYING" && !r.is_active) {
        return false;
      }
      if (enrollmentFilter === "LEFT" && r.is_active) {
        return false;
      }
      if (!matchesStudentFilter(r, nameSearch, phoneSearch)) {
        return false;
      }
      return true;
    });
  }, [data, classFilter, enrollmentFilter, nameSearch, phoneSearch]);

  const filteredViolations = useMemo(() => {
    const logs = data?.violation_logs || [];
    return logs.filter((v) => {
      if (classFilter !== "ALL" && (v.class_name || "").trim() !== classFilter) {
        return false;
      }
      if (examFilter !== "ALL" && (v.exam_name || "") !== examFilter) {
        return false;
      }
      if (!matchesStudentFilter(v, nameSearch, phoneSearch)) {
        return false;
      }
      return true;
    });
  }, [data, classFilter, examFilter, nameSearch, phoneSearch]);

  const filteredStats = useMemo(() => {
    const records = (data?.records || []).filter(
      (r) => classFilter === "ALL" || (r.class_name || "").trim() === classFilter
    );
    let pending = 0;
    let inProgress = 0;
    for (const r of records) {
      if (r.status === "pending") pending += 1;
      else if (r.status === "in_progress") inProgress += 1;
    }

    let submittedAttempts = 0;
    const scores = [];
    for (const a of filteredAttempts) {
      if (a.status === "submitted") {
        submittedAttempts += 1;
        const parsed = parseInt(String(a.score_display).split("/")[0], 10);
        if (!Number.isNaN(parsed)) scores.push(parsed);
      }
    }
    const avgScore =
      scores.length > 0
        ? Math.round((scores.reduce((acc, val) => acc + val, 0) / scores.length) * 10) / 10
        : 0;
    return {
      total_students: records.length,
      submitted_attempts: submittedAttempts,
      in_progress: inProgress,
      pending,
      avg_score: avgScore,
    };
  }, [data, classFilter, filteredAttempts]);

  const csvParams = new URLSearchParams();
  if (classFilter !== "ALL") csvParams.set("class_name", classFilter);
  if (examFilter !== "ALL") csvParams.set("exam_name", examFilter);
  const csvQuery = csvParams.toString();
  const csvUrl = csvQuery ? `/api/admin/export.csv?${csvQuery}` : "/api/admin/export.csv";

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
            <h1>Admin Dashboard</h1>
            <p className="muted" style={{ marginBottom: 0 }}>
              Search by student name and phone number to inspect complete exam history, results,
              and past exam papers.
            </p>
          </div>
          <div className="actions-row">
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => downloadAuthenticatedFile(csvUrl, "exam_results.csv").catch((err) => setError(err.message))}
            >
              Export Results CSV
            </button>
            <Link to="/admin/exams" className="btn btn-outline">
              Configure Exams
            </Link>
          </div>
        </div>

        {flash && (
          <div className="alert alert-success" style={{ marginTop: "1rem" }}>
            {flash}
          </div>
        )}
        {error && (
          <div className="alert alert-danger" style={{ marginTop: "1rem" }}>
            {error}
          </div>
        )}

        {data && data.stats.active_questions === 0 && (
          <div className="alert alert-warning" style={{ marginTop: "1rem" }}>
            No questions uploaded yet. Upload questions via Excel in the{" "}
            <Link to="/admin/questions">Question Bank</Link>.
          </div>
        )}

        {data && !loadingHistory && !historyData && !hasLookupQuery && (
          <div className="summary-grid" style={{ marginTop: "1.25rem", marginBottom: 0 }}>
            <div className="stat-box">
              <div className="stat-label">Students</div>
              <div className="stat-value">{filteredStats.total_students}</div>
            </div>
            <div className="stat-box">
              <div className="stat-label">Submitted Exams</div>
              <div className="stat-value">{filteredStats.submitted_attempts}</div>
            </div>
            <div className="stat-box">
              <div className="stat-label">In Progress</div>
              <div className="stat-value">{filteredStats.in_progress}</div>
            </div>
            <div className="stat-box">
              <div className="stat-label">Pending Assigned</div>
              <div className="stat-value">{filteredStats.pending}</div>
            </div>
            <div className="stat-box">
              <div className="stat-label">Average Score</div>
              <div className="stat-value">{filteredStats.avg_score}</div>
            </div>
          </div>
        )}
      </div>

      {data && (
        <div className="card">
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: "0.75rem",
              flexWrap: "wrap",
              marginBottom: "0.75rem",
            }}
          >
            <div>
              <h2 style={{ marginBottom: "0.2rem" }}>
                Find Student Exam History (Name &amp; Phone Number)
              </h2>
              <p className="muted" style={{ marginBottom: 0, fontSize: "0.9rem" }}>
                Enter a student&apos;s name and/or phone number to pull up all their previous exam
                results and past exam papers in one place.
              </p>
            </div>
            {(hasLookupQuery || historyData) && (
              <button
                type="button"
                className="btn btn-outline btn-sm"
                onClick={handleClearLookup}
              >
                Clear Search
              </button>
            )}
          </div>

          <div className="grid-2" style={{ alignItems: "end" }}>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="dash_name_search">Student Name (First / Second Name) or ID</label>
              <input
                type="text"
                id="dash_name_search"
                placeholder="e.g., Aarav Sharma, Sharma, or 1050..."
                value={nameSearch}
                onChange={(e) => setNameSearch(e.target.value)}
              />
            </div>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="dash_phone_search">Phone Number</label>
              <input
                type="tel"
                id="dash_phone_search"
                placeholder="e.g., 9898196216"
                value={phoneSearch}
                onChange={(e) => setPhoneSearch(e.target.value)}
              />
            </div>
          </div>

          {hasLookupQuery && (
            <div style={{ marginTop: "0.9rem" }}>
              {matchedLookupStudents.length === 0 ? (
                <div className="muted" style={{ fontSize: "0.9rem" }}>
                  No registered student matches that name and phone number.
                </div>
              ) : (
                <div className="actions-row" style={{ gap: "0.5rem" }}>
                  <span className="muted" style={{ fontSize: "0.88rem" }}>
                    Matched Students ({matchedLookupStudents.length}) — click a student to browse
                    their exams:
                  </span>
                  {matchedLookupStudents.slice(0, 12).map((s) => (
                    <button
                      key={s.student_id}
                      type="button"
                      className={`btn btn-sm ${
                        selectedHistoryStudentId === s.student_id
                          ? "btn-primary"
                          : "btn-outline"
                      }`}
                      onClick={() => loadStudentHistory(s.student_id, true)}
                    >
                      {s.name} · {s.phone || s.student_id} ({s.class_name || "-"})
                    </button>
                  ))}
                  {matchedLookupStudents.length > 12 && (
                    <span className="muted" style={{ fontSize: "0.85rem" }}>
                      +{matchedLookupStudents.length - 12} more — refine with phone number
                    </span>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {(loadingHistory || historyData) && (
        <div
          ref={historyCardRef}
          className="card"
          style={{ borderColor: "var(--accent)", borderWidth: "1.5px" }}
        >
          {loadingHistory ? (
            <p className="muted" style={{ marginBottom: 0 }}>
              Loading student&apos;s complete exam history...
            </p>
          ) : (
            historyData && (
              <>
                <div
                  style={{
                    display: "flex",
                    alignItems: "flex-start",
                    justifyContent: "space-between",
                    gap: "1rem",
                    flexWrap: "wrap",
                    marginBottom: "1rem",
                  }}
                >
                  <div>
                    <div className="actions-row" style={{ gap: "0.5rem", marginBottom: "0.25rem" }}>
                      <h2 style={{ marginBottom: 0 }}>
                        {historyData.student.name} — Exams Given ({historyData.attempts.length})
                      </h2>
                      <span
                        className={`badge ${
                          historyData.student.is_active ? "badge-success" : "badge-danger"
                        }`}
                      >
                        {historyData.student.is_active ? "Studying" : "Left Institute"}
                      </span>
                    </div>
                    <div className="muted" style={{ fontSize: "0.9rem" }}>
                      ID: <code>{historyData.student.student_id}</code> · Phone:{" "}
                      <strong>{historyData.student.phone || "-"}</strong> · Email:{" "}
                      {historyData.student.email || "-"} · Class:{" "}
                      {historyData.student.class_name || "-"} · Board:{" "}
                      {historyData.student.board || "-"} · DOB: {historyData.student.dob}
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    onClick={handleClearLookup}
                  >
                    Back to All Students
                  </button>
                </div>

                {historyData.attempts.length === 0 ? (
                  <p className="muted" style={{ marginBottom: 0 }}>
                    This student has not given any exams yet.
                  </p>
                ) : (
                  <div style={{ display: "grid", gap: "0.9rem" }}>
                    {historyData.attempts.map((att) => {
                      const isExpanded = Boolean(expandedAttemptIds[att.attempt_id]);
                      const attemptViolations = (historyData.violations || []).filter(
                        (v) => v.attempt_id === att.attempt_id
                      );
                      return (
                        <div
                          key={att.attempt_id}
                          className="question-editor-card"
                          style={{ marginBottom: 0 }}
                        >
                          <div
                            style={{
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "space-between",
                              gap: "0.75rem",
                              flexWrap: "wrap",
                            }}
                          >
                            <div>
                              <div className="actions-row" style={{ gap: "0.5rem" }}>
                                <strong>
                                  {att.exam_name} (Attempt #{att.attempt_number})
                                </strong>
                                {att.status === "submitted" ? (
                                  <span className="badge badge-neutral">Submitted</span>
                                ) : (
                                  <span className="badge badge-warning">In Progress</span>
                                )}
                              </div>
                              <div
                                className="muted"
                                style={{ fontSize: "0.85rem", marginTop: "0.25rem" }}
                              >
                                Date: {att.end_time_display !== "-" ? att.end_time_display : att.start_time_display}
                              </div>
                            </div>

                            <div className="actions-row" style={{ gap: "0.4rem" }}>
                              <button
                                type="button"
                                className={`btn btn-sm ${
                                  isExpanded ? "btn-outline" : "btn-primary"
                                }`}
                                onClick={() => toggleAttemptPaper(att.attempt_id)}
                              >
                                {isExpanded ? "Hide Exam Data" : "View Exam Data"}
                              </button>
                            </div>
                          </div>

                          {isExpanded && (
                            <div
                              style={{
                                marginTop: "0.9rem",
                                paddingTop: "0.85rem",
                                borderTop: "1px solid var(--border)",
                              }}
                            >
                              {att.status === "submitted" && (
                                <div
                                  className="summary-grid"
                                  style={{ marginBottom: "0.85rem" }}
                                >
                                  <div className="stat-box">
                                    <div className="stat-label">Score</div>
                                    <div className="stat-value">
                                      {att.score} / {att.total_questions}
                                    </div>
                                  </div>
                                  <div className="stat-box">
                                    <div className="stat-label">Percentage</div>
                                    <div className="stat-value">{att.percentage_display}</div>
                                  </div>
                                  <div className="stat-box">
                                    <div className="stat-label">Time Taken</div>
                                    <div className="stat-value" style={{ fontSize: "1.1rem" }}>
                                      {att.time_taken_display}
                                    </div>
                                  </div>
                                  <div className="stat-box">
                                    <div className="stat-label">How Ended</div>
                                    <div className="stat-value" style={{ fontSize: "0.95rem" }}>
                                      {att.submission_reason_label}
                                    </div>
                                  </div>
                                  <div className="stat-box">
                                    <div className="stat-label">Violations</div>
                                    <div className="stat-value">{att.violation_count}</div>
                                  </div>
                                </div>
                              )}

                              <div
                                className="actions-row"
                                style={{
                                  justifyContent: "space-between",
                                  marginBottom: "0.75rem",
                                }}
                              >
                                <span className="muted" style={{ fontSize: "0.85rem" }}>
                                  Started: {att.start_time_display} | Finished:{" "}
                                  {att.end_time_display}
                                  {att.status === "submitted"
                                    ? ` | Correct: ${att.correct_count}, Wrong: ${att.wrong_count}, Skipped: ${att.skipped_count}`
                                    : ""}
                                </span>
                                {att.status === "submitted" && (
                                  <div className="actions-row" style={{ gap: "0.4rem" }}>
                                    <button
                                      type="button"
                                      className="btn btn-primary btn-sm"
                                      onClick={() =>
                                        downloadAuthenticatedFile(
                                          `/api/admin/attempts/${att.attempt_id}/paper.pdf`,
                                          `exam_paper_${att.attempt_id}.pdf`
                                        ).catch((err) => setError(err.message))
                                      }
                                    >
                                      Download Paper PDF
                                    </button>
                                    <button
                                      type="button"
                                      className="btn btn-outline btn-sm"
                                      onClick={() =>
                                        downloadAuthenticatedFile(
                                          `/api/admin/attempts/${att.attempt_id}/pdf`,
                                          `exam_result_${att.attempt_id}.pdf`
                                        ).catch((err) => setError(err.message))
                                      }
                                    >
                                      Result PDF
                                    </button>
                                  </div>
                                )}
                              </div>

                              <ExamPaperTable questions={att.questions} />

                              {attemptViolations.length > 0 && (
                                <div style={{ marginTop: "0.85rem" }}>
                                  <strong style={{ fontSize: "0.9rem" }}>
                                    Tab-Switch Violations ({attemptViolations.length})
                                  </strong>
                                  <div className="table-wrap" style={{ marginTop: "0.4rem" }}>
                                    <table>
                                      <thead>
                                        <tr>
                                          <th>Event</th>
                                          <th>Timestamp</th>
                                        </tr>
                                      </thead>
                                      <tbody>
                                        {attemptViolations.map((v) => (
                                          <tr key={v.id}>
                                            <td>{v.event_type}</td>
                                            <td>{v.violated_at}</td>
                                          </tr>
                                        ))}
                                      </tbody>
                                    </table>
                                  </div>
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </>
            )
          )}
        </div>
      )}

      {data && !loadingHistory && !historyData && !hasLookupQuery && (
        <>
          <div className="card">
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "0.75rem",
                flexWrap: "wrap",
                marginBottom: "0.9rem",
              }}
            >
              <h2 style={{ marginBottom: 0 }}>
                All Exam Results History ({filteredAttempts.length})
              </h2>
              <div className="actions-row" style={{ gap: "0.5rem" }}>
                <select
                  aria-label="Filter by Class"
                  value={classFilter}
                  onChange={(e) => setClassFilter(e.target.value)}
                  style={{ width: "auto", minWidth: "135px" }}
                >
                  <option value="ALL">All Classes</option>
                  {classOptions.map((cls) => (
                    <option key={cls} value={cls}>
                      {cls}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Filter by Exam Name"
                  value={examFilter}
                  onChange={(e) => setExamFilter(e.target.value)}
                  style={{ width: "auto", minWidth: "160px" }}
                >
                  <option value="ALL">All Exams</option>
                  {examNameOptions.map((ex) => (
                    <option key={ex} value={ex}>
                      {ex}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Filter by Institute Status"
                  value={enrollmentFilter}
                  onChange={(e) => setEnrollmentFilter(e.target.value)}
                  style={{ width: "auto", minWidth: "155px" }}
                >
                  <option value="ALL">All Students</option>
                  <option value="STUDYING">Currently Studying</option>
                  <option value="LEFT">Left Institute</option>
                </select>
              </div>
            </div>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Attempt</th>
                    <th>Exam Name</th>
                    <th>Student ID</th>
                    <th>Name</th>
                    <th>Phone</th>
                    <th>Class</th>
                    <th>Status</th>
                    <th>Score</th>
                    <th>%</th>
                    <th>How Ended</th>
                    <th>Violations</th>
                    <th>Date / Finished</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredAttempts.length === 0 ? (
                    <tr>
                      <td colSpan={13} className="muted">
                        No exam results found for this filter.
                      </td>
                    </tr>
                  ) : (
                    filteredAttempts.map((a) => (
                      <tr key={a.attempt_id}>
                        <td>#{a.attempt_number}</td>
                        <td>{a.exam_name}</td>
                        <td>
                          <code>{a.student_id}</code>
                        </td>
                        <td>
                          {a.name}{" "}
                          {!a.student_is_active && (
                            <span className="badge badge-danger" style={{ fontSize: "0.7rem" }}>
                              Left
                            </span>
                          )}
                        </td>
                        <td>{a.phone || "-"}</td>
                        <td>{a.class_name || "-"}</td>
                        <td>
                          {a.status === "submitted" ? (
                            <span className="badge badge-success">Submitted</span>
                          ) : (
                            <span className="badge badge-warning">In Progress</span>
                          )}
                        </td>
                        <td>
                          <strong>{a.score_display}</strong>
                        </td>
                        <td>{a.percentage_display}</td>
                        <td>{a.reason_label}</td>
                        <td>{a.violation_count}</td>
                        <td>{a.status === "submitted" ? a.end_time_display : a.start_time_display}</td>
                        <td>
                          <div className="actions-row" style={{ gap: "0.35rem" }}>
                            <button
                              type="button"
                              className="btn btn-outline btn-sm"
                              onClick={() => loadStudentHistory(a.student_id, true)}
                            >
                              History
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger btn-sm"
                              onClick={() =>
                                handleDeleteAttempt(a.attempt_id, a.student_id, a.exam_name)
                              }
                            >
                              Delete
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "0.75rem",
                flexWrap: "wrap",
                marginBottom: "0.9rem",
              }}
            >
              <div>
                <h2 style={{ marginBottom: "0.2rem" }}>
                  Students — Institute Status ({filteredStudentsSection.length})
                </h2>
                <p className="muted" style={{ marginBottom: 0, fontSize: "0.9rem" }}>
                  Toggle whether each student is currently studying in the institute or has left,
                  or open their complete exam history.
                </p>
              </div>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Student ID</th>
                    <th>Name</th>
                    <th>Phone</th>
                    <th>Class</th>
                    <th>Board</th>
                    <th>Completed Exams</th>
                    <th>Institute Status</th>
                    <th>Exam History</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredStudentsSection.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="muted">
                        No students found for this filter.
                      </td>
                    </tr>
                  ) : (
                    filteredStudentsSection.map((r) => (
                      <tr key={r.student_id}>
                        <td>
                          <code>{r.student_id}</code>
                        </td>
                        <td>{r.name}</td>
                        <td>{r.phone || "-"}</td>
                        <td>{r.class_name || "-"}</td>
                        <td>{r.board || "-"}</td>
                        <td>{r.completed_count}</td>
                        <td>
                          <button
                            type="button"
                            role="switch"
                            aria-checked={Boolean(r.is_active)}
                            aria-label={`Toggle institute status for ${r.name}`}
                            className={`status-toggle ${r.is_active ? "is-active" : "is-left"}`}
                            disabled={statusBusyId === r.student_id}
                            onClick={() => handleToggleStudentStatus(r)}
                          >
                            <span className="status-track">
                              <span className="status-thumb" />
                            </span>
                            <span
                              className={`badge ${
                                r.is_active ? "badge-success" : "badge-danger"
                              }`}
                            >
                              {r.is_active ? "Studying" : "Left Institute"}
                            </span>
                          </button>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn btn-outline btn-sm"
                            onClick={() => loadStudentHistory(r.student_id, true)}
                          >
                            View History
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <h2>Recent Tab-Switch Violations</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Exam Name</th>
                    <th>Student ID</th>
                    <th>Name</th>
                    <th>Phone</th>
                    <th>Event</th>
                    <th>Timestamp</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredViolations.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="muted">
                        No violations recorded.
                      </td>
                    </tr>
                  ) : (
                    filteredViolations.map((v) => (
                      <tr key={v.id}>
                        <td>{v.exam_name}</td>
                        <td>
                          <code>{v.student_id}</code>
                        </td>
                        <td>{v.name}</td>
                        <td>{v.phone || "-"}</td>
                        <td>{v.event_type}</td>
                        <td>{v.violated_at}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </Layout>
  );
}
