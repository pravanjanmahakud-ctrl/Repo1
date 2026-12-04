import type { BirthProfile, Settings } from './dasha/engine';

const KEY = 'dasha-explorer:v1';

export interface StoredState {
  profiles: BirthProfile[];
  activeId: string | null;
  settings: Settings;
  theme: 'light' | 'dark';
}

export const SAMPLE_PROFILE: BirthProfile = {
  id: 'sample',
  name: 'Sample Native',
  date: '1985-07-22',
  time: '18:45:00',
  place: 'Mumbai, India',
  lat: 19.076,
  lon: 72.8777,
  timeZone: 'Asia/Kolkata',
  utcOffsetOverride: null,
  ayanamsha: 'lahiri',
  node: 'mean',
};

export function defaultState(): StoredState {
  const dark = typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches;
  return { profiles: [SAMPLE_PROFILE], activeId: SAMPLE_PROFILE.id, settings: { yearBasis: 'gregorian' }, theme: dark ? 'dark' : 'light' };
}

export function loadState(): StoredState {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return defaultState();
    const s = JSON.parse(raw) as StoredState;
    if (!Array.isArray(s.profiles)) return defaultState();
    return { ...defaultState(), ...s, settings: { ...defaultState().settings, ...s.settings } };
  } catch {
    return defaultState();
  }
}

export function saveState(s: StoredState): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(s));
  } catch {
    /* quota or privacy mode – ignore */
  }
}

export const newId = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
