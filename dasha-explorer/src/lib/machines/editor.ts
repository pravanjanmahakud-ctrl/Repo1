import type { BirthProfile } from '../dasha/engine';
import { createMachine } from './fsm';

/**
 * Birth-profile editor dialog.
 *
 *   closed ──NEW(draft)──▶ creating(draft) ──CLOSE──▶ closed
 *   closed ──EDIT(p)────▶ editing(p)      ──CLOSE──▶ closed
 */
export type EditorState =
  | { status: 'closed' }
  | { status: 'creating'; draft: BirthProfile }
  | { status: 'editing'; profile: BirthProfile };

export type EditorEvent = { type: 'NEW'; draft: BirthProfile } | { type: 'EDIT'; profile: BirthProfile } | { type: 'CLOSE' };

export const editorMachine = createMachine<EditorState, EditorEvent>(
  'profileEditor',
  { status: 'closed' },
  {
    closed: {
      NEW: (_, e) => ({ status: 'creating', draft: e.draft }),
      EDIT: (_, e) => ({ status: 'editing', profile: e.profile }),
    },
    creating: { CLOSE: () => ({ status: 'closed' }) },
    editing: { CLOSE: () => ({ status: 'closed' }) },
  },
);
