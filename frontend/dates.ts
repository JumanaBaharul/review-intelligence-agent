const dates = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
const times = new Intl.DateTimeFormat("en-US", {
  hour: "numeric",
  minute: "2-digit",
  hour12: true,
});
export function reviewDate(value: string) {
  return dates.format(new Date(value.slice(0, 10)));
}
export function localDay(value: string) {
  const d = new Date(value);
  return [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, "0"),
    String(d.getDate()).padStart(2, "0"),
  ].join("-");
}
export function timestamp(value: string) {
  return reviewDate(localDay(value)) + ", " + times.format(new Date(value));
}
