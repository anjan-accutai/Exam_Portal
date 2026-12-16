import React, { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { adminApi, studentApi } from "./api";
import AdminDashboardPage from "./pages/AdminDashboardPage";
import AdminExamsPage from "./pages/AdminExamsPage";
import AdminLoginPage from "./pages/AdminLoginPage";
import AdminQuestionsPage from "./pages/AdminQuestionsPage";
import AdminStudentsPage from "./pages/AdminStudentsPage";
import ExamPage from "./pages/ExamPage";
import GuidelinesPage from "./pages/GuidelinesPage";
import LoginPage from "./pages/LoginPage";
import PendingPage from "./pages/PendingPage";
import ResultPage from "./pages/ResultPage";

function StudentRouter({ session, setSession, refreshSession }) {
  const navigate = useNavigate();

  useEffect(() => {
    document.title = "Accutai Exam Portal";
  }, []);

  async function handleLogout() {
    await studentApi.logout();
    setSession({
      authenticated: false,
      state: "unauthenticated",
      exam_title: session.exam_title,
    });
    navigate("/");
  }

  function handleLoginSuccess(nextSession) {
    setSession(nextSession);
    if (nextSession.state === "in_progress") navigate("/exam");
    else if (nextSession.state === "submitted") navigate("/result");
    else navigate("/pending");
  }

  function handleExamStarted(nextSession) {
    setSession(nextSession);
    if (nextSession.state === "submitted") navigate("/result");
    else navigate("/exam");
  }

  function handleSubmitted(result, pastResults) {
    setSession((prev) => ({
      ...prev,
      state: "submitted",
      result,
      past_results: pastResults || prev.past_results || [],
    }));
    navigate("/result");
  }

  function handleSelectResult(nextResult, nextPastResults) {
    setSession((prev) => ({
      ...prev,
      result: nextResult,
      past_results: nextPastResults || prev.past_results || [],
    }));
  }

  const state = session.state;

  function defaultStudentRoute() {
    if (!session.authenticated || state === "unauthenticated") return "/";
    if (state === "in_progress") return "/exam";
    if (state === "submitted") return "/result";
    return "/pending";
  }

  return (
    <Routes>
      <Route
        path="/"
        element={
          session.authenticated ? (
            <Navigate to={defaultStudentRoute()} replace />
          ) : (
            <LoginPage
              examTitle={session.exam_title}
              onLoginSuccess={handleLoginSuccess}
            />
          )
        }
      />
      <Route
        path="/pending"
        element={
          state === "pending" || state === "no_exam" ? (
            <PendingPage session={session} onLogout={handleLogout} />
          ) : (
            <Navigate to={defaultStudentRoute()} replace />
          )
        }
      />
      <Route
        path="/guidelines"
        element={
          state === "pending" ? (
            <GuidelinesPage
              session={session}
              onExamStarted={handleExamStarted}
              onLogout={handleLogout}
            />
          ) : (
            <Navigate to={defaultStudentRoute()} replace />
          )
        }
      />
      <Route
        path="/exam"
        element={
          state === "in_progress" ? (
            <ExamPage session={session} onSubmitted={handleSubmitted} />
          ) : (
            <Navigate to={defaultStudentRoute()} replace />
          )
        }
      />
      <Route
        path="/result"
        element={
          state === "submitted" ? (
            <ResultPage
              examTitle={session.exam_title}
              result={session.result}
              pastResults={session.past_results || []}
              onSelectResult={handleSelectResult}
              onLogout={handleLogout}
            />
          ) : (
            <Navigate to={defaultStudentRoute()} replace />
          )
        }
      />
      <Route
        path="*"
        element={<Navigate to={defaultStudentRoute()} replace />}
      />
    </Routes>
  );
}

function AdminRouter({ examTitle }) {
  const [adminAuth, setAdminAuth] = useState(null);
  const navigate = useNavigate();

  useEffect(() => {
    document.title = "Accutai Exam Portal (Admin)";
  }, []);

  const checkAdminSession = useCallback(async () => {
    try {
      const res = await adminApi.getSession();
      setAdminAuth(Boolean(res.authenticated));
    } catch (_err) {
      setAdminAuth(false);
    }
  }, []);

  useEffect(() => {
    checkAdminSession();
  }, [checkAdminSession]);

  async function handleAdminLogout() {
    await adminApi.logout();
    setAdminAuth(false);
    navigate("/admin/login");
  }

  if (adminAuth === null) {
    return (
      <div className="container container-narrow">
        <div className="card">Loading admin portal...</div>
      </div>
    );
  }

  return (
    <Routes>
      <Route
        path="/login"
        element={
          adminAuth ? (
            <Navigate to="/admin" replace />
          ) : (
            <AdminLoginPage
              examTitle={examTitle}
              onLoginSuccess={() => {
                setAdminAuth(true);
                navigate("/admin");
              }}
            />
          )
        }
      />
      <Route
        path="/"
        element={
          adminAuth ? (
            <AdminDashboardPage
              examTitle={examTitle}
              onLogout={handleAdminLogout}
              onUnauthorized={() => setAdminAuth(false)}
            />
          ) : (
            <Navigate to="/admin/login" replace />
          )
        }
      />
      <Route
        path="/students"
        element={
          adminAuth ? (
            <AdminStudentsPage
              examTitle={examTitle}
              onLogout={handleAdminLogout}
              onUnauthorized={() => setAdminAuth(false)}
            />
          ) : (
            <Navigate to="/admin/login" replace />
          )
        }
      />
      <Route
        path="/exams"
        element={
          adminAuth ? (
            <AdminExamsPage
              examTitle={examTitle}
              onLogout={handleAdminLogout}
              onUnauthorized={() => setAdminAuth(false)}
            />
          ) : (
            <Navigate to="/admin/login" replace />
          )
        }
      />
      <Route
        path="/questions"
        element={
          adminAuth ? (
            <AdminQuestionsPage
              examTitle={examTitle}
              onLogout={handleAdminLogout}
              onUnauthorized={() => setAdminAuth(false)}
            />
          ) : (
            <Navigate to="/admin/login" replace />
          )
        }
      />
      <Route path="*" element={<Navigate to="/admin" replace />} />
    </Routes>
  );
}

function AppShell() {
  const [session, setSession] = useState(null);

  const refreshSession = useCallback(async () => {
    try {
      const data = await studentApi.getSession();
      setSession(data);
    } catch (_err) {
      setSession({
        authenticated: false,
        state: "unauthenticated",
        exam_title: "General Assessment Exam",
      });
    }
  }, []);

  useEffect(() => {
    refreshSession();
  }, [refreshSession]);

  const examTitle = session?.exam_title || "General Assessment Exam";

  return (
    <Routes>
      <Route path="/admin/*" element={<AdminRouter examTitle={examTitle} />} />
      <Route
        path="/*"
        element={
          session === null ? (
            <div className="container container-narrow">
              <div className="card">Loading exam portal...</div>
            </div>
          ) : (
            <StudentRouter
              session={session}
              setSession={setSession}
              refreshSession={refreshSession}
            />
          )
        }
      />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppShell />
    </BrowserRouter>
  );
}
