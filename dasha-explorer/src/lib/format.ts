import { formatLocal } from './astro/time';
import { DAY_MS, type YearBasis, yearMs } from './dasha/types';

/** Duration as "Ny Nm Nd" in dasha years (months = year / 12). */
export function formatDuration(ms: number, basis: YearBasis): string {
  const Y = yearMs(basis);
  const M = Y / 12;
  let rest = Math.max(0, ms);
  const y = Math.floor(rest / Y);
  rest -= y * Y;
  const m = Math.floor(rest / M);
  rest -= m * M;
  const d = rest / DAY_MS;
  const parts: string[] = [];
  if (y) parts.push(`${y}y`);
  if (m) parts.push(`${m}m`);
  if (parts.length === 0 && d < 10) {
    const days = Math.floor(d);
    const hours = Math.floor((d - days) * 24);
    const mins = Math.round(((d - days) * 24 - hours) * 60);
    if (days) parts.push(`${days}d`);
    if (hours || !days) parts.push(`${hours}h`);
    if (!days && mins) parts.push(`${mins}m`);
  } else if (d >= 1 || parts.length === 0) parts.push(`${Math.floor(d)}d`);
  return parts.join(' ');
}

export function fmtDate(ms: number, zone: string | number, withTime = true): string {
  return formatLocal(ms, zone, withTime);
}

export function progress(start: number, end: number, at: number): number {
  return Math.min(1, Math.max(0, (at - start) / (end - start)));
}
