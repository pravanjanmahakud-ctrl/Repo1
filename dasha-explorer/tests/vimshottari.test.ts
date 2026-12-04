import { describe, expect, it } from 'vitest';
import { DAY_MS, yearMs, type DashaPeriod } from '../src/lib/dasha/types';
import {
  VIMSHOTTARI_ORDER,
  VIMSHOTTARI_YEARS,
  nakshatraLord,
  vimshottariActive,
  vimshottariBalance,
  vimshottariMahadashas,
  vimshottariSubPeriods,
} from '../src/lib/dasha/vimshottari';

const Y = yearMs('gregorian');
const birth = Date.UTC(2000, 1, 29, 6, 30); // leap day

function expectContiguous(list: DashaPeriod[]) {
  for (let i = 1; i < list.length; i++) expect(list[i].start).toBe(list[i - 1].end);
}

describe('Vimshottari nakshatra lords', () => {
  it('maps all 27 nakshatras per the 9-lord cycle', () => {
    expect([1, 10, 19].map(nakshatraLord)).toEqual(['Ketu', 'Ketu', 'Ketu']);
    expect([2, 11, 20].map(nakshatraLord)).toEqual(['Venus', 'Venus', 'Venus']);
    expect([9, 18, 27].map(nakshatraLord)).toEqual(['Mercury', 'Mercury', 'Mercury']);
    expect([7, 16, 25].map(nakshatraLord)).toEqual(['Jupiter', 'Jupiter', 'Jupiter']);
    expect(Object.values(VIMSHOTTARI_YEARS).reduce((a, b) => a + b)).toBe(120);
  });
});

describe('balance of dasha', () => {
  it('Moon at 0° Ashwini → full 7 years of Ketu', () => {
    const b = vimshottariBalance(0);
    expect(b.lord).toBe('Ketu');
    expect(b.balanceYears).toBeCloseTo(7, 10);
  });
  it('midpoint of Rohini → 5 years of Moon', () => {
    const b = vimshottariBalance(3 * (40 / 3) + 20 / 3);
    expect(b.lord).toBe('Moon');
    expect(b.balanceYears).toBeCloseTo(5, 10);
  });
  it('Gandanta – last second of Revati: Mercury with near-zero balance, then Ketu', () => {
    const lon = 360 - 1 / 3600;
    const b = vimshottariBalance(lon);
    expect(b.lord).toBe('Mercury');
    expect(b.balanceYears).toBeCloseTo((1 / 60 / 800) * 17, 12);
    const mds = vimshottariMahadashas(birth, lon);
    expect(mds[0].label).toBe('Mercury');
    expect(mds[0].end - birth).toBeLessThan(DAY_MS * 1); // ~0.19 days
    expect(mds[1].label).toBe('Ketu');
  });
  it('Gandanta – Ashlesha/Magha junction at 120°', () => {
    expect(vimshottariBalance(120).lord).toBe('Ketu');
    expect(vimshottariBalance(120).balanceYears).toBeCloseTo(7, 10);
    expect(vimshottariBalance(120 - 1e-9).lord).toBe('Mercury');
    expect(vimshottariBalance(240).nakshatra.name).toBe('Mula');
  });
});

describe('mahadasha sequence and sub-periods', () => {
  const moon = 90; // Punarvasu (Jupiter), 10° into it → 4 yrs balance
  const mds = vimshottariMahadashas(birth, moon);

  it('starts at birth, is contiguous and covers 120 years', () => {
    expect(mds[0].start).toBe(birth);
    expect(mds[0].label).toBe('Jupiter');
    expectContiguous(mds);
    expect(mds.at(-1)!.end).toBeGreaterThanOrEqual(birth + 120 * Y);
    expect(mds.map((m) => m.label).slice(0, 9)).toEqual([...VIMSHOTTARI_ORDER.slice(6), ...VIMSHOTTARI_ORDER.slice(0, 6)]);
  });

  it('full mahadashas have exact lengths (365.2425-day year)', () => {
    const sat = mds[1];
    expect(sat.label).toBe('Saturn');
    expect((sat.end - sat.start) / DAY_MS).toBeCloseTo(19 * 365.2425, 6);
  });

  it('AD = MD × AD / 120 and the sequence starts with the MD lord', () => {
    const sat = mds[1];
    const ads = vimshottariSubPeriods(sat);
    expect(ads.map((a) => a.label)).toEqual(['Saturn', 'Mercury', 'Ketu', 'Venus', 'Sun', 'Moon', 'Mars', 'Rahu', 'Jupiter']);
    expect(ads[0].end - ads[0].start).toBeCloseTo((19 * 19 * Y) / 120, 0);
    expectContiguous(ads);
    expect(ads[0].start).toBe(sat.start);
    expect(ads.at(-1)!.end).toBe(sat.end);
  });

  it('5 levels partition each parent exactly', () => {
    let p = mds[2];
    for (let level = 2; level <= 5; level++) {
      const kids = vimshottariSubPeriods(p);
      expect(kids).toHaveLength(9);
      expect(kids.every((k) => k.level === level)).toBe(true);
      expectContiguous(kids);
      expect(kids[0].start).toBe(p.start);
      expect(kids.at(-1)!.end).toBe(p.end);
      const sum = kids.reduce((s, k) => s + (k.end - k.start), 0);
      expect(Math.abs(sum - (p.end - p.start))).toBeLessThan(2);
      p = kids[4];
    }
    expect(vimshottariSubPeriods(p)).toHaveLength(0); // no level 6
    expect(p.path).toHaveLength(4);
  });

  it('birth balance MD: sub-periods divide the nominal span and are clipped at birth', () => {
    const first = mds[0];
    expect(first.nominalStart).toBeLessThan(birth);
    const ads = vimshottariSubPeriods(first);
    expect(ads[0].start).toBe(birth);
    expect(ads.length).toBeLessThan(9);
    expect(ads.at(-1)!.end).toBe(first.end);
    // nominal AD lengths are preserved for unclipped ADs
    const last = ads.at(-1)!;
    expect(last.label).toBe('Rahu');
    expect(last.end - last.start).toBeCloseTo((16 * 18 * Y) / 120, -1);
  });

  it('active chain returns MD..PrD that contain the instant', () => {
    const t = birth + 33.3 * Y;
    const chain = vimshottariActive(mds, t);
    expect(chain).toHaveLength(5);
    chain.forEach((p) => expect(t >= p.start && t < p.end).toBe(true));
  });

  it('Savana 360-day year option', () => {
    const s = vimshottariMahadashas(birth, moon, 'savana');
    expect((s[1].end - s[1].start) / DAY_MS).toBeCloseTo(19 * 360, 6);
  });
});
