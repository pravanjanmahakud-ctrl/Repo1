/**
 * Ayanamsha models.
 *
 * Each ayanamsha is defined, exactly as in the Swiss Ephemeris, as a fixed
 * offset of the sidereal zero-point at a reference epoch, carried forward by
 * the general precession in longitude (IAU 2006, Capitaine et al. 2003).
 * The J2000 values below were taken from Swiss Ephemeris 2.10
 * (`swe_get_ayanamsa_ut`) and reproduce it to < 0.5" between 1800 and 2200.
 *
 * The values are *mean* ayanamshas (no nutation) – sidereal positions are
 * therefore taken from the mean equinox of date (true longitude − Δψ).
 */
export type AyanamshaId = 'lahiri' | 'raman' | 'kp';

export const AYANAMSHA_LABEL: Record<AyanamshaId, string> = {
  lahiri: 'Lahiri (Chitrapaksha)',
  raman: 'B.V. Raman',
  kp: 'Krishnamurti (KP)',
};

/** Ayanamsha value at J2000.0 (2000-01-01 12:00 TT), in degrees. */
const AT_J2000: Record<AyanamshaId, number> = {
  lahiri: 23.857092,
  raman: 22.410791,
  kp: 23.76024,
};

/** General precession in longitude p_A (arcsec), T = Julian centuries TT from J2000. */
export function generalPrecessionArcsec(T: number): number {
  return (
    5028.796195 * T +
    1.1054348 * T ** 2 +
    0.00007964 * T ** 3 -
    0.000023857 * T ** 4 -
    0.0000000383 * T ** 5
  );
}

/** Mean ayanamsha in degrees for a time expressed as TT days since J2000. */
export function ayanamshaDeg(id: AyanamshaId, ttDaysSinceJ2000: number): number {
  const T = ttDaysSinceJ2000 / 36525;
  return AT_J2000[id] + generalPrecessionArcsec(T) / 3600;
}
