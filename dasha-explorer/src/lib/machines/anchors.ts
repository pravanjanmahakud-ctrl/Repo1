import type { DashaPeriod } from '../dasha/types';

/**
 * A position in a dasha tree that survives recalculation.
 *
 * UI state must never hold DashaPeriod objects: they are derived from the
 * profile + settings and go stale when either changes (e.g. switching the
 * 365.2425/360-day year). Instead we keep anchors — period label + midpoint
 * instant — and resolve them against the *current* model on every render.
 */
export interface Anchor {
  label: string;
  mid: number;
}

export const anchorOf = (p: DashaPeriod): Anchor => ({ label: p.label, mid: (p.start + p.end) / 2 });

/** Same label containing the midpoint; otherwise the same label nearest to it; otherwise null. */
export function resolveAnchor(list: DashaPeriod[], a: Anchor): DashaPeriod | null {
  const same = list.filter((p) => p.label === a.label);
  if (same.length === 0) return null;
  const hit = same.find((p) => a.mid >= p.start && a.mid < p.end);
  if (hit) return hit;
  const dist = (p: DashaPeriod) => Math.abs((p.start + p.end) / 2 - a.mid);
  return same.reduce((best, p) => (dist(p) < dist(best) ? p : best));
}

/** Resolves a root-to-leaf anchor path; stops at the first level that no longer exists. */
export function resolvePath(roots: DashaPeriod[], path: Anchor[], children: (p: DashaPeriod) => DashaPeriod[]): DashaPeriod[] {
  const out: DashaPeriod[] = [];
  let list = roots;
  for (const a of path) {
    const p = resolveAnchor(list, a);
    if (!p) break;
    out.push(p);
    list = children(p);
  }
  return out;
}
