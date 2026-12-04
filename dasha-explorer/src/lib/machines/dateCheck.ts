import { localToUtc } from '../astro/time';

/** "Check any date" input → explicit state. */
export type DateCheckInput = { status: 'empty' } | { status: 'beforeBirth'; at: number } | { status: 'ready'; at: number };

export function parseDateCheck(value: string, zone: string | number, birthMs: number): DateCheckInput {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(value);
  if (!m) return { status: 'empty' };
  const at = localToUtc({ year: +m[1], month: +m[2], day: +m[3], hour: +m[4], minute: +m[5], second: 0 }, zone).getTime();
  if (Number.isNaN(at)) return { status: 'empty' };
  return at < birthMs ? { status: 'beforeBirth', at } : { status: 'ready', at };
}
