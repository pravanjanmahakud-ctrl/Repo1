import { describe, expect, it } from 'vitest';
import { buildModel, snapshotAt } from '../src/lib/dasha/engine';
import { flatten, toCSV, toJSON } from '../src/lib/export';
import { SAMPLE_PROFILE } from '../src/lib/storage';

describe('engine integration (sample: Mumbai 1985-07-22 18:45 IST)', () => {
  const model = buildModel(SAMPLE_PROFILE, { yearBasis: 'gregorian' });

  it('converts IST to UTC and computes the chart', () => {
    expect(model.birthUtc.toISOString()).toBe('1985-07-22T13:15:00.000Z');
    // Swiss Ephemeris: Moon 154.0586° (Virgo, Uttara Phalguni), Asc 268.5543° (Sagittarius)
    expect(model.chart.planets.Moon.lon).toBeCloseTo(154.0586, 2);
    expect(model.chart.moonNakshatra.name).toBe('Uttara Phalguni');
    expect(model.chart.ascSign).toBe(8);
    expect(model.vimshottari.balance.lord).toBe('Sun');
  });

  it('snapshot has 5/3/2 levels and reports shared lords across systems', () => {
    const t = Date.UTC(2026, 11, 4);
    const s = snapshotAt(model, t);
    expect(s.vimshottari).toHaveLength(5);
    expect(s.yogini).toHaveLength(3);
    expect(s.chara).toHaveLength(2);
    for (const sh of s.shared) {
      const systems = new Set(sh.where.map((w) => w.split(' ')[0]));
      expect(systems.size).toBeGreaterThanOrEqual(2);
    }
  });

  it('exports consistent row counts', () => {
    const v3 = flatten(model, 'vimshottari', 3);
    expect(v3.filter((r) => r.level === 'MD')).toHaveLength(model.vimshottari.mahadashas.length);
    const csv = toCSV(model, { vimshottari: 2, yogini: 1, chara: 1 });
    const lines = csv.split('\n');
    expect(lines[0]).toMatch(/^system,level,path/);
    const json = JSON.parse(toJSON(model, { vimshottari: 2, yogini: 2, chara: 2 }));
    expect(json.vimshottari[0].children.length).toBeGreaterThan(0);
    expect(json.chara[0].children).toHaveLength(12);
  });
});

import { formatDuration } from '../src/lib/format';
describe('formatDuration', () => {
  it('formats long and short spans', () => {
    const D = 864e5;
    expect(formatDuration(19 * 365.2425 * D, 'gregorian')).toBe('19y');
    expect(formatDuration(1.95 * D, 'gregorian')).toBe('1d 22h');
    expect(formatDuration(0.5 * D, 'gregorian')).toBe('12h');
    expect(formatDuration(40 * D, 'savana')).toBe('1m 10d');
  });
});
