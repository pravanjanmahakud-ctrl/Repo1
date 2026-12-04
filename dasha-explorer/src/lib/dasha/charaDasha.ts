import {
  DEBILITATION,
  EXALTATION,
  PLANETS,
  SIGNS,
  SIGN_LORD,
  type Planet,
} from '../astro/constants';
import { activeChain, type DashaPeriod, type YearBasis, yearMs } from './types';

/**
 * Jaimini Chara (sign) Dasha – K.N. Rao school.
 *
 * - Savya (direct) signs: Aries, Taurus, Gemini, Libra, Scorpio, Sagittarius.
 *   Apasavya (reverse): Cancer, Leo, Virgo, Capricorn, Aquarius, Pisces.
 * - The dasha sequence starts at the Lagna and runs direct if the 9th from
 *   Lagna is savya, otherwise in reverse.
 * - Years of a sign: count from the sign to its lord (inclusive) – forward for
 *   a savya sign, backward for an apasavya sign – and subtract 1. Lord in the
 *   sign itself → 12. +1 if the lord is exalted, −1 if debilitated (min 1).
 * - Second cycle: 12 − first-cycle years (zero-length periods are skipped).
 * - Antardashas: 12 equal parts, starting from the sign after the MD sign in
 *   that sign's own direction, ending with the MD sign itself.
 */

export interface ChartPlacement {
  sign: number;
  degInSign: number;
}
export type Placements = Record<Planet, ChartPlacement>;

export const SAVYA_SIGNS: readonly number[] = [0, 1, 2, 6, 7, 8];
export const isSavya = (sign: number) => SAVYA_SIGNS.includes(((sign % 12) + 12) % 12);

export const CHARA_DEPTH = 2;

export const DUAL_LORDS: Record<number, [Planet, Planet]> = {
  7: ['Mars', 'Ketu'], // Scorpio
  10: ['Saturn', 'Rahu'], // Aquarius
};

export interface LordDecision {
  lord: Planet;
  rule: string;
}

const isNode = (p: Planet) => p === 'Rahu' || p === 'Ketu';

/** Degree progress within its sign; nodes move backwards so their progress is 30 − deg. */
function advancement(p: Planet, pl: Placements): number {
  return isNode(p) ? 30 - pl[p].degInSign : pl[p].degInSign;
}

function companions(p: Planet, pl: Placements): number {
  return PLANETS.filter((q) => q !== p && pl[q].sign === pl[p].sign).length;
}

/**
 * Chooses the stronger of the two co-lords of Scorpio / Aquarius:
 * 1. If one lord occupies the sign itself, the other is taken (both in it → 12 yrs).
 * 2. The lord conjoined with more grahas.
 * 3. The exalted lord (over one that is not); a debilitated lord loses.
 * 4. The lord more advanced in degrees within its sign.
 */
export function strongerLord(sign: number, pl: Placements): LordDecision {
  const pair = DUAL_LORDS[sign];
  if (!pair) return { lord: SIGN_LORD[sign], rule: 'single lord' };
  const [a, b] = pair;
  const aIn = pl[a].sign === sign;
  const bIn = pl[b].sign === sign;
  if (aIn && bIn) return { lord: a, rule: 'both lords in the sign' };
  if (aIn) return { lord: b, rule: `${a} occupies the sign; ${b} taken` };
  if (bIn) return { lord: a, rule: `${b} occupies the sign; ${a} taken` };

  const ca = companions(a, pl);
  const cb = companions(b, pl);
  if (ca !== cb) {
    const lord = ca > cb ? a : b;
    return { lord, rule: `more conjunctions (${Math.max(ca, cb)} vs ${Math.min(ca, cb)})` };
  }
  const dig = (p: Planet) => (pl[p].sign === EXALTATION[p] ? 1 : pl[p].sign === DEBILITATION[p] ? -1 : 0);
  if (dig(a) !== dig(b)) {
    const lord = dig(a) > dig(b) ? a : b;
    return { lord, rule: 'exaltation / debilitation' };
  }
  const da = advancement(a, pl);
  const db = advancement(b, pl);
  if (da !== db) return { lord: da > db ? a : b, rule: 'higher degree in sign' };
  return { lord: a, rule: 'tie – primary lord' };
}

export interface CharaSignYears {
  sign: number;
  lord: Planet;
  lordRule: string;
  count: number;
  adjustment: number;
  years: number;
}

export function charaSignYears(sign: number, pl: Placements): CharaSignYears {
  const { lord, rule } = strongerLord(sign, pl);
  const lordSign = pl[lord].sign;
  // Inclusive count minus one == plain distance in the counting direction.
  const count = isSavya(sign) ? (lordSign - sign + 12) % 12 : (sign - lordSign + 12) % 12;
  if (count === 0) return { sign, lord, lordRule: rule, count: 0, adjustment: 0, years: 12 };
  let adjustment = 0;
  if (lordSign === EXALTATION[lord]) adjustment = 1;
  else if (lordSign === DEBILITATION[lord]) adjustment = -1;
  const years = Math.min(12, Math.max(1, count + adjustment));
  return { sign, lord, lordRule: rule, count, adjustment, years };
}

export function charaDirection(ascSign: number): 1 | -1 {
  return isSavya((ascSign + 8) % 12) ? 1 : -1;
}

export function charaSequence(ascSign: number): number[] {
  const dir = charaDirection(ascSign);
  return Array.from({ length: 12 }, (_, k) => (((ascSign + dir * k) % 12) + 12) % 12);
}

export function charaMahadashas(
  birthMs: number,
  ascSign: number,
  pl: Placements,
  basis: YearBasis = 'gregorian',
  spanYears = 120,
): DashaPeriod[] {
  const Y = yearMs(basis);
  const seq = charaSequence(ascSign);
  const firstYears = new Map(seq.map((s) => [s, charaSignYears(s, pl)]));
  const until = birthMs + spanYears * Y;
  const out: DashaPeriod[] = [];
  let t = birthMs;
  for (let cycle = 0; cycle < 4 && t < until; cycle++) {
    for (const s of seq) {
      if (t >= until) break;
      const info = firstYears.get(s)!;
      const yrs = cycle % 2 === 0 ? info.years : 12 - info.years;
      if (yrs <= 0) continue;
      const end = t + yrs * Y;
      out.push({ system: 'chara', level: 1, label: SIGNS[s], sign: s, lords: [info.lord], start: t, end, path: [] });
      t = end;
    }
  }
  return out;
}

export function charaSubPeriods(parent: DashaPeriod, pl: Placements): DashaPeriod[] {
  if (parent.level >= CHARA_DEPTH || parent.sign === undefined) return [];
  const md = parent.sign;
  const dir = isSavya(md) ? 1 : -1;
  const step = (parent.end - parent.start) / 12;
  return Array.from({ length: 12 }, (_, k) => {
    const s = (((md + dir * (k + 1)) % 12) + 12) % 12;
    return {
      system: 'chara' as const,
      level: 2,
      label: SIGNS[s],
      sign: s,
      lords: [strongerLord(s, pl).lord],
      start: parent.start + step * k,
      end: k === 11 ? parent.end : parent.start + step * (k + 1),
      path: [parent.label],
    };
  });
}

export function charaActive(mds: DashaPeriod[], t: number, pl: Placements, depth = CHARA_DEPTH) {
  return activeChain(mds, t, (p) => charaSubPeriods(p, pl), depth);
}
