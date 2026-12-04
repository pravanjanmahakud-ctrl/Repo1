import { describe, expect, it } from 'vitest';
import { ayanamshaDeg } from '../src/lib/astro/ayanamsha';
import { PLANETS, formatDMS } from '../src/lib/astro/constants';
import { computeChart, nakshatraOf } from '../src/lib/astro/ephemeris';

/** Reference values generated with Swiss Ephemeris 2.10 (pyswisseph, Lahiri, mean node, Whole-sign asc). */
const SWE_CASES: [number, number, number, number, number, number, number[]][] = [
  // y, m, d, UT hours, lat, lon, [asc, Su, Mo, Ma, Me, Ju, Ve, Sa, Ra, Ke]
  [1950, 3, 15, 4.5, 28.6139, 77.209, [37.5612, 330.8654, 291.2312, 161.9188, 319.1757, 300.4443, 288.324, 142.2564, 345.0761, 165.0761]],
  [1985, 7, 22, 13.25, 19.076, 72.8777, [268.5543, 96.0151, 154.0586, 94.6544, 120.4467, 290.0271, 54.1179, 207.8239, 20.7706, 200.7706]],
  [2000, 1, 1, 0, 51.5, -0.12, [163.0896, 256.006, 193.4402, 303.7223, 247.2586, 1.3799, 217.1082, 16.5526, 101.2139, 281.2139]],
  [2024, 2, 29, 18.75, 40.71, -74.0, [89.8455, 316.4765, 193.6361, 288.5544, 317.7175, 17.0836, 292.0289, 315.6931, 353.5181, 173.5181]],
  [1900, 6, 1, 6, 13.08, 80.27, [127.6729, 47.7964, 92.4161, 18.5938, 50.2288, 222.9669, 87.2773, 250.8613, 228.6809, 48.6809]],
];

const ORDER = ['Sun', 'Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn', 'Rahu', 'Ketu'] as const;
const angDiff = (a: number, b: number) => Math.abs(((a - b + 540) % 360) - 180);

describe('sidereal ephemeris vs Swiss Ephemeris', () => {
  for (const [y, m, d, h, lat, lon, ref] of SWE_CASES) {
    it(`${y}-${m}-${d} ${h}h UT`, () => {
      const c = computeChart(new Date(Date.UTC(y, m - 1, d) + h * 3600e3), lat, lon, 'lahiri', 'mean');
      expect(angDiff(c.ascendant, ref[0])).toBeLessThan(0.003);
      ORDER.forEach((p, i) => {
        const tol = p === 'Moon' ? 0.003 : 0.005; // ≤ 18" planets, ≤ 11" Moon
        expect(angDiff(c.planets[p].lon, ref[i + 1]), p).toBeLessThan(tol);
      });
      expect(Object.keys(c.planets).sort()).toEqual([...PLANETS].sort());
    });
  }
});

describe('ayanamsha', () => {
  // Swiss Ephemeris swe_get_ayanamsa_ut at Jan 1, 12h UT
  const ref = {
    lahiri: [[1900, 22.46055], [1950, 23.158744], [2000, 23.857092], [2050, 24.555632], [2100, 25.254287]],
    raman: [[1900, 21.014248], [2000, 22.410791], [2100, 23.807986]],
    kp: [[1900, 22.363697], [2000, 23.76024], [2100, 25.157435]],
  } as const;
  for (const [id, rows] of Object.entries(ref)) {
    it(id, () => {
      for (const [year, val] of rows) {
        const days = (Date.UTC(year, 0, 1, 12) - Date.UTC(2000, 0, 1, 12)) / 864e5;
        expect(Math.abs(ayanamshaDeg(id as keyof typeof ref, days) - val) * 3600).toBeLessThan(1);
      }
    });
  }
});

describe('nakshatra mapping', () => {
  it('boundaries and padas', () => {
    expect(nakshatraOf(0)).toMatchObject({ number: 1, name: 'Ashwini', pada: 1 });
    expect(nakshatraOf(13 + 20 / 60)).toMatchObject({ number: 2, name: 'Bharani', pada: 1 });
    expect(nakshatraOf(3 + 20 / 60 - 1e-9).pada).toBe(1);
    expect(nakshatraOf(3 + 20 / 60).pada).toBe(2);
    expect(nakshatraOf(359.99999)).toMatchObject({ number: 27, name: 'Revati', pada: 4 });
    expect(nakshatraOf(360)).toMatchObject({ number: 1 });
    expect(nakshatraOf(-0.5)).toMatchObject({ number: 27 });
  });
  it('formats DMS without rounding to 60"', () => {
    expect(formatDMS(359.9999999)).toBe(`359°59'59"`);
    expect(formatDMS(0)).toBe(`0°00'00"`);
    expect(formatDMS(45.5, { withinSign: true })).toBe(`15°30'00"`);
  });
});
