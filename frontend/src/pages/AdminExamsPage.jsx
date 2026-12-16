import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Layout from "../components/Layout";
import AdminNav from "../components/AdminNav";
import { adminApi } from "../api";
import { extractSortedClasses } from "../utils/classSort";

export default function AdminExamsPage({ examTitle, onLogout, onUnauthorized }) {
  const [students, setStudents] = useState([]);
  const [configData, setConfigData] = useState(null);
  const [selectedConfigClass, setSelectedConfigClass] = useState("");
  const [examName, setExamName] = useState("General Assessment Exam");
  const [selectedChapters, setSelectedChapters] = useState([]);
  const [selectedSubTopics, setSelectedSubTopics] = useState([]);
  const [questionCount, setQuestionCount] = useState(10);
  const [configSaveStatus, setConfigSaveStatus] = useState("");

  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [busyId, setBusyId] = useState("");
  const countTimerRef = useRef(null);

  const applyConfigSelection = useCallback((cfgPayload, cls) => {
    if (countTimerRef.current) {
      clearTimeout(countTimerRef.current);
      countTimerRef.current = null;
    }
    const cfg = cfgPayload?.configs?.[cls];
    setSelectedConfigClass(cls);
    setExamName(cfg?.exam_name || "General Assessment Exam");
    setSelectedChapters(cfg?.chapters || []);
    setSelectedSubTopics(cfg?.sub_topics || []);
    setQuestionCount(cfg?.question_count || 10);
    setConfigSaveStatus("");
  }, []);

  const loadAll = useCallback(async () => {
    try {
      const [stuRes, cfgRes] = await Promise.all([
        adminApi.getStudents(),
        adminApi.getExamConfigs(),
      ]);
      setStudents(stuRes.students || []);
      setConfigData(cfgRes);

      const classes = extractSortedClasses(
        (cfgRes.classes || []).map((c) => ({ class_name: c }))
      );
      if (classes.length > 0) {
        const defaultCls = classes.includes("Class 5") ? "Class 5" : classes[0];
        applyConfigSelection(cfgRes, defaultCls);
      }
      setError("");
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized();
      } else {
        setError(err.message);
      }
    }
  }, [applyConfigSelection, onUnauthorized]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const configClassOptions = useMemo(
    () =>
      extractSortedClasses(
        (configData?.classes || []).map((c) => ({ class_name: c }))
      ),
    [configData]
  );

  const classTopics = configData?.topics_by_class?.[selectedConfigClass] || {
    chapters: [],
    sub_topics_by_chapter: {},
    all_sub_topics: [],
    total_active: 0,
  };

  const availableSubTopics = useMemo(() => {
    if (selectedChapters.length === 0) {
      return classTopics.all_sub_topics || [];
    }
    const set = new Set();
    for (const ch of selectedChapters) {
      const subs = classTopics.sub_topics_by_chapter?.[ch] || [];
      for (const s of subs) set.add(s);
    }
    return Array.from(set).sort((a, b) =>
      a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" })
    );
  }, [classTopics, selectedChapters]);

  const persistConfig = useCallback(
    async (cls, nextExamName, chapters, subTopics, qCount) => {
      if (!cls) return;
      const parsedCount = parseInt(qCount, 10);
      if (Number.isNaN(parsedCount) || parsedCount < 1) return;
      setConfigSaveStatus("Saving...");
      setError("");
      try {
        const res = await adminApi.saveExamConfig({
          class_name: cls,
          exam_name: (nextExamName || "").trim() || "General Assessment Exam",
          chapters,
          sub_topics: subTopics,
          question_count: parsedCount,
        });
        setConfigData((prev) =>
          prev
            ? {
                ...prev,
                configs: {
                  ...prev.configs,
                  [cls]: res.config,
                },
              }
            : prev
        );
        setConfigSaveStatus("Saved");
      } catch (err) {
        setConfigSaveStatus("");
        setError(err.message);
      }
    },
    []
  );

  useEffect(() => {
    return () => {
      if (countTimerRef.current) clearTimeout(countTimerRef.current);
    };
  }, []);

  function toggleChapter(ch) {
    const nextChapters = selectedChapters.includes(ch)
      ? selectedChapters.filter((x) => x !== ch)
      : [...selectedChapters, ch];

    let nextSubTopics = selectedSubTopics;
    if (nextChapters.length > 0) {
      const allowed = new Set();
      for (const c of nextChapters) {
        for (const s of classTopics.sub_topics_by_chapter?.[c] || []) {
          allowed.add(s);
        }
      }
      nextSubTopics = selectedSubTopics.filter((s) => allowed.has(s));
    }

    setSelectedChapters(nextChapters);
    setSelectedSubTopics(nextSubTopics);
    persistConfig(selectedConfigClass, examName, nextChapters, nextSubTopics, questionCount);
  }

  function clearChapters() {
    setSelectedChapters([]);
    persistConfig(selectedConfigClass, examName, [], selectedSubTopics, questionCount);
  }

  function toggleSubTopic(sub) {
    const nextSubTopics = selectedSubTopics.includes(sub)
      ? selectedSubTopics.filter((x) => x !== sub)
      : [...selectedSubTopics, sub];
    setSelectedSubTopics(nextSubTopics);
    persistConfig(selectedConfigClass, examName, selectedChapters, nextSubTopics, questionCount);
  }

  function clearSubTopics() {
    setSelectedSubTopics([]);
    persistConfig(selectedConfigClass, examName, selectedChapters, [], questionCount);
  }

  function scheduleSave(nextExamName, nextCount) {
    if (countTimerRef.current) clearTimeout(countTimerRef.current);
    const parsed = parseInt(nextCount, 10);
    if (!Number.isNaN(parsed) && parsed >= 1) {
      setConfigSaveStatus("Saving...");
      countTimerRef.current = setTimeout(() => {
        persistConfig(
          selectedConfigClass,
          nextExamName,
          selectedChapters,
          selectedSubTopics,
          parsed
        );
      }, 400);
    }
  }

  function handleQuestionCountChange(val) {
    setQuestionCount(val);
    scheduleSave(examName, val);
  }

  function handleExamNameChange(val) {
    setExamName(val);
    scheduleSave(val, questionCount);
  }

  const filteredStudents = useMemo(() => {
    if (!selectedConfigClass) return [];
    const q = search.trim().toLowerCase();
    return students.filter((s) => {
      const classOk = (s.class_name || "").trim() === selectedConfigClass;
      const searchOk =
        !q ||
        s.student_id.toLowerCase().includes(q) ||
        s.name.toLowerCase().includes(q);
      return classOk && searchOk;
    });
  }, [students, selectedConfigClass, search]);

  const stats = useMemo(() => {
    let hasExam = 0;
    let noExam = 0;
    let submitted = 0;
    for (const s of filteredStudents) {
      if (s.exam_enabled) hasExam += 1;
      else noExam += 1;
      if (s.attempt_status === "submitted") submitted += 1;
    }
    return {
      total: filteredStudents.length,
      hasExam,
      noExam,
      submitted,
    };
  }, [filteredStudents]);

  async function handleToggle(student) {
    const nextValue = !student.exam_enabled;
    setBusyId(student.student_id);
    setError("");
    setMsg("");
    try {
      await adminApi.setStudentExam(student.student_id, nextValue);
      setStudents((prev) =>
        prev.map((s) =>
          s.student_id === student.student_id
            ? { ...s, exam_enabled: nextValue }
            : s
        )
      );
      setMsg(
        nextValue
          ? `Exam assigned to ${student.name} (${student.student_id}).`
          : `Set No Exam for ${student.name} (${student.student_id}).`
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId("");
    }
  }

  async function handleBulk(examEnabled) {
    const ids = filteredStudents.map((s) => s.student_id);
    if (ids.length === 0) return;
    setBusyId("BULK");
    setError("");
    setMsg("");
    try {
      await adminApi.bulkSetExams(ids, examEnabled);
      const idSet = new Set(ids);
      setStudents((prev) =>
        prev.map((s) =>
          idSet.has(s.student_id) ? { ...s, exam_enabled: examEnabled } : s
        )
      );
      setMsg(
        examEnabled
          ? `Assigned exam to ${ids.length} student(s).`
          : `Set No Exam for ${ids.length} student(s).`
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId("");
    }
  }

  const savedConfig = configData?.configs?.[selectedConfigClass];

  return (
    <Layout title={examTitle} navLinks={<AdminNav onLogout={onLogout} />}>
      <div className="card">
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "1rem",
            flexWrap: "wrap",
          }}
        >
          <div>
            <h1>Exam Configuration</h1>
            <p className="muted" style={{ marginBottom: 0 }}>
              Select chapters, sub-topics, and number of random questions per student.
              Exam duration is fixed at <strong>20 minutes</strong>.
            </p>
          </div>
          <div className="actions-row" style={{ gap: "0.5rem" }}>
            {configSaveStatus && (
              <span className="badge badge-success">{configSaveStatus}</span>
            )}
            <span className="badge badge-neutral">Time Limit: 20 Minutes (Fixed)</span>
          </div>
        </div>

        {error && (
          <div className="alert alert-danger" style={{ marginTop: "1rem" }}>
            {error}
          </div>
        )}
        {msg && (
          <div className="alert alert-success" style={{ marginTop: "1rem" }}>
            {msg}
          </div>
        )}

        <div style={{ marginTop: "1rem" }}>
          <div className="grid-2">
            <div className="form-group">
              <label htmlFor="cfg_class">Class</label>
              <select
                id="cfg_class"
                value={selectedConfigClass}
                onChange={(e) => applyConfigSelection(configData, e.target.value)}
              >
                {configClassOptions.map((cls) => (
                  <option key={cls} value={cls}>
                    {cls}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label htmlFor="cfg_exam_name">Exam Name</label>
              <input
                type="text"
                id="cfg_exam_name"
                value={examName}
                onChange={(e) => handleExamNameChange(e.target.value)}
                placeholder="e.g., Unit Test 1"
              />
            </div>
            <div className="form-group">
              <label htmlFor="cfg_count">Number of Questions per Student</label>
              <input
                type="number"
                id="cfg_count"
                min={1}
                max={200}
                value={questionCount}
                onChange={(e) => handleQuestionCountChange(e.target.value)}
                required
              />
            </div>
          </div>

          <div className="form-group">
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                marginBottom: "0.4rem",
              }}
            >
              <label style={{ marginBottom: 0 }}>
                Chapters ({selectedChapters.length === 0 ? "All Chapters" : `${selectedChapters.length} selected`})
              </label>
              {selectedChapters.length > 0 && (
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={clearChapters}
                >
                  Use All Chapters
                </button>
              )}
            </div>
            {classTopics.chapters.length === 0 ? (
              <div className="muted" style={{ fontSize: "0.9rem" }}>
                No chapters uploaded for {selectedConfigClass || "this class"} yet.
              </div>
            ) : (
              <div className="actions-row" style={{ gap: "0.5rem" }}>
                {classTopics.chapters.map((ch) => (
                  <label
                    key={ch}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: "0.4rem",
                      padding: "0.35rem 0.7rem",
                      border: "1px solid var(--border)",
                      borderRadius: "6px",
                      background: selectedChapters.includes(ch)
                        ? "#eff6ff"
                        : "var(--surface-alt)",
                      fontWeight: 500,
                      margin: 0,
                      cursor: "pointer",
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={selectedChapters.includes(ch)}
                      onChange={() => toggleChapter(ch)}
                    />
                    {ch}
                  </label>
                ))}
              </div>
            )}
          </div>

          <div className="form-group">
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                marginBottom: "0.4rem",
              }}
            >
              <label style={{ marginBottom: 0 }}>
                Sub Topics ({selectedSubTopics.length === 0 ? "All Sub Topics" : `${selectedSubTopics.length} selected`})
              </label>
              {selectedSubTopics.length > 0 && (
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={clearSubTopics}
                >
                  Use All Sub Topics
                </button>
              )}
            </div>
            {availableSubTopics.length === 0 ? (
              <div className="muted" style={{ fontSize: "0.9rem" }}>
                No sub-topics found for the selected class/chapters.
              </div>
            ) : (
              <div className="actions-row" style={{ gap: "0.5rem" }}>
                {availableSubTopics.map((sub) => (
                  <label
                    key={sub}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: "0.4rem",
                      padding: "0.35rem 0.7rem",
                      border: "1px solid var(--border)",
                      borderRadius: "6px",
                      background: selectedSubTopics.includes(sub)
                        ? "#eff6ff"
                        : "var(--surface-alt)",
                      fontWeight: 500,
                      margin: 0,
                      cursor: "pointer",
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={selectedSubTopics.includes(sub)}
                      onChange={() => toggleSubTopic(sub)}
                    />
                    {sub}
                  </label>
                ))}
              </div>
            )}
          </div>

          <div className="muted" style={{ fontSize: "0.9rem", marginTop: "0.75rem" }}>
            Total active questions in {selectedConfigClass || "class"}:{" "}
            <strong>{classTopics.total_active}</strong>
            {savedConfig && (
              <>
                {" "}
                · Matching questions in pool:{" "}
                <strong>{savedConfig.matching_pool_count}</strong>
              </>
            )}
          </div>
        </div>
      </div>

      <div className="card">
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "1rem",
            flexWrap: "wrap",
          }}
        >
          <div>
            <h2>
              Select Students for {selectedConfigClass || "Selected Class"}
            </h2>
            <p className="muted" style={{ marginBottom: 0 }}>
              Showing only students in <strong>{selectedConfigClass || "this class"}</strong>.
              Select which students will give the exam.
            </p>
          </div>
          <div className="actions-row">
            <button
              type="button"
              className="btn btn-success btn-sm"
              disabled={busyId === "BULK" || filteredStudents.length === 0}
              onClick={() => handleBulk(true)}
            >
              Assign Exam to All ({selectedConfigClass})
            </button>
            <button
              type="button"
              className="btn btn-outline btn-sm"
              disabled={busyId === "BULK" || filteredStudents.length === 0}
              onClick={() => handleBulk(false)}
            >
              Set No Exam for All ({selectedConfigClass})
            </button>
          </div>
        </div>

        <div className="summary-grid" style={{ marginTop: "1rem", marginBottom: "1rem" }}>
          <div className="stat-box">
            <div className="stat-label">Students in {selectedConfigClass || "Class"}</div>
            <div className="stat-value">{stats.total}</div>
          </div>
          <div className="stat-box">
            <div className="stat-label">Will Give Exam</div>
            <div className="stat-value">{stats.hasExam}</div>
          </div>
          <div className="stat-box">
            <div className="stat-label">No Exam</div>
            <div className="stat-value">{stats.noExam}</div>
          </div>
          <div className="stat-box">
            <div className="stat-label">Already Submitted</div>
            <div className="stat-value">{stats.submitted}</div>
          </div>
        </div>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.75rem",
            flexWrap: "wrap",
            marginBottom: "0.85rem",
          }}
        >
          <strong className="muted">
            {selectedConfigClass || "Class"} Students ({filteredStudents.length})
          </strong>
          <div className="actions-row" style={{ gap: "0.5rem" }}>
            <input
              type="text"
              placeholder="Search ID or name..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ width: "220px" }}
            />
          </div>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th style={{ width: "64px" }}>Exam</th>
                <th>Student ID</th>
                <th>Name</th>
                <th>Class</th>
                <th>Exam Setting</th>
                <th>Past Exams / Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {filteredStudents.length === 0 ? (
                <tr>
                  <td colSpan={7} className="muted">
                    No students found in {selectedConfigClass || "the selected class"}.
                  </td>
                </tr>
              ) : (
                filteredStudents.map((s) => (
                  <tr key={s.student_id}>
                    <td>
                      <input
                        type="checkbox"
                        aria-label={`Give exam to ${s.name}`}
                        checked={Boolean(s.exam_enabled)}
                        disabled={!s.is_active || busyId === s.student_id}
                        onChange={() => handleToggle(s)}
                      />
                    </td>
                    <td>
                      <code>{s.student_id}</code>
                    </td>
                    <td>{s.name}</td>
                    <td>{s.class_name || "-"}</td>
                    <td>
                      {!s.is_active ? (
                        <span className="badge badge-danger">Left Institute</span>
                      ) : s.exam_enabled ? (
                        <span className="badge badge-success">Has Exam</span>
                      ) : (
                        <span className="badge badge-neutral">No Exam</span>
                      )}
                    </td>
                    <td>
                      {s.attempt_status === "in_progress" ? (
                        <span className="badge badge-warning">In Progress</span>
                      ) : s.completed_count > 0 ? (
                        <span className="badge badge-success">
                          {s.completed_count} Completed
                        </span>
                      ) : (
                        <span className="badge badge-neutral">0 Completed</span>
                      )}
                    </td>
                    <td>
                      <button
                        type="button"
                        className={`btn btn-sm ${
                          s.exam_enabled ? "btn-outline" : "btn-primary"
                        }`}
                        disabled={!s.is_active || busyId === s.student_id}
                        onClick={() => handleToggle(s)}
                      >
                        {!s.is_active
                          ? "Left Institute"
                          : s.exam_enabled
                          ? "Set No Exam"
                          : "Assign Exam"}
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
