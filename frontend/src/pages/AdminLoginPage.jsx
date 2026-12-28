import React, { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import Layout from "../components/Layout";
import { adminApi } from "../api";

export default function AdminLoginPage({ examTitle, onLoginSuccess }) {
  const location = useLocation();
  const [passcode, setPasscode] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const displayedError = error || location.state?.authError || "";

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await adminApi.login(passcode);
      onLoginSuccess();
    } catch (err) {
      setError(err.message || "Admin sign in failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <Layout
      title={examTitle}
      narrow
      navLinks={<Link to="/">Student Login</Link>}
    >
      <div className="card">
        <h1>Admin Login</h1>
        <p className="muted">
          Enter the admin passcode to manage students, questions, and exam results.
        </p>

        {displayedError && (
          <div className="alert alert-danger" role="alert">
            {displayedError}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label htmlFor="passcode">Admin Passcode</label>
            <input
              type="password"
              id="passcode"
              value={passcode}
              onChange={(e) => setPasscode(e.target.value)}
              placeholder="Enter admin passcode"
              required
              autoComplete="current-password"
              autoFocus
            />
          </div>

          <button
            type="submit"
            className="btn btn-navy"
            style={{ width: "100%" }}
            disabled={loading}
          >
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>
      </div>
    </Layout>
  );
}
