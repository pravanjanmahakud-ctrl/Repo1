import { buildModel, type BirthProfile, type DashaModel, type Settings } from '../dasha/engine';
import type { YearBasis } from '../dasha/types';
import type { StoredState } from '../storage';

/**
 * Persisted app state (profiles, selection, settings, theme) as an explicit
 * event reducer. Every user intent that changes saved data is one of these
 * events, which makes changes greppable, testable and replayable.
 */
export type AppEvent =
  | { type: 'SELECT_PROFILE'; id: string }
  | { type: 'UPSERT_PROFILE'; profile: BirthProfile }
  | { type: 'DELETE_PROFILE'; id: string }
  | { type: 'SET_YEAR_BASIS'; basis: YearBasis }
  | { type: 'TOGGLE_THEME' };

export function appReducer(s: StoredState, e: AppEvent): StoredState {
  switch (e.type) {
    case 'SELECT_PROFILE':
      return s.profiles.some((p) => p.id === e.id) ? { ...s, activeId: e.id } : s;
    case 'UPSERT_PROFILE': {
      const exists = s.profiles.some((p) => p.id === e.profile.id);
      const profiles = exists ? s.profiles.map((p) => (p.id === e.profile.id ? e.profile : p)) : [...s.profiles, e.profile];
      return { ...s, profiles, activeId: e.profile.id };
    }
    case 'DELETE_PROFILE': {
      const idx = s.profiles.findIndex((p) => p.id === e.id);
      if (idx < 0) return s;
      const profiles = s.profiles.filter((p) => p.id !== e.id);
      const activeId = s.activeId === e.id ? (profiles[Math.min(idx, profiles.length - 1)]?.id ?? null) : s.activeId;
      return { ...s, profiles, activeId };
    }
    case 'SET_YEAR_BASIS':
      return { ...s, settings: { ...s.settings, yearBasis: e.basis } };
    case 'TOGGLE_THEME':
      return { ...s, theme: s.theme === 'dark' ? 'light' : 'dark' };
  }
}

export function activeProfile(s: StoredState): BirthProfile | null {
  return s.profiles.find((p) => p.id === s.activeId) ?? s.profiles[0] ?? null;
}

/** What the main area shows. */
export type ViewState = { status: 'empty' } | { status: 'error'; message: string } | { status: 'ready'; model: DashaModel };

export function computeView(profile: BirthProfile | null, settings: Settings): ViewState {
  if (!profile) return { status: 'empty' };
  try {
    return { status: 'ready', model: buildModel(profile, settings) };
  } catch (e) {
    return { status: 'error', message: (e as Error).message || 'Unknown error' };
  }
}
