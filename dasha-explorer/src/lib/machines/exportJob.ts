import { createMachine } from './fsm';

/**
 * One export at a time.
 *
 *   idle / saved / failed ──START(format)──▶ saving(format) ──SUCCESS──▶ saved
 *                                                          └──FAILURE──▶ failed
 *
 * START is not accepted while saving, so double clicks cannot start a second job.
 */
export type ExportFormat = 'json' | 'csv' | 'pdf';

export type ExportState =
  | { status: 'idle' }
  | { status: 'saving'; format: ExportFormat }
  | { status: 'saved'; format: ExportFormat; filename: string }
  | { status: 'failed'; format: ExportFormat; message: string };

export type ExportEvent =
  | { type: 'START'; format: ExportFormat }
  | { type: 'SUCCESS'; filename: string }
  | { type: 'FAILURE'; message: string };

const start = (_: ExportState, e: { format: ExportFormat }): ExportState => ({ status: 'saving', format: e.format });

export const exportMachine = createMachine<ExportState, ExportEvent>(
  'export',
  { status: 'idle' },
  {
    idle: { START: start },
    saving: {
      SUCCESS: (s, e) => ({ status: 'saved', format: s.format, filename: e.filename }),
      FAILURE: (s, e) => ({ status: 'failed', format: s.format, message: e.message }),
    },
    saved: { START: start },
    failed: { START: start },
  },
);
