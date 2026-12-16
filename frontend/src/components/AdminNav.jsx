import React from "react";
import { Link } from "react-router-dom";

export default function AdminNav({ onLogout }) {
  return (
    <>
      <Link to="/admin">Results</Link>
      <Link to="/admin/students">Students</Link>
      <Link to="/admin/exams">Exams</Link>
      <Link to="/admin/questions">Question Bank</Link>
      <button type="button" className="link-btn" onClick={onLogout}>
        Log out
      </button>
    </>
  );
}
