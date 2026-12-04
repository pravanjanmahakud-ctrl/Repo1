import type { DashaPeriod } from '../dasha/types';
import { anchorOf, type Anchor } from './anchors';
import { createMachine } from './fsm';

/**
 * Timeline zoom.
 *
 *   full ──ZOOM(md)──▶ zoomed(anchor) ──ZOOM(other md)──▶ zoomed(other)
 *                        └──RESET──▶ full
 *
 * The zoomed MD is an anchor, re-resolved against the current model.
 */
export type ZoomState = { status: 'full' } | { status: 'zoomed'; anchor: Anchor };
export type ZoomEvent = { type: 'ZOOM'; period: DashaPeriod } | { type: 'RESET' };

const zoom = (_: ZoomState, e: { period: DashaPeriod }): ZoomState => ({ status: 'zoomed', anchor: anchorOf(e.period) });

export const zoomMachine = createMachine<ZoomState, ZoomEvent>(
  'timelineZoom',
  { status: 'full' },
  {
    full: { ZOOM: zoom },
    zoomed: { ZOOM: zoom, RESET: () => ({ status: 'full' }) },
  },
);
