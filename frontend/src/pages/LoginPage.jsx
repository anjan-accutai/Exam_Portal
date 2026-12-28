import React, { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import Layout from "../components/Layout";
import { studentApi } from "../api";

export default function LoginPage({ examTitle, externalError = "", onLoginSuccess }) {
  const location = useLocation();
  const [studentId, setStudentId] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const displayedError = error || externalError || location.state?.authError || "";

  function handlePasswordChange(e) {
    const digitsOnly = e.target.value.replace(/\D/g, "").slice(0, 8);
    setPassword(digitsOnly);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");

    if (!/^\d{8}$/.test(password)) {
      setError("Enter your 8-digit password with no spaces or special characters (like / or .).");
      return;
    }

    setSubmitting(true);
    try {
      const nextSession = await studentApi.login(studentId.trim().toUpperCase(), password);
      if (!nextSession?.authenticated) {
        setError(nextSession?.detail || "Unable to verify student session.");
        return;
      }
      onLoginSuccess(nextSession);
    } catch (err) {
      setError(err.message || "Sign in failed.");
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
          Sign in with your Student ID and Password to access your exam.
        </p>

        {displayedError && (
          <div className="alert alert-danger" role="alert">
            {displayedError}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label htmlFor="student_id">Student ID</label>
            <input
              type="text"
              id="student_id"
              value={studentId}
              onChange={(e) => setStudentId(e.target.value.toUpperCase())}
              placeholder="e.g., 1050123456"
              required
              autoComplete="username"
              autoFocus
            />
          </div>

          <div className="form-group">
            <label htmlFor="student_password">Password</label>
            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <input
                type={showPassword ? "text" : "password"}
                id="student_password"
                inputMode="numeric"
                maxLength={8}
                value={password}
                onChange={handlePasswordChange}
                placeholder="Enter your password"
                required
                autoComplete="current-password"
              />
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? "Hide" : "Show"}
              </button>
            </div>
          </div>

          <button
            type="submit"
            className="btn btn-primary"
            style={{ width: "100%" }}
            disabled={submitting}
          >
            {submitting ? "Signing in..." : "Continue"}
          </button>
        </form>
      </div>
    </Layout>
  );
}
