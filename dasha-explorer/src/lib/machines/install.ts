import { createMachine } from './fsm';

/**
 * Installing the artifact as a Claude desktop app.
 *
 *   probing ─PROBED─▶ unavailable | available | installed | inApp
 *   available ─REQUEST─▶ requesting ─REQUEST_DONE─▶ installed | available (cancelled/failed) | unavailable
 *   installed ─OPEN─▶ opening ─OPEN_DONE─▶ installed
 *
 * `inApp` = running inside the installed app's own window (no button shown).
 */
export type InstallState =
  | { status: 'probing' }
  | { status: 'unavailable' }
  | { status: 'available'; lastResult?: 'cancelled' | 'failed' }
  | { status: 'requesting' }
  | { status: 'installed' }
  | { status: 'opening' }
  | { status: 'inApp' };

export type InstallEvent =
  | { type: 'PROBED'; result: 'available' | 'installed' | 'unavailable'; inApp: boolean }
  | { type: 'REQUEST' }
  | { type: 'REQUEST_DONE'; result: 'installed' | 'cancelled' | 'unavailable' | 'failed' }
  | { type: 'OPEN' }
  | { type: 'OPEN_DONE' };

export const installMachine = createMachine<InstallState, InstallEvent>(
  'desktopInstall',
  { status: 'probing' },
  {
    probing: { PROBED: (_, e) => (e.inApp ? { status: 'inApp' } : { status: e.result }) },
    unavailable: {},
    available: { REQUEST: () => ({ status: 'requesting' }) },
    requesting: {
      REQUEST_DONE: (_, e) =>
        e.result === 'installed'
          ? { status: 'installed' }
          : e.result === 'unavailable'
            ? { status: 'unavailable' }
            : { status: 'available', lastResult: e.result },
    },
    installed: { OPEN: () => ({ status: 'opening' }) },
    opening: { OPEN_DONE: () => ({ status: 'installed' }) },
    inApp: {},
  },
);
