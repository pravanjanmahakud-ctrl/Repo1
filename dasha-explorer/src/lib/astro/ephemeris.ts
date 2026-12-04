import * as Astro from 'astronomy-engine';
import { ayanamshaDeg, type AyanamshaId } from './ayanamsha';
import {
  NAKSHATRAS,
  NAKSHATRA_SPAN_DEG,
  PLANETS,
  type Planet,
  norm360,
  signOf,
} from './constants';

export type NodeType = 'mean' | 'true';

export interface PlanetPosition {
  planet: Planet;
  /** Sidereal longitude 0–360°. */
  lon: number;
  sign: number;
  degInSign: number;
  retrograde: boolean;
}

export interface NakshatraInfo {
  /** 1–27. */
  number: number;
  name: string;
  pada: number;
  /** Arc already traversed in the nakshatra, in arc-minutes (0–800). */
  elapsedMin: number;
  /** Remaining arc in arc-minutes (0–800]. */
  remainingMin: number;
}

export interface BirthChart {
  utc: Date;
  ayanamsha: AyanamshaId;
  ayanamshaDeg: number;
  ascendant: number;
  ascSign: number;
  planets: Record<Planet, PlanetPosition>;
  moonNakshatra: NakshatraInfo;
}

const BODY: Partial<Record<Planet, Astro.Body>> = {
  Sun: Astro.Body.Sun,
  Moon: Astro.Body.Moon,
  Mars: Astro.Body.Mars,
  Mercury: Astro.Body.Mercury,
  Jupiter: Astro.Body.Jupiter,
  Venus: Astro.Body.Venus,
  Saturn: Astro.Body.Saturn,
};

/** Tropical apparent longitude referred to the true equinox of date. */
function trueTropicalLon(planet: Planet, time: Astro.AstroTime): number {
  if (planet === 'Moon') return Astro.EclipticGeoMoon(time).lon;
  const vec = Astro.GeoVector(BODY[planet]!, time, true);
  return Astro.Ecliptic(vec).elon;
}

/** Mean lunar node (Rahu), tropical, mean equinox of date – Meeus eq. 47.7. */
export function meanNodeLon(time: Astro.AstroTime): number {
  const T = time.tt / 36525;
  return norm360(
    125.0445479 - 1934.1362891 * T + 0.0020754 * T ** 2 + T ** 3 / 467441 - T ** 4 / 60616000,
  );
}

/**
 * True node: mean node plus the principal periodic terms (Meeus ch. 47 / Chapront).
 * Accurate to ~0.01° which is ample for sign/degree based work.
 */
export function trueNodeLon(time: Astro.AstroTime): number {
  const T = time.tt / 36525;
  const D = (297.8501921 + 445267.1114034 * T) * Astro.DEG2RAD;
  const M = (357.5291092 + 35999.0502909 * T) * Astro.DEG2RAD;
  const Mp = (134.9633964 + 477198.8675055 * T) * Astro.DEG2RAD;
  const F = (93.272095 + 483202.0175233 * T) * Astro.DEG2RAD;
  const corr =
    -1.4979 * Math.sin(2 * (D - F)) -
    0.15 * Math.sin(M) -
    0.1226 * Math.sin(2 * D) +
    0.1176 * Math.sin(2 * F) -
    0.0801 * Math.sin(2 * (Mp - F));
  return norm360(meanNodeLon(time) + corr);
}

/** Converts a true-equinox tropical longitude to sidereal (mean ayanamsha, nutation removed). */
function toSidereal(trueLon: number, time: Astro.AstroTime, ayan: number): number {
  const dpsiDeg = Astro.e_tilt(time).dpsi / 3600;
  return norm360(trueLon - dpsiDeg - ayan);
}

export function siderealLongitude(
  planet: Planet,
  date: Date,
  ayanamsha: AyanamshaId = 'lahiri',
  node: NodeType = 'mean',
): number {
  const time = Astro.MakeTime(date);
  const ayan = ayanamshaDeg(ayanamsha, time.tt);
  if (planet === 'Rahu' || planet === 'Ketu') {
    const rahu = norm360((node === 'mean' ? meanNodeLon(time) : trueNodeLon(time)) - ayan);
    return planet === 'Rahu' ? rahu : norm360(rahu + 180);
  }
  return toSidereal(trueTropicalLon(planet, time), time, ayan);
}

/**
 * Sidereal ascendant for a UTC instant and geographic position (east longitude +).
 * Uses apparent sidereal time and true obliquity, then removes nutation.
 */
export function siderealAscendant(
  date: Date,
  latitude: number,
  longitude: number,
  ayanamsha: AyanamshaId = 'lahiri',
): number {
  const time = Astro.MakeTime(date);
  const tilt = Astro.e_tilt(time);
  const ramc = norm360(Astro.SiderealTime(time) * 15 + longitude) * Astro.DEG2RAD;
  const eps = tilt.tobl * Astro.DEG2RAD;
  const phi = latitude * Astro.DEG2RAD;
  const asc =
    Math.atan2(Math.cos(ramc), -(Math.sin(eps) * Math.tan(phi) + Math.cos(eps) * Math.sin(ramc))) *
    Astro.RAD2DEG;
  return toSidereal(asc, time, ayanamshaDeg(ayanamsha, time.tt));
}

export function nakshatraOf(lon: number): NakshatraInfo {
  const l = norm360(lon);
  const idx = Math.min(26, Math.floor(l / NAKSHATRA_SPAN_DEG));
  const elapsedMin = (l - idx * NAKSHATRA_SPAN_DEG) * 60;
  return {
    number: idx + 1,
    name: NAKSHATRAS[idx],
    pada: Math.min(4, Math.floor(elapsedMin / 200) + 1),
    elapsedMin,
    remainingMin: 800 - elapsedMin,
  };
}

export function computeChart(
  utc: Date,
  latitude: number,
  longitude: number,
  ayanamsha: AyanamshaId = 'lahiri',
  node: NodeType = 'mean',
): BirthChart {
  const time = Astro.MakeTime(utc);
  const planets = {} as Record<Planet, PlanetPosition>;
  const before = new Date(utc.getTime() - 3600_000);
  for (const p of PLANETS) {
    const lon = siderealLongitude(p, utc, ayanamsha, node);
    let retrograde = p === 'Rahu' || p === 'Ketu';
    if (p !== 'Sun' && p !== 'Moon' && !retrograde) {
      const prev = siderealLongitude(p, before, ayanamsha, node);
      retrograde = norm360(lon - prev + 180) - 180 < 0;
    }
    planets[p] = { planet: p, lon, sign: signOf(lon), degInSign: lon % 30, retrograde };
  }
  const ascendant = siderealAscendant(utc, latitude, longitude, ayanamsha);
  return {
    utc,
    ayanamsha,
    ayanamshaDeg: ayanamshaDeg(ayanamsha, time.tt),
    ascendant,
    ascSign: signOf(ascendant),
    planets,
    moonNakshatra: nakshatraOf(planets.Moon.lon),
  };
}
