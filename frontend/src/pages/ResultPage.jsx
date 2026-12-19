import React, { useState } from "react";
import Layout from "../components/Layout";
import { downloadAuthenticatedFile, studentApi } from "../api";

export default function ResultPage({
  examTitle,
  result,
  pastResults = [],
  onSelectResult,
  onLogout,
}) {
  const [loadingId, setLoadingId] = useState(null);

  if (!result) return null;

  async function handleViewAttempt(attemptId) {
    setLoadingId(attemptId);
    try {
      const res = await studentApi.getResult(attemptId);
      if (res && res.result && onSelectResult) {
        onSelectResult(res.result, res.past_results);
      }
    } finally {
      setLoadingId(null);
    }
  }

  return (
    <Layout
      title={examTitle}
      navLinks={
        <>
          <span>
            {result.student_name} ({result.student_id})
          </span>
          <button type="button" className="link-btn" onClick={onLogout}>
            Log out
          </button>
        </>
      }
    >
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
            <h1>
              {result.exam_name || "Exam Result"} (Attempt #{result.attempt_number || 1})
            </h1>
            <p className="muted" style={{ marginBottom: 0 }}>
              {result.student_name} ({result.student_id}
              {result.class_name ? ` · ${result.class_name}` : ""})
            </p>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() =>
              downloadAuthenticatedFile(
                `/api/result/pdf?attempt_id=${result.attempt_id}`,
                `exam_result_${result.student_id}_attempt${result.attempt_number || 1}.pdf`
              )
            }
          >
            Download result PDF
          </button>
        </div>

        <hr style={{ border: 0, borderTop: "1px solid var(--border)", margin: "1.25rem 0" }} />

        <div className="summary-grid">
          <div className="stat-box">
            <div className="stat-label">Score</div>
            <div className="stat-value">
              {result.score} / {result.total_questions}
            </div>
          </div>
          <div className="stat-box">
            <div className="stat-label">Percentage</div>
            <div className="stat-value">{result.percentage_display}</div>
          </div>
          <div className="stat-box">
            <div className="stat-label">How Exam Ended</div>
            <div className="stat-value" style={{ fontSize: "1.05rem" }}>
              {result.submission_reason_label}
            </div>
          </div>
          <div className="stat-box">
            <div className="stat-label">Time Taken</div>
            <div className="stat-value" style={{ fontSize: "1.05rem" }}>
              {result.time_taken_display}
            </div>
          </div>
          <div className="stat-box">
            <div className="stat-label">Tab Violations</div>
            <div className="stat-value">{result.violation_count}</div>
          </div>
        </div>

        <p className="muted" style={{ fontSize: "0.9rem", marginBottom: 0 }}>
          <strong>Started:</strong> {result.start_time_display} &nbsp;|&nbsp;{" "}
          <strong>Finished:</strong> {result.end_time_display}
        </p>
      </div>

      <div className="card">
        <h2>Question-by-Question Summary</h2>
        <p className="muted" style={{ fontSize: "0.9rem" }}>
          Summary of your answers ({result.correct_count} Correct, {result.wrong_count}{" "}
          Wrong, {result.skipped_count} Skipped). Correct answers are hidden.
        </p>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th style={{ width: "48px" }}>#</th>
                <th>Question</th>
                <th>Your Answer</th>
                <th style={{ width: "110px" }}>Status</th>
              </tr>
            </thead>
            <tbody>
              {result.questions.map((q) => (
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

      {pastResults.length > 1 && (
        <div className="card">
          <h2>All Your Exam Attempts ({pastResults.length})</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Attempt #</th>
                  <th>Exam</th>
                  <th>Score</th>
                  <th>%</th>
                  <th>Date</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {pastResults.map((p) => (
                  <tr key={p.attempt_id}>
                    <td>#{p.attempt_number}</td>
                    <td>{p.exam_name}</td>
                    <td>
                      <strong>
                        {p.score} / {p.total_questions}
                      </strong>
                    </td>
                    <td>{p.percentage_display}</td>
                    <td>{p.end_time_display}</td>
                    <td>
                      <div className="actions-row" style={{ gap: "0.4rem" }}>
                        <button
                          type="button"
                          className="btn btn-outline btn-sm"
                          disabled={p.attempt_id === result.attempt_id || loadingId === p.attempt_id}
                          onClick={() => handleViewAttempt(p.attempt_id)}
                        >
                          {p.attempt_id === result.attempt_id ? "Viewing" : "View"}
                        </button>
                        <button
                          type="button"
                          className="btn btn-outline btn-sm"
                          onClick={() =>
                            downloadAuthenticatedFile(
                              `/api/result/pdf?attempt_id=${p.attempt_id}`,
                              `exam_result_attempt${p.attempt_number}.pdf`
                            )
                          }
                        >
                          PDF
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Layout>
  );
}
