import React, { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import Layout from "../components/Layout";
import { studentApi } from "../api";
import { useAuth } from "../context/AuthContext";

export default function LoginPage({ examTitle, externalError = "", onLoginSuccess }) {
  const { signInWithPassword, signOut, isConfigured } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const displayedError = error || externalError || location.state?.authError || "";

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await signInWithPassword(email, password);
      const nextSession = await studentApi.getSession();
      if (!nextSession?.authenticated) {
        await signOut();
        setError(nextSession?.detail || "Unable to verify student session.");
        return;
      }
      onLoginSuccess(nextSession);
    } catch (err) {
      await signOut();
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
          Sign in with your registered email and password to access your exam.
        </p>

        {!isConfigured && (
          <div className="alert alert-warning" role="status">
            Supabase Auth is not configured yet. Copy <code>frontend/.env.example</code> to{" "}
            <code>frontend/.env.local</code> and add your Supabase URL and publishable key.
          </div>
        )}

        {displayedError && (
          <div className="alert alert-danger" role="alert">
            {displayedError}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label htmlFor="student_email">Email</label>
            <input
              type="email"
              id="student_email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="student@example.com"
              required
              autoComplete="email"
              autoFocus
            />
          </div>

          <div className="form-group">
            <label htmlFor="student_password">Password</label>
            <input
              type="password"
              id="student_password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              required
              autoComplete="current-password"
            />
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
