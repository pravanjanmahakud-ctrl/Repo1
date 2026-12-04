import tzlookup from 'tz-lookup';
import { CITIES } from './cities';

export interface PlaceResult {
  label: string;
  lat: number;
  lon: number;
  timeZone: string;
  source: 'offline' | 'osm';
}

export function timeZoneFor(lat: number, lon: number): string {
  try {
    return tzlookup(lat, lon);
  } catch {
    return 'UTC';
  }
}

const fold = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

export function searchOffline(q: string, limit = 8): PlaceResult[] {
  const n = fold(q.trim());
  if (!n) return [];
  return CITIES.filter(([name, country]) => fold(`${name} ${country}`).includes(n))
    .sort((a, b) => Number(!fold(a[0]).startsWith(n)) - Number(!fold(b[0]).startsWith(n)))
    .slice(0, limit)
    .map(([name, country, lat, lon, timeZone]) => ({ label: `${name}, ${country}`, lat, lon, timeZone, source: 'offline' }));
}

/** OpenStreetMap Nominatim (free, no key). Callers must debounce (policy: ≤ 1 req/s). */
export async function searchNominatim(q: string, signal?: AbortSignal): Promise<PlaceResult[]> {
  const url = new URL('https://nominatim.openstreetmap.org/search');
  url.searchParams.set('q', q);
  url.searchParams.set('format', 'jsonv2');
  url.searchParams.set('limit', '8');
  url.searchParams.set('addressdetails', '0');
  const res = await fetch(url, { signal, headers: { Accept: 'application/json' } });
  if (!res.ok) throw new Error(`Nominatim ${res.status}`);
  const rows = (await res.json()) as { display_name: string; lat: string; lon: string }[];
  return rows.map((r) => {
    const lat = Number(r.lat);
    const lon = Number(r.lon);
    return { label: r.display_name, lat, lon, timeZone: timeZoneFor(lat, lon), source: 'osm' as const };
  });
}
