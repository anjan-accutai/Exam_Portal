import React from "react";
import { Link } from "react-router-dom";
import Layout from "../components/Layout";
import { downloadAuthenticatedFile } from "../api";

export default function PendingPage({ session, onLogout }) {
  const {
    student,
    exam_title: examTitle,
    exam_name: examName,
    question_count,
    duration_minutes,
    state,
    past_results: pastResults = [],
  } = session;
  const hasNoExam = state === "no_exam";

  return (
    <Layout
      title={examTitle}
      navLinks={
        <>
          <span>
            {student.name} ({student.student_id})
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
            <h1>{hasNoExam ? "No Exam Assigned" : "Pending Exam"}</h1>
            <p className="muted" style={{ marginBottom: 0 }}>
              Welcome, <strong>{student.name}</strong> ({student.student_id}
              {student.class_name ? ` · ${student.class_name}` : ""}).
            </p>
          </div>
          {hasNoExam ? (
            <span className="badge badge-neutral">No Exam</span>
          ) : (
            <span className="badge badge-warning">Pending</span>
          )}
        </div>

        <hr style={{ border: 0, borderTop: "1px solid var(--border)", margin: "1.25rem 0" }} />

        {hasNoExam ? (
          <>
            <p className="muted">
              You currently have no exams assigned. Please check back later or contact your
              teacher/admin if you believe this is an error.
            </p>
            <div className="actions-row">
              <button type="button" className="btn btn-outline" onClick={onLogout}>
                Log out
              </button>
            </div>
          </>
        ) : (
          <>
            <h2>{examName || examTitle}</h2>
            <div className="summary-grid">
              <div className="stat-box">
                <div className="stat-label">Questions</div>
                <div className="stat-value">{question_count} MCQs</div>
              </div>
              <div className="stat-box">
                <div className="stat-label">Time Limit</div>
                <div className="stat-value">{duration_minutes} Minutes</div>
              </div>
              <div className="stat-box">
                <div className="stat-label">Attempts Allowed</div>
                <div className="stat-value">1 Attempt</div>
              </div>
            </div>

            <p className="muted">
              Click <strong>Open exam</strong> to read the exam guidelines. Your 20-minute timer
              will only begin after you accept the guidelines.
            </p>

            <div className="actions-row">
              <Link to="/guidelines" className="btn btn-primary">
                Open exam
              </Link>
              <button type="button" className="btn btn-outline" onClick={onLogout}>
                Log out
              </button>
            </div>
          </>
        )}
      </div>

      {pastResults.length > 0 && (
        <div className="card">
          <h2>Past Exam Results ({pastResults.length})</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Attempt #</th>
                  <th>Exam</th>
                  <th>Score</th>
                  <th>%</th>
                  <th>Date</th>
                  <th>PDF</th>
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
                        Download PDF
                      </button>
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
