async function requestJson(url, options = {}) {
  const isFormData = options.body instanceof FormData;
  const headers = isFormData
    ? { ...(options.headers || {}) }
    : { "Content-Type": "application/json", ...(options.headers || {}) };

  const response = await fetch(url, {
    credentials: "include",
    ...options,
    headers,
  });

  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await response.json();
  }

  if (!response.ok) {
    const err = new Error(
      (data && (data.detail || data.message)) || `Request failed (${response.status})`
    );
    err.status = response.status;
    err.data = data;
    throw err;
  }

  return data;
}

export const studentApi = {
  getSession: () => requestJson("/api/session", { method: "GET" }),
  login: (studentId, dob) =>
    requestJson("/api/login", {
      method: "POST",
      body: JSON.stringify({ student_id: studentId, dob }),
    }),
  logout: () => requestJson("/api/logout", { method: "POST" }),
  acceptGuidelines: (accepted) =>
    requestJson("/api/guidelines/accept", {
      method: "POST",
      body: JSON.stringify({ accepted }),
    }),
  saveAnswer: (questionId, selectedOption) =>
    requestJson("/api/exam/answer", {
      method: "POST",
      body: JSON.stringify({ question_id: questionId, selected_option: selectedOption }),
    }),
  recordViolation: (eventType) =>
    requestJson("/api/exam/violation", {
      method: "POST",
      body: JSON.stringify({ event_type: eventType }),
    }),
  getExamStatus: () => requestJson("/api/exam/status", { method: "GET" }),
  submitExam: (reason = "manual") =>
    requestJson("/api/exam/submit", {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  getResult: (attemptId) =>
    requestJson(
      attemptId ? `/api/result?attempt_id=${encodeURIComponent(attemptId)}` : "/api/result",
      { method: "GET" }
    ),
};

export const adminApi = {
  getSession: () => requestJson("/api/admin/session", { method: "GET" }),
  login: (passcode) =>
    requestJson("/api/admin/login", {
      method: "POST",
      body: JSON.stringify({ passcode }),
    }),
  logout: () => requestJson("/api/admin/logout", { method: "POST" }),
  getDashboard: () => requestJson("/api/admin/dashboard", { method: "GET" }),
  getAttemptDetail: (attemptId) =>
    requestJson(`/api/admin/attempts/${attemptId}`, { method: "GET" }),
  getStudentHistory: (studentId) =>
    requestJson(`/api/admin/students/${encodeURIComponent(studentId)}/history`, {
      method: "GET",
    }),
  resetAttempt: (attemptId) =>
    requestJson(`/api/admin/attempts/${attemptId}/reset`, { method: "POST" }),
  getStudents: () => requestJson("/api/admin/students", { method: "GET" }),
  addStudent: (payload) =>
    requestJson("/api/admin/students", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteStudent: (studentId) =>
    requestJson(`/api/admin/students/${encodeURIComponent(studentId)}`, {
      method: "DELETE",
    }),
  setStudentExam: (studentId, examEnabled) =>
    requestJson(`/api/admin/students/${encodeURIComponent(studentId)}/exam`, {
      method: "PUT",
      body: JSON.stringify({ exam_enabled: examEnabled }),
    }),
  setStudentStatus: (studentId, isActive) =>
    requestJson(`/api/admin/students/${encodeURIComponent(studentId)}/status`, {
      method: "PUT",
      body: JSON.stringify({ is_active: isActive }),
    }),
  bulkSetExams: (studentIds, examEnabled) =>
    requestJson("/api/admin/exams/bulk", {
      method: "POST",
      body: JSON.stringify({ student_ids: studentIds, exam_enabled: examEnabled }),
    }),
  getExamConfigs: () => requestJson("/api/admin/exam-config", { method: "GET" }),
  saveExamConfig: (payload) =>
    requestJson("/api/admin/exam-config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getQuestions: () => requestJson("/api/admin/questions", { method: "GET" }),
  updateQuestion: (questionId, payload) =>
    requestJson(`/api/admin/questions/${questionId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  deleteQuestion: (questionId) =>
    requestJson(`/api/admin/questions/${questionId}`, {
      method: "DELETE",
    }),
  deleteAllQuestions: () =>
    requestJson("/api/admin/questions", {
      method: "DELETE",
    }),
  uploadQuestionsExcel: (file, replaceExisting = false) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("replace_existing", replaceExisting ? "true" : "false");
    return requestJson("/api/admin/questions/upload", {
      method: "POST",
      body: fd,
    });
  },
};
