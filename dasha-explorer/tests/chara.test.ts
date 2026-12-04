import { describe, expect, it } from 'vitest';
import { PLANETS, type Planet } from '../src/lib/astro/constants';
import {
  charaDirection,
  charaMahadashas,
  charaSequence,
  charaSignYears,
  charaSubPeriods,
  isSavya,
  strongerLord,
  type Placements,
} from '../src/lib/dasha/charaDasha';
import { yearMs } from '../src/lib/dasha/types';

const Y = yearMs('gregorian');

function chart(over: Partial<Record<Planet, [number, number]>>): Placements {
  // default: everyone parked in Gemini (2) at 10°, nodes axis Gemini/Sagittarius
  const base: Record<Planet, [number, number]> = {
    Sun: [2, 10], Moon: [2, 11], Mars: [2, 12], Mercury: [2, 13], Jupiter: [2, 14],
    Venus: [2, 15], Saturn: [2, 16], Rahu: [2, 5], Ketu: [8, 5],
  };
  const all = { ...base, ...over };
  return Object.fromEntries(PLANETS.map((p) => [p, { sign: all[p][0], degInSign: all[p][1] }])) as Placements;
}

describe('savya / apasavya', () => {
  it('groups', () => {
    expect([0, 1, 2, 6, 7, 8].every(isSavya)).toBe(true);
    expect([3, 4, 5, 9, 10, 11].some(isSavya)).toBe(false);
  });
  it('direction from the 9th house', () => {
    expect(charaDirection(0)).toBe(1); // Aries lagna → 9th Sagittarius (savya)
    expect(charaDirection(1)).toBe(-1); // Taurus → 9th Capricorn
    expect(charaSequence(1).slice(0, 3)).toEqual([1, 0, 11]);
    expect(charaSequence(0).slice(0, 3)).toEqual([0, 1, 2]);
  });
});

describe('sign durations', () => {
  it('forward count for savya sign: Aries with Mars in Leo → 4', () => {
    expect(charaSignYears(0, chart({ Mars: [4, 3] })).years).toBe(4);
  });
  it('backward count for apasavya sign: Cancer with Moon in Aries → 3', () => {
    expect(charaSignYears(3, chart({ Moon: [0, 3] })).years).toBe(3);
  });
  it('lord in own sign → 12', () => {
    expect(charaSignYears(8, chart({ Jupiter: [8, 1] })).years).toBe(12);
  });
  it('exalted lord +1, debilitated lord −1', () => {
    // Leo (apasavya) lord Sun in Aries (exalted): Leo→Aries backwards = 4, +1 → 5
    expect(charaSignYears(4, chart({ Sun: [0, 10] }))).toMatchObject({ count: 4, adjustment: 1, years: 5 });
    // Taurus (savya) lord Venus in Virgo (debilitated): 4, −1 → 3
    expect(charaSignYears(1, chart({ Venus: [5, 10] }))).toMatchObject({ count: 4, adjustment: -1, years: 3 });
  });
});

describe('dual lordship (Scorpio / Aquarius)', () => {
  it('if one lord occupies the sign, the other is used', () => {
    expect(strongerLord(7, chart({ Mars: [7, 1], Ketu: [1, 4], Rahu: [7, 4] })).lord).toBe('Ketu');
    expect(strongerLord(10, chart({ Rahu: [10, 3], Ketu: [4, 3], Saturn: [0, 3] })).lord).toBe('Saturn');
  });
  it('both in the sign → 12 years', () => {
    expect(charaSignYears(10, chart({ Saturn: [10, 1], Rahu: [10, 2], Ketu: [4, 2] })).years).toBe(12);
  });
  it('more conjunctions wins', () => {
    // Saturn alone in Aries; Rahu in Gemini with 6 others
    const d = strongerLord(10, chart({ Saturn: [0, 20] }));
    expect(d.lord).toBe('Rahu');
    expect(d.rule).toMatch(/conjunction/);
  });
  it('exaltation breaks a conjunction tie', () => {
    // Mars exalted in Capricorn with Rahu (1 companion); Ketu in Cancer with Moon (1 companion)
    const pl = chart({ Mars: [9, 2], Rahu: [9, 4], Ketu: [3, 4], Moon: [3, 1] });
    expect(strongerLord(7, pl)).toMatchObject({ lord: 'Mars', rule: 'exaltation / debilitation' });
  });
  it('higher degree breaks remaining ties (nodes counted in reverse)', () => {
    // Saturn alone in Taurus at 20°, Rahu alone in Virgo at 5° (→ 25° advanced)
    const a = chart({ Saturn: [1, 20], Rahu: [5, 5], Ketu: [11, 5] });
    expect(strongerLord(10, a)).toMatchObject({ lord: 'Rahu', rule: 'higher degree in sign' });
    const b = chart({ Saturn: [1, 28], Rahu: [5, 5], Ketu: [11, 5] });
    expect(strongerLord(10, b).lord).toBe('Saturn');
  });
});

describe('Chara mahadashas & antardashas', () => {
  const birth = Date.UTC(1990, 4, 10, 3, 0);
  const pl = chart({ Mars: [4, 3], Jupiter: [8, 1] });
  const mds = charaMahadashas(birth, 0, pl);

  it('first cycle begins with Lagna, contiguous, second cycle = 12 − first', () => {
    expect(mds[0].sign).toBe(0);
    expect(mds[0].start).toBe(birth);
    for (let i = 1; i < mds.length; i++) expect(mds[i].start).toBe(mds[i - 1].end);
    const firstSag = mds.find((m) => m.sign === 8)!;
    expect(firstSag.end - firstSag.start).toBeCloseTo(12 * Y, 0);
    // Sagittarius second cycle is 0 → skipped
    const cycle1Years = mds.slice(0, 12).reduce((s, m) => s + (m.end - m.start) / Y, 0);
    const aries2 = mds.slice(12).find((m) => m.sign === 0)!;
    expect((aries2.end - aries2.start) / Y).toBeCloseTo(12 - 4, 6);
    expect(mds.slice(12).some((m) => m.sign === 8)).toBe(false);
    expect(cycle1Years).toBeGreaterThan(0);
    expect(mds.at(-1)!.end).toBeGreaterThanOrEqual(birth + 120 * Y);
  });

  it('antardashas: 12 equal parts starting from the next sign, MD sign last', () => {
    const ads = charaSubPeriods(mds[0], pl); // Aries (savya)
    expect(ads.map((a) => a.sign)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 0]);
    expect(ads[0].end - ads[0].start).toBeCloseTo((mds[0].end - mds[0].start) / 12, 0);
    const taurusLagna = charaMahadashas(birth, 3, pl); // Cancer: apasavya
    const ads2 = charaSubPeriods(taurusLagna[0], pl);
    expect(ads2.map((a) => a.sign).slice(0, 3)).toEqual([2, 1, 0]);
    expect(ads2.at(-1)!.sign).toBe(3);
  });
});
