/**
 * Money helpers — the wire format is integer cents (USD-style minor units).
 * The UI parses user input strings into cents and formats cents back to
 * "$X.XX" for display.
 */

export function centsToDisplay(cents: number | null | undefined, currency = "USD"): string {
  if (cents == null) return "—";
  const sign = cents < 0 ? "-" : "";
  const abs = Math.abs(cents);
  const major = Math.floor(abs / 100);
  const minor = (abs % 100).toString().padStart(2, "0");
  const symbol = currency === "USD" ? "$" : `${currency} `;
  return `${sign}${symbol}${major.toLocaleString()}.${minor}`;
}

/** Parse a "12.34" / "$12.34" / "12" string to integer cents. Returns
 *  null if the string can't be interpreted. */
export function parseCents(raw: string): number | null {
  if (!raw) return null;
  const cleaned = raw.replace(/[$,\s]/g, "");
  if (cleaned === "" || cleaned === "-") return null;
  const n = Number(cleaned);
  if (!Number.isFinite(n)) return null;
  return Math.round(n * 100);
}

/** For inputs — show 2 decimal places, no symbol. */
export function centsToInputString(cents: number | null | undefined): string {
  if (cents == null) return "";
  return (cents / 100).toFixed(2);
}
