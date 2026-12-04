import { describe, expect, it } from 'vitest';
import { formatLocal, localToUtc, parseOffset, tzOffsetMinutes } from '../src/lib/astro/time';

describe('timezone handling', () => {
  it('IST modern offset', () => {
    const u = localToUtc({ year: 1985, month: 7, day: 22, hour: 18, minute: 45, second: 0 }, 'Asia/Kolkata');
    expect(u.toISOString()).toBe('1985-07-22T13:15:00.000Z');
  });
  it('IST war time +06:30 (1943)', () => {
    expect(tzOffsetMinutes('Asia/Kolkata', Date.UTC(1943, 5, 1))).toBe(390);
  });
  it('US DST historical', () => {
    const summer = localToUtc({ year: 1990, month: 7, day: 4, hour: 12, minute: 0, second: 0 }, 'America/New_York');
    const winter = localToUtc({ year: 1990, month: 1, day: 4, hour: 12, minute: 0, second: 0 }, 'America/New_York');
    expect(summer.getUTCHours()).toBe(16);
    expect(winter.getUTCHours()).toBe(17);
  });
  it('ambiguous fall-back time resolves to first occurrence', () => {
    const u = localToUtc({ year: 2023, month: 11, day: 5, hour: 1, minute: 30, second: 0 }, 'America/New_York');
    expect(u.toISOString()).toBe('2023-11-05T05:30:00.000Z');
  });
  it('leap day and manual offset override', () => {
    const u = localToUtc({ year: 2000, month: 2, day: 29, hour: 0, minute: 10, second: 5 }, 330);
    expect(u.toISOString()).toBe('2000-02-28T18:40:05.000Z');
    expect(formatLocal(u.getTime(), 330)).toBe('2000-02-29 00:10');
  });
  it('parses offsets', () => {
    expect(parseOffset('+5:30')).toBe(330);
    expect(parseOffset('UTC-08:00')).toBe(-480);
    expect(parseOffset('+0545')).toBe(345);
    expect(parseOffset('nonsense')).toBeNull();
  });
});
