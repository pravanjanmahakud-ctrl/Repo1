import type { DashaPeriod } from '../dasha/types';
import type { SystemId } from '../export';
import { anchorOf, type Anchor } from './anchors';
import { createMachine } from './fsm';

/**
 * Drill-down explorer navigation. One status (`browsing`) whose context is the
 * selected system and an anchor path (MD → AD → …). Resolve the path with
 * `resolvePath` against the current model; never store periods.
 *
 *   SELECT_SYSTEM(s) → path []          OPEN(period) → path + period (if depth allows)
 *   UP_TO(n)         → path[0..n)       JUMP(periods) → path = periods (e.g. "Now")
 */
export type DrillState = { status: 'browsing'; system: SystemId; path: Anchor[] };

export type DrillEvent =
  | { type: 'SELECT_SYSTEM'; system: SystemId }
  | { type: 'OPEN'; period: DashaPeriod; maxDepth: number }
  | { type: 'UP_TO'; depth: number }
  | { type: 'JUMP'; periods: DashaPeriod[] };

export const drillMachine = createMachine<DrillState, DrillEvent>(
  'explorerDrill',
  { status: 'browsing', system: 'vimshottari', path: [] },
  {
    browsing: {
      SELECT_SYSTEM: (s, e) => (e.system === s.system ? s : { status: 'browsing', system: e.system, path: [] }),
      OPEN: (s, e) => (e.period.level < e.maxDepth ? { ...s, path: [...s.path.slice(0, e.period.level - 1), anchorOf(e.period)] } : s),
      UP_TO: (s, e) => ({ ...s, path: s.path.slice(0, Math.max(0, e.depth)) }),
      JUMP: (s, e) => ({ ...s, path: e.periods.map(anchorOf) }),
    },
  },
);
