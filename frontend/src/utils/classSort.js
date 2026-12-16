export function extractSortedClasses(items, getter = (item) => item.class_name) {
  const unique = new Set();
  for (const item of items || []) {
    const val = (getter(item) || "").trim();
    if (val) unique.add(val);
  }
  return Array.from(unique).sort((a, b) =>
    a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" })
  );
}
