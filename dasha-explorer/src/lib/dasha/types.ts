import type { Planet } from '../astro/constants';

export type YearBasis = 'gregorian' | 'savana';

/** Days per dasha year. */
export const YEAR_DAYS: Record<YearBasis, number> = {
  gregorian: 365.2425,
  savana: 360,
};

export const DAY_MS = 86_400_000;

export function yearMs(basis: YearBasis): number {
  return YEAR_DAYS[basis] * DAY_MS;
}

/** A period in any dasha system. Times are UTC epoch milliseconds. */
export interface DashaPeriod {
  system: 'vimshottari' | 'yogini' | 'chara';
  /** 1 = Mahadasha … 5 = Pranadasha. */
  level: number;
  /** Display label: planet (Vimshottari), Yogini name, or sign name. */
  label: string;
  /** Ruling planet(s) used for cross-verification. */
  lords: Planet[];
  /** Sign index for Chara Dasha periods. */
  sign?: number;
  start: number;
  end: number;
  /** Nominal start before clipping at birth (only for the first balance period). */
  nominalStart?: number;
  /** Labels of the ancestors, MD first. */
  path: string[];
}

export const LEVEL_NAMES = [
  'Mahadasha',
  'Antardasha',
  'Pratyantardasha',
  'Sookshmadasha',
  'Pranadasha',
] as const;

export const LEVEL_ABBR = ['MD', 'AD', 'PD', 'SD', 'PrD'] as const;

export function contains(p: DashaPeriod, t: number): boolean {
  return t >= p.start && t < p.end;
}

/** Returns the chain of active periods (MD first) at instant t, drilling with `children`. */
export function activeChain(
  roots: DashaPeriod[],
  t: number,
  children: (p: DashaPeriod) => DashaPeriod[],
  depth: number,
): DashaPeriod[] {
  const out: DashaPeriod[] = [];
  let list = roots;
  for (let lvl = 0; lvl < depth; lvl++) {
    const hit = list.find((p) => contains(p, t));
    if (!hit) break;
    out.push(hit);
    if (lvl + 1 < depth) list = children(hit);
  }
  return out;
}
