/** Grahas used across all three dasha systems. */
export type Planet =
  | 'Sun'
  | 'Moon'
  | 'Mars'
  | 'Mercury'
  | 'Jupiter'
  | 'Venus'
  | 'Saturn'
  | 'Rahu'
  | 'Ketu';

export const PLANETS: readonly Planet[] = [
  'Sun',
  'Moon',
  'Mars',
  'Mercury',
  'Jupiter',
  'Venus',
  'Saturn',
  'Rahu',
  'Ketu',
];

export const PLANET_ABBR: Record<Planet, string> = {
  Sun: 'Su',
  Moon: 'Mo',
  Mars: 'Ma',
  Mercury: 'Me',
  Jupiter: 'Ju',
  Venus: 'Ve',
  Saturn: 'Sa',
  Rahu: 'Ra',
  Ketu: 'Ke',
};

/** Signs, 0 = Aries … 11 = Pisces. */
export const SIGNS = [
  'Aries',
  'Taurus',
  'Gemini',
  'Cancer',
  'Leo',
  'Virgo',
  'Libra',
  'Scorpio',
  'Sagittarius',
  'Capricorn',
  'Aquarius',
  'Pisces',
] as const;
export type SignName = (typeof SIGNS)[number];

export const SIGN_SANSKRIT = [
  'Mesha',
  'Vrishabha',
  'Mithuna',
  'Karka',
  'Simha',
  'Kanya',
  'Tula',
  'Vrischika',
  'Dhanu',
  'Makara',
  'Kumbha',
  'Meena',
] as const;

/** Primary lord of each sign (Scorpio/Aquarius co-lords handled in Chara Dasha). */
export const SIGN_LORD: readonly Planet[] = [
  'Mars',
  'Venus',
  'Mercury',
  'Moon',
  'Sun',
  'Mercury',
  'Venus',
  'Mars',
  'Jupiter',
  'Saturn',
  'Saturn',
  'Jupiter',
];

/** Exaltation sign index per graha (Rahu Taurus / Ketu Scorpio – common Parashari view). */
export const EXALTATION: Record<Planet, number> = {
  Sun: 0,
  Moon: 1,
  Mars: 9,
  Mercury: 5,
  Jupiter: 3,
  Venus: 11,
  Saturn: 6,
  Rahu: 1,
  Ketu: 7,
};

export const DEBILITATION: Record<Planet, number> = Object.fromEntries(
  PLANETS.map((p) => [p, (EXALTATION[p] + 6) % 12]),
) as Record<Planet, number>;

export const NAKSHATRAS = [
  'Ashwini',
  'Bharani',
  'Krittika',
  'Rohini',
  'Mrigashira',
  'Ardra',
  'Punarvasu',
  'Pushya',
  'Ashlesha',
  'Magha',
  'Purva Phalguni',
  'Uttara Phalguni',
  'Hasta',
  'Chitra',
  'Swati',
  'Vishakha',
  'Anuradha',
  'Jyeshtha',
  'Mula',
  'Purva Ashadha',
  'Uttara Ashadha',
  'Shravana',
  'Dhanishta',
  'Shatabhisha',
  'Purva Bhadrapada',
  'Uttara Bhadrapada',
  'Revati',
] as const;

/** One nakshatra = 13°20' = 800 arc-minutes. */
export const NAKSHATRA_SPAN_DEG = 360 / 27;
export const NAKSHATRA_SPAN_MIN = 800;

export const signOf = (lon: number): number => Math.floor(norm360(lon) / 30) % 12;

export function norm360(x: number): number {
  const r = x % 360;
  return r < 0 ? r + 360 : r;
}

/** Format degrees as D°MM'SS" (truncated, never rounds up to 60"). */
export function formatDMS(deg: number, opts: { withinSign?: boolean } = {}): string {
  let d = norm360(deg);
  if (opts.withinSign) d = d % 30;
  const totalSec = Math.floor(d * 3600 + 1e-7);
  const D = Math.floor(totalSec / 3600);
  const M = Math.floor((totalSec % 3600) / 60);
  const S = totalSec % 60;
  return `${D}°${String(M).padStart(2, '0')}'${String(S).padStart(2, '0')}"`;
}
