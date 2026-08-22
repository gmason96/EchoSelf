// Formatting rules from DESIGN_SYSTEM.md, shared by every surface.
// Pure functions only — this package is browser-global-free by contract.

const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const ORDINALS: Record<number, string> = { 1: "st", 2: "nd", 3: "rd", 21: "st", 22: "nd", 23: "rd", 31: "st" };

function ordinal(n: number): string {
  return `${n}${ORDINALS[n] ?? "th"}`;
}

/** "Tuesday morning, the 9th, at ten" — the letterpress-invitation style for
 * schedule cards. Falls back to plain numerals for uncommon minute values. */
export function scheduleCardDate(iso: string, timeZone: string): string {
  const d = new Date(iso);
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone, weekday: "long", day: "numeric", hour: "numeric", minute: "numeric", hour12: true,
  }).formatToParts(d);
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
  const weekday = get("weekday") || DAYS[d.getUTCDay()] || "";
  const day = Number(get("day"));
  const hourNum = Number(get("hour"));
  const minute = Number(get("minute"));
  const dayPeriod = get("dayPeriod").toLowerCase() === "pm" ? "afternoon" : "morning";
  const period = hourNum >= 5 && dayPeriod === "afternoon" ? "evening" : dayPeriod;
  const HOUR_WORDS = ["twelve", "one", "two", "three", "four", "five", "six",
    "seven", "eight", "nine", "ten", "eleven"];
  const hourWord = HOUR_WORDS[hourNum % 12] ?? String(hourNum);
  const time = minute === 0 ? hourWord : minute === 30 ? `half past ${hourWord}` :
    `${hourNum}:${String(minute).padStart(2, "0")}`;
  return `${weekday} ${period}, the ${ordinal(day)}, at ${time}`;
}

/** mm:ss for waveform positions. */
export function audioTimestamp(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Memorial dates in small caps style: "1947 – 2026" (en dash, spaced). */
export function memorialDates(bornYear: number | null, diedYear: number): string {
  return bornYear ? `${bornYear} – ${diedYear}` : `– ${diedYear}`;
}
