import { NAKSHATRA_SPAN_MIN, type Planet } from '../astro/constants';
import { nakshatraOf, type NakshatraInfo } from '../astro/ephemeris';
import { activeChain, type DashaPeriod, type YearBasis, yearMs } from './types';

export interface Yogini {
  index: number; // 1..8
  name: string;
  lord: Planet;
  years: number;
}

export const YOGINIS: readonly Yogini[] = [
  { index: 1, name: 'Mangala', lord: 'Moon', years: 1 },
  { index: 2, name: 'Pingala', lord: 'Sun', years: 2 },
  { index: 3, name: 'Dhanya', lord: 'Jupiter', years: 3 },
  { index: 4, name: 'Bhramari', lord: 'Mars', years: 4 },
  { index: 5, name: 'Bhadrika', lord: 'Mercury', years: 5 },
  { index: 6, name: 'Ulka', lord: 'Saturn', years: 6 },
  { index: 7, name: 'Siddha', lord: 'Venus', years: 7 },
  { index: 8, name: 'Sankata', lord: 'Rahu', years: 8 },
];

export const YOGINI_TOTAL = 36;
export const YOGINI_DEPTH = 3;

const byName = new Map(YOGINIS.map((y) => [y.name, y]));

/** Starting Yogini: (nakshatra + 3) mod 8, remainder 0 → 8. */
export function yoginiIndexForNakshatra(nakshatraNumber: number): number {
  const r = (nakshatraNumber + 3) % 8;
  return r === 0 ? 8 : r;
}

export interface YoginiBalance {
  nakshatra: NakshatraInfo;
  yogini: Yogini;
  balanceYears: number;
  elapsedYears: number;
}

export function yoginiBalance(moonLon: number): YoginiBalance {
  const nakshatra = nakshatraOf(moonLon);
  const yogini = YOGINIS[yoginiIndexForNakshatra(nakshatra.number) - 1];
  const balanceYears = (nakshatra.remainingMin / NAKSHATRA_SPAN_MIN) * yogini.years;
  return { nakshatra, yogini, balanceYears, elapsedYears: yogini.years - balanceYears };
}

function mk(y: Yogini, level: number, start: number, end: number, clipAt: number, path: string[]): DashaPeriod {
  return {
    system: 'yogini',
    level,
    label: y.name,
    lords: [y.lord],
    start: Math.max(start, clipAt),
    end,
    nominalStart: start < clipAt ? start : undefined,
    path,
  };
}

export function yoginiMahadashas(
  birthMs: number,
  moonLon: number,
  basis: YearBasis = 'gregorian',
  spanYears = 120,
): DashaPeriod[] {
  const Y = yearMs(basis);
  const bal = yoginiBalance(moonLon);
  let i = bal.yogini.index - 1;
  let t = birthMs - bal.elapsedYears * Y;
  const until = birthMs + spanYears * Y;
  const out: DashaPeriod[] = [];
  while (t < until) {
    const y = YOGINIS[i % 8];
    const end = t + y.years * Y;
    if (end > birthMs) out.push(mk(y, 1, t, end, birthMs, []));
    t = end;
    i++;
  }
  return out;
}

/** Sub-period = parent × yoginiYears / 36, starting from the parent's own Yogini. */
export function yoginiSubPeriods(parent: DashaPeriod): DashaPeriod[] {
  if (parent.level >= YOGINI_DEPTH) return [];
  const nStart = parent.nominalStart ?? parent.start;
  const total = parent.end - nStart;
  const i0 = byName.get(parent.label)!.index - 1;
  const out: DashaPeriod[] = [];
  let t = nStart;
  for (let k = 0; k < 8; k++) {
    const y = YOGINIS[(i0 + k) % 8];
    const end = k === 7 ? parent.end : t + (total * y.years) / YOGINI_TOTAL;
    if (end > parent.start) out.push(mk(y, parent.level + 1, t, end, parent.start, [...parent.path, parent.label]));
    t = end;
  }
  return out;
}

export function yoginiActive(mds: DashaPeriod[], t: number, depth = YOGINI_DEPTH) {
  return activeChain(mds, t, yoginiSubPeriods, depth);
}
