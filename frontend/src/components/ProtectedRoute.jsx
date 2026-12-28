import React from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function ProtectedRoute({
  allowedRoles,
  isAuthenticated = false,
  redirectTo = "/",
  loadingLabel = "Checking authentication...",
  children,
}) {
  const { session, role, loading } = useAuth();
  const location = useLocation();

  if (loading && !isAuthenticated) {
    return (
      <div className="container container-narrow">
        <div className="card">{loadingLabel}</div>
      </div>
    );
  }

  if (!isAuthenticated && !session) {
    return <Navigate to={redirectTo} state={{ from: location }} replace />;
  }

  if (session && allowedRoles && allowedRoles.length > 0 && !allowedRoles.includes(role)) {
    const fallbackRoute = role === "admin" ? "/admin" : "/";
    return (
      <Navigate
        to={fallbackRoute}
        state={{ from: location, authError: "You do not have permission to access that page." }}
        replace
      />
    );
  }

  return children || <Outlet />;
}
