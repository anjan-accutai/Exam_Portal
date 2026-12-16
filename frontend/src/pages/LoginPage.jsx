import React, { useState } from "react";
import { Link } from "react-router-dom";
import Layout from "../components/Layout";
import { studentApi } from "../api";

export default function LoginPage({ examTitle, onLoginSuccess }) {
  const [studentId, setStudentId] = useState("");
  const [dob, setDob] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const data = await studentApi.login(studentId, dob);
      onLoginSuccess(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Layout
      title={examTitle}
      narrow
      navLinks={<Link to="/admin">Admin</Link>}
    >
      <div className="card">
        <h1>Student Login</h1>
        <p className="muted">
          Enter your registered Student ID and Date of Birth to access your exam.
        </p>

        {error && (
          <div className="alert alert-danger" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label htmlFor="student_id">Student ID</label>
            <input
              type="text"
              id="student_id"
              value={studentId}
              onChange={(e) => setStudentId(e.target.value)}
              placeholder="e.g., 1050123456"
              required
              autoComplete="off"
            />
          </div>

          <div className="form-group">
            <label htmlFor="dob">Date of Birth</label>
            <input
              type="date"
              id="dob"
              value={dob}
              onChange={(e) => setDob(e.target.value)}
              required
            />
          </div>

          <button
            type="submit"
            className="btn btn-primary"
            style={{ width: "100%" }}
            disabled={submitting}
          >
            {submitting ? "Verifying..." : "Continue"}
          </button>
        </form>
      </div>
    </Layout>
  );
}
