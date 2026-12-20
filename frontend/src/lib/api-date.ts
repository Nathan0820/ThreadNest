// The API also returns UTC timestamps without an explicit offset.
// Parse them consistently regardless of the server or browser time zone.
export function apiDate(value: string) {
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : value + "Z");
}
