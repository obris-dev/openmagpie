/** A length of time as people say it: "5 min", "1 h", "2 d", "90 s". Used
 * for a feed's poll interval and a delivery step's digest window. */
export function formatInterval(seconds: number): string {
  if (seconds % 86_400 === 0) return `${seconds / 86_400} d`;
  if (seconds % 3600 === 0) return `${seconds / 3600} h`;
  if (seconds % 60 === 0) return `${seconds / 60} min`;
  return `${seconds} s`;
}
