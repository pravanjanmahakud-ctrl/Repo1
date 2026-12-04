/**
 * Local civil time <-> UTC using the IANA database bundled with the JS runtime
 * (Intl), which includes historical offsets and DST rules (e.g. Asia/Kolkata
 * +06:30 war time 1942–45, US/EU DST history).
 */

export interface LocalDateTime {
  year: number;
  month: number; // 1-12
  day: number;
  hour: number;
  minute: number;
  second: number;
}

const dtfCache = new Map<string, Intl.DateTimeFormat>();
function dtf(timeZone: string): Intl.DateTimeFormat {
  let f = dtfCache.get(timeZone);
  if (!f) {
    f = new Intl.DateTimeFormat('en-US', {
      timeZone,
      hourCycle: 'h23',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      era: 'short',
    });
    dtfCache.set(timeZone, f);
  }
  return f;
}

export function isValidTimeZone(tz: string): boolean {
  try {
    dtf(tz);
    return true;
  } catch {
    return false;
  }
}

/** Offset (minutes, east positive) of an IANA zone at a UTC instant. */
export function tzOffsetMinutes(timeZone: string, utcMs: number): number {
  const parts = dtf(timeZone).formatToParts(new Date(utcMs));
  const get = (t: string) => Number(parts.find((p) => p.type === t)?.value);
  let year = get('year');
  if (parts.find((p) => p.type === 'era')?.value === 'BC') year = 1 - year;
  const asUtc = Date.UTC(year, get('month') - 1, get('day'), get('hour'), get('minute'), get('second'));
  return Math.round((asUtc - Math.floor(utcMs / 1000) * 1000) / 60000);
}

function wallMs(l: LocalDateTime): number {
  const d = new Date(0);
  d.setUTCFullYear(l.year, l.month - 1, l.day);
  d.setUTCHours(l.hour, l.minute, l.second, 0);
  return d.getTime();
}

/**
 * Converts a wall-clock time to UTC. `zone` is an IANA name or a fixed offset
 * in minutes (manual override). For a non-existent DST gap time the earlier
 * offset is used; for ambiguous (repeated) times the first occurrence.
 */
export function localToUtc(l: LocalDateTime, zone: string | number): Date {
  const w = wallMs(l);
  if (typeof zone === 'number') return new Date(w - zone * 60000);
  let guess = w - tzOffsetMinutes(zone, w) * 60000;
  for (let i = 0; i < 3; i++) {
    const next = w - tzOffsetMinutes(zone, guess) * 60000;
    if (next === guess) break;
    guess = next;
  }
  // Prefer the earlier instant for ambiguous fall-back times.
  const earlier = guess - 3600_000;
  if (w - tzOffsetMinutes(zone, earlier) * 60000 === earlier) return new Date(earlier);
  return new Date(guess);
}

/** Wall-clock parts of a UTC instant in a zone (IANA or fixed offset minutes). */
export function utcToLocal(utcMs: number, zone: string | number): LocalDateTime {
  const off = typeof zone === 'number' ? zone : tzOffsetMinutes(zone, utcMs);
  const d = new Date(utcMs + off * 60000);
  return {
    year: d.getUTCFullYear(),
    month: d.getUTCMonth() + 1,
    day: d.getUTCDate(),
    hour: d.getUTCHours(),
    minute: d.getUTCMinutes(),
    second: d.getUTCSeconds(),
  };
}

const p2 = (n: number) => String(n).padStart(2, '0');

export function formatLocal(utcMs: number, zone: string | number, withTime = true): string {
  const l = utcToLocal(utcMs, zone);
  const date = `${String(l.year).padStart(4, '0')}-${p2(l.month)}-${p2(l.day)}`;
  return withTime ? `${date} ${p2(l.hour)}:${p2(l.minute)}` : date;
}

export function formatOffset(minutes: number): string {
  const sign = minutes < 0 ? '-' : '+';
  const a = Math.abs(minutes);
  return `UTC${sign}${p2(Math.floor(a / 60))}:${p2(a % 60)}`;
}

export function parseOffset(s: string): number | null {
  const m = /^(?:UTC|GMT)?\s*([+-])(\d{1,2})(?::?(\d{2}))?$/i.exec(s.trim());
  if (!m) return null;
  const v = Number(m[2]) * 60 + Number(m[3] ?? 0);
  if (v > 14 * 60) return null;
  return m[1] === '-' ? -v : v;
}
