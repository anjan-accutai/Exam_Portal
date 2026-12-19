import React, { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import Layout from "../components/Layout";
import { adminApi } from "../api";
import { useAuth } from "../context/AuthContext";

export default function AdminLoginPage({ examTitle, onLoginSuccess }) {
  const { signInWithPassword, signOut, isConfigured } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const displayedError = error || location.state?.authError || "";

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await signInWithPassword(email, password);
      const res = await adminApi.getSession();
      if (!res?.authenticated) {
        await signOut();
        setError("This account does not have admin privileges.");
        return;
      }
      onLoginSuccess();
    } catch (err) {
      await signOut();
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
          Sign in with your administrator Supabase account to manage students, questions, and exam results.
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
            <label htmlFor="admin_email">Admin Email</label>
            <input
              type="email"
              id="admin_email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="admin@example.com"
              required
              autoComplete="email"
              autoFocus
            />
          </div>

          <div className="form-group">
            <label htmlFor="admin_password">Password</label>
            <input
              type="password"
              id="admin_password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              required
              autoComplete="current-password"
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
