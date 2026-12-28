export function matchesNameOrId(item, query) {
  const tokens = (query || "").trim().toLowerCase().split(/\s+/).filter(Boolean);
  if (tokens.length === 0) return true;
  const fullName = (item?.name || "").toLowerCase();
  const studentId = (item?.student_id || "").toLowerCase();
  return tokens.every((token) => fullName.includes(token) || studentId.includes(token));
}

export function matchesStudentQuery(item, query) {
  const tokens = (query || "").trim().toLowerCase().split(/\s+/).filter(Boolean);
  if (tokens.length === 0) return true;
  const fullName = (item?.name || "").toLowerCase();
  const studentId = (item?.student_id || "").toLowerCase();
  const phone = (item?.phone || "").toLowerCase();
  const email = (item?.email || "").toLowerCase();
  return tokens.every(
    (token) =>
      fullName.includes(token) ||
      studentId.includes(token) ||
      phone.includes(token) ||
      email.includes(token)
  );
}
