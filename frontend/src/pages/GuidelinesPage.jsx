import React, { useState } from "react";
import { Link } from "react-router-dom";
import Layout from "../components/Layout";
import { studentApi } from "../api";

export default function GuidelinesPage({ session, onExamStarted, onLogout }) {
  const { student, exam_title: examTitle, guidelines = [] } = session;
  const [accepted, setAccepted] = useState(false);
  const [error, setError] = useState("");
  const [starting, setStarting] = useState(false);

  async function handleStart(e) {
    e.preventDefault();
    if (!accepted) return;
    setError("");
    setStarting(true);
    try {
      const nextSession = await studentApi.acceptGuidelines(true);
      onExamStarted(nextSession);
    } catch (err) {
      setError(err.message);
      setStarting(false);
    }
  }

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
        <h1>Exam Guidelines</h1>
        <p className="muted">
          Please read all rules carefully before starting. Your 20-minute timer starts as soon as
          you press <strong>Accept and start exam</strong>.
        </p>

        {error && (
          <div className="alert alert-danger" role="alert">
            {error}
          </div>
        )}

        <ol className="guidelines-list">
          {guidelines.map((item, idx) => (
            <li key={idx}>{item}</li>
          ))}
        </ol>

        <form onSubmit={handleStart}>
          <div
            className="checkbox-row"
            onClick={(e) => {
              if (e.target.tagName !== "INPUT" && e.target.tagName !== "LABEL") {
                setAccepted((prev) => !prev);
              }
            }}
          >
            <input
              type="checkbox"
              id="accepted_guidelines"
              checked={accepted}
              onChange={(e) => setAccepted(e.target.checked)}
            />
            <label htmlFor="accepted_guidelines">
              I have read and understood the guidelines
            </label>
          </div>

          <div className="actions-row">
            <button
              type="submit"
              className="btn btn-success"
              disabled={!accepted || starting}
            >
              {starting ? "Starting..." : "Accept and start exam"}
            </button>
            <Link to="/pending" className="btn btn-outline">
              Back
            </Link>
          </div>
        </form>
      </div>
    </Layout>
  );
}
