export function matchesNameOrId(item, query) {
  const tokens = (query || "").trim().toLowerCase().split(/\s+/).filter(Boolean);
  if (tokens.length === 0) return true;
  const fullName = (item?.name || "").toLowerCase();
  const studentId = (item?.student_id || "").toLowerCase();
  return tokens.every((token) => fullName.includes(token) || studentId.includes(token));
}
