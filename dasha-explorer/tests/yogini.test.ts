import { describe, expect, it } from 'vitest';
import { yearMs } from '../src/lib/dasha/types';
import { YOGINIS, yoginiActive, yoginiBalance, yoginiIndexForNakshatra, yoginiMahadashas, yoginiSubPeriods } from '../src/lib/dasha/yogini';

const Y = yearMs('gregorian');
const birth = Date.UTC(1988, 11, 31, 22, 0);

describe('Yogini dasha', () => {
  it('starting yogini = (nakshatra + 3) mod 8, 0 → 8', () => {
    expect(yoginiIndexForNakshatra(1)).toBe(4); // Ashwini → Bhramari
    expect(yoginiIndexForNakshatra(5)).toBe(8); // Mrigashira → Sankata (remainder 0)
    expect(yoginiIndexForNakshatra(6)).toBe(1); // Ardra → Mangala
    expect(yoginiIndexForNakshatra(27)).toBe(6); // Revati → Ulka
    expect(YOGINIS.reduce((s, y) => s + y.years, 0)).toBe(36);
  });

  it('balance from remaining nakshatra arc', () => {
    const b = yoginiBalance(0); // start of Ashwini → full Bhramari 4 yrs
    expect(b.yogini.name).toBe('Bhramari');
    expect(b.yogini.lord).toBe('Mars');
    expect(b.balanceYears).toBeCloseTo(4, 10);
    const half = yoginiBalance(4 * (40 / 3) + 20 / 3); // middle of Mrigashira
    expect(half.yogini.name).toBe('Sankata');
    expect(half.balanceYears).toBeCloseTo(4, 10);
  });

  it('mahadashas are contiguous, cyclic, and cover 120 years', () => {
    const mds = yoginiMahadashas(birth, 70);
    expect(mds[0].start).toBe(birth);
    for (let i = 1; i < mds.length; i++) expect(mds[i].start).toBe(mds[i - 1].end);
    expect(mds.at(-1)!.end).toBeGreaterThanOrEqual(birth + 120 * Y);
    expect(mds[1].label).toBe(YOGINIS[(YOGINIS.findIndex((y) => y.name === mds[0].label) + 1) % 8].name);
  });

  it('antardasha = MD × years / 36 down to 3 levels', () => {
    const mds = yoginiMahadashas(birth, 70);
    const md = mds[2];
    const ads = yoginiSubPeriods(md);
    expect(ads).toHaveLength(8);
    expect(ads[0].label).toBe(md.label);
    const y0 = YOGINIS.find((y) => y.name === md.label)!.years;
    expect(ads[0].end - ads[0].start).toBeCloseTo(((md.end - md.start) * y0) / 36, 0);
    expect(ads.at(-1)!.end).toBe(md.end);
    const pds = yoginiSubPeriods(ads[3]);
    expect(pds).toHaveLength(8);
    expect(yoginiSubPeriods(pds[0])).toHaveLength(0);
    expect(yoginiActive(mds, birth + 10 * Y)).toHaveLength(3);
  });
});
