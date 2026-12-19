import React, { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { adminApi, studentApi } from "./api";
import ProtectedRoute from "./components/ProtectedRoute";
import { AuthProvider, useAuth } from "./context/AuthContext";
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

function StudentRouter({ session, setSession, authError }) {
  const { signOut } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    document.title = "Accutai Exam Portal";
  }, []);

  async function handleLogout() {
    await signOut();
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
              externalError={authError}
              onLoginSuccess={handleLoginSuccess}
            />
          )
        }
      />

      <Route
        element={
          <ProtectedRoute
            allowedRoles={["student"]}
            redirectTo="/"
            loadingLabel="Loading exam portal..."
          />
        }
      >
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
      </Route>

      <Route
        path="*"
        element={<Navigate to={defaultStudentRoute()} replace />}
      />
    </Routes>
  );
}

function AdminRouter({ examTitle }) {
  const { session: supaSession, role, loading: authLoading, signOut } = useAuth();
  const [adminAuth, setAdminAuth] = useState(null);
  const navigate = useNavigate();

  useEffect(() => {
    document.title = "Accutai Exam Portal (Admin)";
  }, []);

  const checkAdminSession = useCallback(async () => {
    if (authLoading) return;
    if (!supaSession || role !== "admin") {
      setAdminAuth(false);
      return;
    }
    try {
      const res = await adminApi.getSession();
      setAdminAuth(Boolean(res.authenticated));
    } catch (_err) {
      setAdminAuth(false);
    }
  }, [authLoading, supaSession, role]);

  useEffect(() => {
    checkAdminSession();
  }, [checkAdminSession]);

  async function handleAdminLogout() {
    await signOut();
    setAdminAuth(false);
    navigate("/admin/login");
  }

  async function handleUnauthorized() {
    await signOut();
    setAdminAuth(false);
    navigate("/admin/login");
  }

  if (authLoading || adminAuth === null) {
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
        element={
          <ProtectedRoute
            allowedRoles={["admin"]}
            redirectTo="/admin/login"
            loadingLabel="Loading admin portal..."
          />
        }
      >
        <Route
          path="/"
          element={
            adminAuth ? (
              <AdminDashboardPage
                examTitle={examTitle}
                onLogout={handleAdminLogout}
                onUnauthorized={handleUnauthorized}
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
                onUnauthorized={handleUnauthorized}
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
                onUnauthorized={handleUnauthorized}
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
                onUnauthorized={handleUnauthorized}
              />
            ) : (
              <Navigate to="/admin/login" replace />
            )
          }
        />
      </Route>

      <Route path="*" element={<Navigate to="/admin" replace />} />
    </Routes>
  );
}

function AppShell() {
  const { session: supaSession, role, loading: authLoading, signOut } = useAuth();
  const [session, setSession] = useState(null);
  const [authError, setAuthError] = useState("");

  const refreshSession = useCallback(async () => {
    if (authLoading) return;
    if (!supaSession || role === "admin") {
      setSession({
        authenticated: false,
        state: "unauthenticated",
        exam_title: "General Assessment Exam",
      });
      return;
    }
    try {
      setAuthError("");
      const data = await studentApi.getSession();
      setSession(data);
    } catch (err) {
      if (err.status === 403) {
        await signOut();
        setAuthError(err.message);
      }
      setSession({
        authenticated: false,
        state: "unauthenticated",
        exam_title: "General Assessment Exam",
      });
    }
  }, [authLoading, supaSession, role, signOut]);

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
          authLoading || session === null ? (
            <div className="container container-narrow">
              <div className="card">Loading exam portal...</div>
            </div>
          ) : (
            <StudentRouter
              session={session}
              setSession={setSession}
              authError={authError}
            />
          )
        }
      />
    </Routes>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <AppShell />
      </BrowserRouter>
    </AuthProvider>
  );
}
