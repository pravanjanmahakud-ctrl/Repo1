import { createMachine } from './fsm';

/**
 * Two-step confirmation for a destructive action on one item (profile delete).
 *
 *   idle ──REQUEST(id)──▶ armed(id) ──REQUEST(same id)──▶ confirmed(id) ──DONE──▶ idle
 *                          │ REQUEST(other id) → armed(other id)
 *                          └ TIMEOUT / CANCEL → idle
 *
 * The armed state remembers *which* item it is for, so arming on one profile
 * and clicking delete on another can never delete without confirmation.
 */
export type ConfirmState = { status: 'idle' } | { status: 'armed'; id: string } | { status: 'confirmed'; id: string };

export type ConfirmEvent = { type: 'REQUEST'; id: string } | { type: 'TIMEOUT' } | { type: 'CANCEL' } | { type: 'DONE' };

export const CONFIRM_WINDOW_MS = 4000;

export const confirmMachine = createMachine<ConfirmState, ConfirmEvent>(
  'confirmDelete',
  { status: 'idle' },
  {
    idle: { REQUEST: (_, e) => ({ status: 'armed', id: e.id }) },
    armed: {
      REQUEST: (s, e) => (e.id === s.id ? { status: 'confirmed', id: s.id } : { status: 'armed', id: e.id }),
      TIMEOUT: () => ({ status: 'idle' }),
      CANCEL: () => ({ status: 'idle' }),
    },
    confirmed: { DONE: () => ({ status: 'idle' }) },
  },
);

export const isArmedFor = (s: ConfirmState, id: string | undefined) => s.status === 'armed' && s.id === id;
