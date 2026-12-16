import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import Layout from "../components/Layout";
import AdminNav from "../components/AdminNav";
import { adminApi } from "../api";
import { extractSortedClasses } from "../utils/classSort";

export default function AdminDashboardPage({ examTitle, onLogout, onUnauthorized }) {
  const [data, setData] = useState(null);
  const [classFilter, setClassFilter] = useState("ALL");
  const [examFilter, setExamFilter] = useState("ALL");
  const [enrollmentFilter, setEnrollmentFilter] = useState("ALL");
  const [search, setSearch] = useState("");
  const [statusBusyId, setStatusBusyId] = useState("");
  const [detailResult, setDetailResult] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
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

  async function handleViewAttempt(attemptId) {
    setLoadingDetail(true);
    setError("");
    try {
      const res = await adminApi.getAttemptDetail(attemptId);
      setDetailResult(res.result);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingDetail(false);
    }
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
      loadDashboard();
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
    const q = search.trim().toLowerCase();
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
      if (
        q &&
        !a.student_id.toLowerCase().includes(q) &&
        !a.name.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [data, classFilter, examFilter, enrollmentFilter, search]);

  const filteredStudentsSection = useMemo(() => {
    const list = data?.records || [];
    const q = search.trim().toLowerCase();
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
      if (
        q &&
        !r.student_id.toLowerCase().includes(q) &&
        !r.name.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [data, classFilter, enrollmentFilter, search]);

  const filteredViolations = useMemo(() => {
    const logs = data?.violation_logs || [];
    const q = search.trim().toLowerCase();
    return logs.filter((v) => {
      if (classFilter !== "ALL" && (v.class_name || "").trim() !== classFilter) {
        return false;
      }
      if (examFilter !== "ALL" && (v.exam_name || "") !== examFilter) {
        return false;
      }
      if (
        q &&
        !v.student_id.toLowerCase().includes(q) &&
        !v.name.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [data, classFilter, examFilter, search]);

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
              View all current and historical student exam results, scores, and violations.
            </p>
          </div>
          <div className="actions-row">
            <a href={csvUrl} className="btn btn-primary">
              Export Results CSV
            </a>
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

        {data && (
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
                <input
                  type="text"
                  placeholder="Search ID or name..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  style={{ width: "180px" }}
                />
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
                      <td colSpan={12} className="muted">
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
                            {a.status === "submitted" && (
                              <>
                                <button
                                  type="button"
                                  className="btn btn-outline btn-sm"
                                  disabled={loadingDetail}
                                  onClick={() => handleViewAttempt(a.attempt_id)}
                                >
                                  View
                                </button>
                                <a
                                  href={`/api/admin/attempts/${a.attempt_id}/pdf`}
                                  className="btn btn-outline btn-sm"
                                >
                                  PDF
                                </a>
                              </>
                            )}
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
                  Toggle whether each student is currently studying in the institute or has left.
                </p>
              </div>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Student ID</th>
                    <th>Name</th>
                    <th>Class</th>
                    <th>Board</th>
                    <th>Completed Exams</th>
                    <th>Institute Status</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredStudentsSection.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="muted">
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
                    <th>Event</th>
                    <th>Timestamp</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredViolations.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="muted">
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

      {detailResult && (
        <div className="modal-backdrop" role="dialog" aria-modal="true">
          <div
            className="modal-box"
            style={{ maxWidth: "760px", maxHeight: "88vh", overflowY: "auto" }}
          >
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "1rem",
                marginBottom: "0.75rem",
              }}
            >
              <div>
                <h3 style={{ marginBottom: "0.2rem" }}>
                  {detailResult.exam_name} (Attempt #{detailResult.attempt_number})
                </h3>
                <div className="muted" style={{ fontSize: "0.9rem" }}>
                  {detailResult.student_name} ({detailResult.student_id} ·{" "}
                  {detailResult.class_name}) — Score:{" "}
                  <strong>
                    {detailResult.score} / {detailResult.total_questions}
                  </strong>{" "}
                  ({detailResult.percentage_display})
                </div>
              </div>
              <div className="actions-row" style={{ gap: "0.4rem" }}>
                <a
                  href={`/api/admin/attempts/${detailResult.attempt_id}/pdf`}
                  className="btn btn-primary btn-sm"
                >
                  Download PDF
                </a>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={() => setDetailResult(null)}
                >
                  Close
                </button>
              </div>
            </div>

            <div className="muted" style={{ fontSize: "0.85rem", marginBottom: "0.75rem" }}>
              Started: {detailResult.start_time_display} | Finished:{" "}
              {detailResult.end_time_display} | Time Taken:{" "}
              {detailResult.time_taken_display} | Ended:{" "}
              {detailResult.submission_reason_label} | Violations:{" "}
              {detailResult.violation_count}
            </div>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Question</th>
                    <th>Selected Answer</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {detailResult.questions.map((q) => (
                    <tr key={q.question_order}>
                      <td>{q.question_order}</td>
                      <td>{q.question_text}</td>
                      <td>{q.selected_answer_display}</td>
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
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </Layout>
  );
}
