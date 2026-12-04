import { isValidTimeZone, parseOffset, tzOffsetMinutes } from '../astro/time';
import { profileBirthUtc, type BirthProfile } from '../dasha/engine';

/** UTC-offset override text → explicit state (a typo is `invalid`, never silently "auto"). */
export type OffsetInput = { status: 'auto' } | { status: 'valid'; minutes: number } | { status: 'invalid'; text: string };

export function parseOffsetInput(text: string): OffsetInput {
  if (!text.trim()) return { status: 'auto' };
  const minutes = parseOffset(text);
  return minutes === null ? { status: 'invalid', text } : { status: 'valid', minutes };
}

export type ProfileField = 'name' | 'date' | 'time' | 'lat' | 'lon' | 'timeZone' | 'offset';

export type ProfileValidation =
  | { status: 'valid'; birthUtc: Date; offsetMinutes: number; profile: BirthProfile }
  | { status: 'invalid'; errors: Partial<Record<ProfileField, string>> };

/** Validates a draft profile + offset text and returns the normalised profile to save. */
export function validateProfile(draft: BirthProfile, offset: OffsetInput, placeText: string): ProfileValidation {
  const errors: Partial<Record<ProfileField, string>> = {};
  if (!draft.name.trim()) errors.name = 'Enter a name';
  if (!/^\d{4}-\d{2}-\d{2}$/.test(draft.date)) errors.date = 'Enter a date';
  if (!/^\d{2}:\d{2}(:\d{2})?$/.test(draft.time)) errors.time = 'Enter a time';
  if (!Number.isFinite(draft.lat) || Math.abs(draft.lat) > 90) errors.lat = 'Latitude must be −90…90';
  if (!Number.isFinite(draft.lon) || Math.abs(draft.lon) > 180) errors.lon = 'Longitude must be −180…180';
  if (offset.status === 'invalid') errors.offset = 'Use a form like +05:30 or -08:00';
  if (offset.status === 'auto' && !isValidTimeZone(draft.timeZone)) errors.timeZone = 'Unknown time zone';
  if (Object.keys(errors).length) return { status: 'invalid', errors };

  const profile: BirthProfile = {
    ...draft,
    name: draft.name.trim(),
    time: draft.time.length === 5 ? `${draft.time}:00` : draft.time,
    place: placeText.trim() || draft.place,
    utcOffsetOverride: offset.status === 'valid' ? offset.minutes : null,
  };
  const birthUtc = profileBirthUtc(profile);
  if (Number.isNaN(birthUtc.getTime())) return { status: 'invalid', errors: { date: 'Invalid date' } };
  const offsetMinutes = profile.utcOffsetOverride ?? tzOffsetMinutes(profile.timeZone, birthUtc.getTime());
  return { status: 'valid', birthUtc, offsetMinutes, profile };
}
