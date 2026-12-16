import React, { useCallback, useEffect, useRef, useState } from "react";
import Layout from "../components/Layout";
import { studentApi } from "../api";

function formatMMSS(sec) {
  const safe = Math.max(0, sec);
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export default function ExamPage({ session, onSubmitted }) {
  const { student, exam_title: examTitle, attempt } = session;
  const maxViolations = attempt.max_violations || 3;
  const totalQuestions = attempt.total_questions || session.questions.length;

  const [questions, setQuestions] = useState(session.questions || []);
  const [saveStatus, setSaveStatus] = useState(() => {
    const initial = {};
    (session.questions || []).forEach((q) => {
      initial[q.question_id] = q.selected_option ? "Saved" : "Not answered";
    });
    return initial;
  });
  const [remainingSeconds, setRemainingSeconds] = useState(attempt.remaining_seconds || 0);
  const [violationCount, setViolationCount] = useState(attempt.violation_count || 0);
  const [warningModal, setWarningModal] = useState(null);
  const [submitModalOpen, setSubmitModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const targetEndMsRef = useRef(Date.now() + (attempt.remaining_seconds || 0) * 1000);
  const isSubmittingRef = useRef(false);
  const isUnloadingRef = useRef(false);
  const isAwayRef = useRef(false);
  const lastViolationMsRef = useRef(0);

  const finishWithResult = useCallback(
    (result, pastResults) => {
      isSubmittingRef.current = true;
      onSubmitted(result, pastResults);
    },
    [onSubmitted]
  );

  const handleExamSubmit = useCallback(
    async (reason) => {
      if (isSubmittingRef.current) return;
      isSubmittingRef.current = true;
      setSubmitting(true);
      try {
        const res = await studentApi.submitExam(reason);
        if (res && res.result) {
          onSubmitted(res.result, res.past_results);
        }
      } catch (err) {
        if (err.data && err.data.result) {
          onSubmitted(err.data.result, err.data.past_results);
        } else {
          isSubmittingRef.current = false;
          setSubmitting(false);
        }
      }
    },
    [onSubmitted]
  );

  const syncWithServer = useCallback(async () => {
    if (isSubmittingRef.current) return;
    try {
      const data = await studentApi.getExamStatus();
      if (data.status === "submitted" && data.result) {
        finishWithResult(data.result, data.past_results);
        return;
      }
      if (typeof data.remaining_seconds === "number") {
        targetEndMsRef.current = Date.now() + data.remaining_seconds * 1000;
        setRemainingSeconds(data.remaining_seconds);
      }
      if (typeof data.violation_count === "number") {
        setViolationCount(data.violation_count);
      }
    } catch (_err) {
      // Ignore transient network errors during background sync
    }
  }, [finishWithResult]);

  // Timer tick + periodic server resync
  useEffect(() => {
    targetEndMsRef.current = Date.now() + (attempt.remaining_seconds || 0) * 1000;

    const timerId = setInterval(() => {
      if (isSubmittingRef.current) {
        clearInterval(timerId);
        return;
      }
      const left = Math.max(0, Math.ceil((targetEndMsRef.current - Date.now()) / 1000));
      setRemainingSeconds(left);
      if (left <= 0) {
        clearInterval(timerId);
        handleExamSubmit("time_up");
      }
    }, 500);

    const syncId = setInterval(syncWithServer, 20000);
    return () => {
      clearInterval(timerId);
      clearInterval(syncId);
    };
  }, [attempt.remaining_seconds, handleExamSubmit, syncWithServer]);

  // Tab/window switch detection
  useEffect(() => {
    async function reportLeave(eventType) {
      if (isSubmittingRef.current || isUnloadingRef.current) return;
      const nowMs = Date.now();
      if (isAwayRef.current || nowMs - lastViolationMsRef.current < 1500) {
        return;
      }
      isAwayRef.current = true;
      lastViolationMsRef.current = nowMs;

      try {
        const data = await studentApi.recordViolation(eventType);
        if (data.submitted && data.result) {
          finishWithResult(data.result, data.past_results);
          return;
        }
        if (typeof data.violation_count === "number") {
          setViolationCount(data.violation_count);
          const allowedWarnings = maxViolations - 1;
          setWarningModal({
            count: data.violation_count,
            allowedWarnings,
          });
        }
      } catch (_err) {
        // Ignore transient network errors
      }
    }

    function onBeforeUnload() {
      isUnloadingRef.current = true;
    }

    function onVisibilityChange() {
      if (document.hidden) {
        reportLeave("tab_hidden");
      } else {
        isAwayRef.current = false;
        syncWithServer();
      }
    }

    function onWindowBlur() {
      setTimeout(() => {
        if (!isUnloadingRef.current && !isSubmittingRef.current) {
          reportLeave("window_blur");
        }
      }, 80);
    }

    function onWindowFocus() {
      isAwayRef.current = false;
    }

    window.addEventListener("beforeunload", onBeforeUnload);
    document.addEventListener("visibilitychange", onVisibilityChange);
    window.addEventListener("blur", onWindowBlur);
    window.addEventListener("focus", onWindowFocus);

    return () => {
      window.removeEventListener("beforeunload", onBeforeUnload);
      document.removeEventListener("visibilitychange", onVisibilityChange);
      window.removeEventListener("blur", onWindowBlur);
      window.removeEventListener("focus", onWindowFocus);
    };
  }, [finishWithResult, maxViolations, syncWithServer]);

  async function handleSelectOption(questionId, optionKey) {
    if (isSubmittingRef.current) return;

    setQuestions((prev) =>
      prev.map((q) =>
        q.question_id === questionId ? { ...q, selected_option: optionKey } : q
      )
    );
    setSaveStatus((prev) => ({ ...prev, [questionId]: "Saving..." }));

    try {
      const data = await studentApi.saveAnswer(questionId, optionKey);
      if (data.ok) {
        setSaveStatus((prev) => ({ ...prev, [questionId]: "Saved" }));
      }
    } catch (err) {
      if (err.data && err.data.submitted && err.data.result) {
        finishWithResult(err.data.result, err.data.past_results);
        return;
      }
      setSaveStatus((prev) => ({ ...prev, [questionId]: "Save failed - retry" }));
    }
  }

  const answeredCount = questions.filter((q) => q.selected_option != null).length;
  const skippedCount = totalQuestions - answeredCount;

  let timerClass = "hud-pill timer-pill";
  if (remainingSeconds <= 60) {
    timerClass += " timer-danger";
  } else if (remainingSeconds <= 300) {
    timerClass += " timer-warn";
  }

  const hud = (
    <div className="exam-hud">
      <div className="exam-hud-inner">
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <img src="/accutai-logo.png" alt="Accutai" className="brand-logo" />
          <span className="brand-divider" aria-hidden="true" />
          <div>
            <strong style={{ color: "var(--primary)", fontSize: "1.02rem" }}>
              {examTitle}
            </strong>
            <div className="muted" style={{ fontSize: "0.86rem" }}>
              {student.name} ({student.student_id}
              {student.class_name ? ` · ${student.class_name}` : ""})
            </div>
          </div>
        </div>

        <div className="hud-pills">
          <div className={timerClass}>
            Time Left: <span>{formatMMSS(remainingSeconds)}</span>
          </div>
          <div className="hud-pill">
            Answered: <span>{answeredCount} / {totalQuestions}</span>
          </div>
          <div className="hud-pill">
            Warnings: <span>{violationCount} / {maxViolations - 1}</span>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <Layout title={examTitle} hideTopbar beforeMain={hud}>
      <div className="alert alert-warning" style={{ marginTop: "0.25rem" }}>
        Stay on this page. Leaving or switching tabs <strong>3 times</strong> will
        automatically submit your exam.
      </div>

      {questions.map((q) => {
        const statusText = saveStatus[q.question_id] || "Not answered";
        const options = [
          ["A", q.option_a],
          ["B", q.option_b],
          ["C", q.option_c],
          ["D", q.option_d],
        ];
        return (
          <section className="question-card" key={q.question_id}>
            <div className="question-header">
              <span className="question-number">
                Question {q.question_order} of {totalQuestions}
              </span>
              <span
                className={`save-status ${statusText === "Saved" ? "saved" : ""}`}
              >
                {statusText}
              </span>
            </div>

            <div className="question-text">{q.question_text}</div>

            <div className="options-grid">
              {options.map(([optKey, optVal]) => {
                const selected = q.selected_option === optKey;
                return (
                  <label
                    key={optKey}
                    className={`option-label ${selected ? "selected" : ""}`}
                  >
                    <input
                      type="radio"
                      name={`q_${q.question_id}`}
                      value={optKey}
                      checked={selected}
                      onChange={() => handleSelectOption(q.question_id, optKey)}
                    />
                    <span>
                      <strong>{optKey}.</strong> {optVal}
                    </span>
                  </label>
                );
              })}
            </div>
          </section>
        );
      })}

      <div
        className="card"
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "1rem",
          flexWrap: "wrap",
        }}
      >
        <div className="muted">
          Review your answers before submitting. You cannot change answers after
          submission.
        </div>
        <button
          type="button"
          className="btn btn-navy"
          onClick={() => setSubmitModalOpen(true)}
        >
          Submit exam
        </button>
      </div>

      {warningModal && (
        <div className="modal-backdrop" role="dialog" aria-modal="true">
          <div className="modal-box">
            <h3 style={{ color: "var(--danger)" }}>
              Warning {warningModal.count} of {warningModal.allowedWarnings}: Stay on
              the Exam Page
            </h3>
            <p className="muted">
              {warningModal.count >= warningModal.allowedWarnings
                ? "You left the exam page. This is your final warning. If you leave the exam page one more time, your exam will be submitted automatically."
                : "You left the exam page (switched tabs, minimized, or switched windows). Do not leave this page. After 2 warnings, a 3rd violation will submit your exam automatically."}
            </p>
            <div className="actions-row" style={{ justifyContent: "flex-end" }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  setWarningModal(null);
                  isAwayRef.current = false;
                }}
              >
                I Understand — Return to Exam
              </button>
            </div>
          </div>
        </div>
      )}

      {submitModalOpen && (
        <div className="modal-backdrop" role="dialog" aria-modal="true">
          <div className="modal-box">
            <h3>Submit Exam?</h3>
            <p className="muted">
              {skippedCount > 0
                ? `You have answered ${answeredCount} of ${totalQuestions} questions (${skippedCount} unanswered). Once submitted, you cannot change your answers.`
                : `You have answered all ${totalQuestions} questions. Once submitted, you cannot change your answers.`}
            </p>
            <div className="actions-row" style={{ justifyContent: "flex-end" }}>
              <button
                type="button"
                className="btn btn-outline"
                disabled={submitting}
                onClick={() => setSubmitModalOpen(false)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-success"
                disabled={submitting}
                onClick={() => handleExamSubmit("manual")}
              >
                {submitting ? "Submitting..." : "Yes, Submit Exam"}
              </button>
            </div>
          </div>
        </div>
      )}
    </Layout>
  );
}
