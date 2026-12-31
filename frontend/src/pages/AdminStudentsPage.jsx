import React, { useCallback, useEffect, useMemo, useState } from "react";
import Layout from "../components/Layout";
import AdminNav from "../components/AdminNav";
import { adminApi } from "../api";
import { extractSortedClasses } from "../utils/classSort";
import { matchesStudentQuery } from "../utils/studentSearch";

export default function AdminStudentsPage({ examTitle, onLogout, onUnauthorized }) {
  const [students, setStudents] = useState([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [classFilter, setClassFilter] = useState("ALL");
  const [enrollmentFilter, setEnrollmentFilter] = useState("ALL");
  const [busyStatusId, setBusyStatusId] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [dob, setDob] = useState("");
  const [className, setClassName] = useState("");
  const [board, setBoard] = useState("");
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const loadStudents = useCallback(async () => {
    try {
      const res = await adminApi.getStudents();
      setStudents(res.students || []);
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized();
      } else {
        setError(err.message);
      }
    }
  }, [onUnauthorized]);

  useEffect(() => {
    loadStudents();
  }, [loadStudents]);

  async function handleAddStudent(e) {
    e.preventDefault();
    setError("");
    setMsg("");
    try {
      const res = await adminApi.addStudent({
        name,
        email,
        phone,
        dob,
        class_name: className,
        board,
      });
      setMsg(`Added student ${res.student?.name || name} — Generated Student ID: ${res.student_id}`);
      setName("");
      setEmail("");
      setPhone("");
      setDob("");
      setClassName("");
      setBoard("");
      loadStudents();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDeleteStudent(id) {
    if (!window.confirm(`Delete student ${id} and any associated attempt?`)) return;
    setError("");
    setMsg("");
    try {
      await adminApi.deleteStudent(id);
      setMsg(`Student ${id} removed.`);
      loadStudents();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleToggleStatus(student) {
    const nextActive = !student.is_active;
    setBusyStatusId(student.student_id);
    setError("");
    setMsg("");
    try {
      await adminApi.setStudentStatus(student.student_id, nextActive);
      setMsg(
        `${student.name} (${student.student_id}) marked as ${
          nextActive ? "Currently Studying" : "Left Institute"
        }.`
      );
      loadStudents();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyStatusId("");
    }
  }

  const classOptions = useMemo(() => extractSortedClasses(students), [students]);

  const filteredStudents = useMemo(() => {
    return students.filter((s) => {
      if (!matchesStudentQuery(s, searchQuery)) {
        return false;
      }
      if (classFilter !== "ALL" && (s.class_name || "").trim() !== classFilter) {
        return false;
      }
      if (enrollmentFilter === "STUDYING" && !s.is_active) {
        return false;
      }
      if (enrollmentFilter === "LEFT" && s.is_active) {
        return false;
      }
      return true;
    });
  }, [students, searchQuery, classFilter, enrollmentFilter]);

  return (
    <Layout title={examTitle} navLinks={<AdminNav onLogout={onLogout} />}>
      <div className="card">
        <h1>Manage Students</h1>
        <p className="muted">
          All 6 fields are required. Student ID is auto-generated starting with{" "}
          <code>1050</code> followed by 6 unique random digits.
        </p>

        {error && <div className="alert alert-danger">{error}</div>}
        {msg && <div className="alert alert-success">{msg}</div>}

        <form onSubmit={handleAddStudent}>
          <div className="grid-2">
            <div className="form-group">
              <label htmlFor="s_name">Full Name</label>
              <input
                type="text"
                id="s_name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g., Priya Nair"
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="s_email">Email</label>
              <input
                type="email"
                id="s_email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="e.g., priya@example.com"
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="s_phone">Phone Number</label>
              <input
                type="tel"
                id="s_phone"
                inputMode="numeric"
                maxLength={10}
                pattern="\d{10}"
                title="Enter a 10-digit phone number"
                value={phone}
                onChange={(e) => setPhone(e.target.value.replace(/\D/g, "").slice(0, 10))}
                placeholder="e.g., 9876543210"
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="s_dob">Date of Birth</label>
              <input
                type="date"
                id="s_dob"
                value={dob}
                onChange={(e) => setDob(e.target.value)}
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="s_class">Class</label>
              <input
                type="text"
                id="s_class"
                list="class-suggestions"
                value={className}
                onChange={(e) => setClassName(e.target.value)}
                placeholder="e.g., Class 5"
                required
              />
              <datalist id="class-suggestions">
                <option value="Class 5" />
                <option value="Class 6" />
                <option value="Class 7" />
                <option value="Class 8" />
                <option value="Class 9" />
                <option value="Class 10" />
                <option value="Class 11" />
                <option value="Class 12" />
              </datalist>
            </div>
            <div className="form-group">
              <label htmlFor="s_board">Board</label>
              <select
                id="s_board"
                value={board}
                onChange={(e) => setBoard(e.target.value)}
                required
              >
                <option value="">Select Board</option>
                <option value="ICSE">ICSE</option>
                <option value="CBSE">CBSE</option>
              </select>
            </div>
          </div>
          <button type="submit" className="btn btn-primary">
            Add Student
          </button>
        </form>
      </div>

      <div className="card">
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.75rem",
            flexWrap: "wrap",
            marginBottom: "0.75rem",
          }}
        >
          <h2 style={{ marginBottom: 0 }}>
            Registered Students ({filteredStudents.length})
          </h2>
          <div className="actions-row" style={{ gap: "0.5rem", flexWrap: "wrap" }}>
            <input
              type="text"
              aria-label="Search Students"
              placeholder="Search name, ID, phone, email"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{ width: "auto", minWidth: "230px" }}
            />
            {searchQuery.trim() ? (
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => setSearchQuery("")}
              >
                Clear
              </button>
            ) : null}
            <select
              aria-label="Filter Students by Class"
              value={classFilter}
              onChange={(e) => setClassFilter(e.target.value)}
              style={{ width: "auto", minWidth: "150px" }}
            >
              <option value="ALL">All Classes</option>
              {classOptions.map((cls) => (
                <option key={cls} value={cls}>
                  {cls}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter Students by Institute Status"
              value={enrollmentFilter}
              onChange={(e) => setEnrollmentFilter(e.target.value)}
              style={{ width: "auto", minWidth: "165px" }}
            >
              <option value="ALL">All Students</option>
              <option value="STUDYING">Currently Studying</option>
              <option value="LEFT">Left Institute</option>
            </select>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Student ID</th>
                <th>Name</th>
                <th>Email</th>
                <th>Number</th>
                <th>Date of Birth</th>
                <th>Class</th>
                <th>Board</th>
                <th>Institute Status</th>
                <th>Exam Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {filteredStudents.length === 0 ? (
                <tr>
                  <td colSpan={10} className="muted">
                    No students found.
                  </td>
                </tr>
              ) : (
                filteredStudents.map((s) => (
                  <tr key={s.student_id}>
                    <td>
                      <code>{s.student_id}</code>
                    </td>
                    <td>{s.name}</td>
                    <td>{s.email || "-"}</td>
                    <td>{s.phone || "-"}</td>
                    <td>{s.dob}</td>
                    <td>{s.class_name || "-"}</td>
                    <td>{s.board || "-"}</td>
                    <td>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={Boolean(s.is_active)}
                        aria-label={`Toggle institute status for ${s.name}`}
                        className={`status-toggle ${s.is_active ? "is-active" : "is-left"}`}
                        disabled={busyStatusId === s.student_id}
                        onClick={() => handleToggleStatus(s)}
                      >
                        <span className="status-track">
                          <span className="status-thumb" />
                        </span>
                        <span
                          className={`badge ${
                            s.is_active ? "badge-success" : "badge-danger"
                          }`}
                        >
                          {s.is_active ? "Studying" : "Left Institute"}
                        </span>
                      </button>
                    </td>
                    <td>
                      {s.attempt_status === "in_progress" ? (
                        <span className="badge badge-warning">In Progress</span>
                      ) : s.completed_count > 0 ? (
                        <span className="badge badge-success">
                          {s.completed_count} Completed
                        </span>
                      ) : s.exam_enabled ? (
                        <span className="badge badge-neutral">Pending</span>
                      ) : (
                        <span className="badge badge-neutral">No Exam</span>
                      )}
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        onClick={() => handleDeleteStudent(s.student_id)}
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </Layout>
  );
}
