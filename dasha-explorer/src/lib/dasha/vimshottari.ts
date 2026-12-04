import { NAKSHATRA_SPAN_MIN, type Planet } from '../astro/constants';
import { nakshatraOf, type NakshatraInfo } from '../astro/ephemeris';
import { activeChain, type DashaPeriod, type YearBasis, yearMs } from './types';

/** Vimshottari order starting from Ketu (Ashwini) with years; total 120. */
export const VIMSHOTTARI_ORDER: readonly Planet[] = [
  'Ketu',
  'Venus',
  'Sun',
  'Moon',
  'Mars',
  'Rahu',
  'Jupiter',
  'Saturn',
  'Mercury',
];

export const VIMSHOTTARI_YEARS: Record<Planet, number> = {
  Ketu: 7,
  Venus: 20,
  Sun: 6,
  Moon: 10,
  Mars: 7,
  Rahu: 18,
  Jupiter: 16,
  Saturn: 19,
  Mercury: 17,
};

export const VIMSHOTTARI_TOTAL = 120;
export const VIMSHOTTARI_DEPTH = 5;

/** Nakshatra (1–27) → Vimshottari lord. */
export function nakshatraLord(nakshatraNumber: number): Planet {
  return VIMSHOTTARI_ORDER[(nakshatraNumber - 1) % 9];
}

export interface VimshottariBalance {
  nakshatra: NakshatraInfo;
  lord: Planet;
  totalYears: number;
  /** Balance = remaining arc / 800' × lord years. */
  balanceYears: number;
  elapsedYears: number;
}

export function vimshottariBalance(moonLon: number): VimshottariBalance {
  const nakshatra = nakshatraOf(moonLon);
  const lord = nakshatraLord(nakshatra.number);
  const totalYears = VIMSHOTTARI_YEARS[lord];
  const balanceYears = (nakshatra.remainingMin / NAKSHATRA_SPAN_MIN) * totalYears;
  return { nakshatra, lord, totalYears, balanceYears, elapsedYears: totalYears - balanceYears };
}

/**
 * Mahadashas from the (virtual) start of the birth dasha until at least
 * `spanYears` after birth. The first period is clipped to start at birth;
 * its `nominalStart` keeps the virtual start so that sub-periods are divided
 * over the full nominal span (the classical method).
 */
export function vimshottariMahadashas(
  birthMs: number,
  moonLon: number,
  basis: YearBasis = 'gregorian',
  spanYears = VIMSHOTTARI_TOTAL,
): DashaPeriod[] {
  const Y = yearMs(basis);
  const bal = vimshottariBalance(moonLon);
  let i = VIMSHOTTARI_ORDER.indexOf(bal.lord);
  let t = birthMs - bal.elapsedYears * Y;
  const until = birthMs + spanYears * Y;
  const out: DashaPeriod[] = [];
  while (t < until) {
    const lord = VIMSHOTTARI_ORDER[i % 9];
    const end = t + VIMSHOTTARI_YEARS[lord] * Y;
    if (end > birthMs) {
      out.push({
        system: 'vimshottari',
        level: 1,
        label: lord,
        lords: [lord],
        start: Math.max(t, birthMs),
        end,
        nominalStart: t < birthMs ? t : undefined,
        path: [],
      });
    }
    t = end;
    i++;
  }
  return out;
}

/**
 * Proportional sub-division: child = parent × childYears / 120, beginning with
 * the parent's own lord. Children that end before a clipped parent's start
 * (i.e. before birth) are dropped; a straddling child is clipped.
 */
export function vimshottariSubPeriods(parent: DashaPeriod): DashaPeriod[] {
  if (parent.level >= VIMSHOTTARI_DEPTH) return [];
  const nStart = parent.nominalStart ?? parent.start;
  const total = parent.end - nStart;
  const lord0 = parent.lords[0];
  const i0 = VIMSHOTTARI_ORDER.indexOf(lord0);
  const out: DashaPeriod[] = [];
  let t = nStart;
  for (let k = 0; k < 9; k++) {
    const lord = VIMSHOTTARI_ORDER[(i0 + k) % 9];
    const end = k === 8 ? parent.end : t + (total * VIMSHOTTARI_YEARS[lord]) / VIMSHOTTARI_TOTAL;
    if (end > parent.start) {
      out.push({
        system: 'vimshottari',
        level: parent.level + 1,
        label: lord,
        lords: [lord],
        start: Math.max(t, parent.start),
        end,
        nominalStart: t < parent.start ? t : undefined,
        path: [...parent.path, parent.label],
      });
    }
    t = end;
  }
  return out;
}

export function vimshottariActive(mds: DashaPeriod[], t: number, depth = VIMSHOTTARI_DEPTH) {
  return activeChain(mds, t, vimshottariSubPeriods, depth);
}
