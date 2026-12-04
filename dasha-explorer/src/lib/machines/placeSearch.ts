import type { PlaceResult } from '../geo/search';
import { createMachine } from './fsm';

/**
 * Online place search (OpenStreetMap) behind the offline city list.
 *
 *   idle ─TYPE(≥3 chars)─▶ debouncing ─DEBOUNCED─▶ searching ─RESOLVED─▶ ready
 *    ▲                        ▲                        │      └REJECTED─▶ failed
 *    └──── TYPE(<3) / RESET ──┴──── TYPE(≥3) ──────────┘ (any state)
 *
 * RESOLVED / REJECTED are accepted only in `searching` and only for the query
 * being searched, so a slow response for an old query can never overwrite a
 * newer one, and the spinner is exactly `status === 'searching'`.
 */
export const MIN_QUERY = 3;
export const DEBOUNCE_MS = 700;

export type SearchState =
  | { status: 'idle'; query: string }
  | { status: 'debouncing'; query: string }
  | { status: 'searching'; query: string }
  | { status: 'ready'; query: string; rows: PlaceResult[] }
  | { status: 'failed'; query: string };

export type SearchEvent =
  | { type: 'TYPE'; query: string }
  | { type: 'DEBOUNCED' }
  | { type: 'RESOLVED'; query: string; rows: PlaceResult[] }
  | { type: 'REJECTED'; query: string }
  | { type: 'RESET'; query: string };

const typed = (_: SearchState, e: { query: string }): SearchState =>
  e.query.trim().length >= MIN_QUERY ? { status: 'debouncing', query: e.query.trim() } : { status: 'idle', query: e.query.trim() };
const reset = (_: SearchState, e: { query: string }): SearchState => ({ status: 'idle', query: e.query.trim() });

export const placeSearchMachine = createMachine<SearchState, SearchEvent>(
  'placeSearch',
  { status: 'idle', query: '' },
  {
    idle: { TYPE: typed, RESET: reset },
    debouncing: { TYPE: typed, RESET: reset, DEBOUNCED: (s) => ({ status: 'searching', query: s.query }) },
    searching: {
      TYPE: typed,
      RESET: reset,
      RESOLVED: (s, e) => (e.query === s.query ? { status: 'ready', query: s.query, rows: e.rows } : s),
      REJECTED: (s, e) => (e.query === s.query ? { status: 'failed', query: s.query } : s),
    },
    ready: { TYPE: typed, RESET: reset },
    failed: { TYPE: typed, RESET: reset },
  },
);

/** Offline matches first, then online rows that are not near-duplicates of them. */
export function mergeResults(offline: PlaceResult[], s: SearchState): PlaceResult[] {
  if (s.status !== 'ready') return offline;
  const near = (a: PlaceResult, b: PlaceResult) => Math.abs(a.lat - b.lat) < 0.05 && Math.abs(a.lon - b.lon) < 0.05;
  return [...offline, ...s.rows.filter((r) => !offline.some((o) => near(o, r)))];
}
