import { ChartGantt, ZoomOut } from 'lucide-react';
import { useMemo } from 'react';
import { utcToLocal } from '../lib/astro/time';
import { childrenOf, type DashaModel } from '../lib/dasha/engine';
import type { DashaPeriod } from '../lib/dasha/types';
import { resolveAnchor, useMachine, zoomMachine } from '../lib/machines';
import { fmtDate, formatDuration } from '../lib/format';
import { Button, Card } from './ui';
import { PLANET_COLOR, SYSTEM_ACCENT } from './theme';

interface Row {
  name: string;
  accent: string;
  periods: DashaPeriod[];
  zoomable?: boolean;
}

export function Timeline({ model, now }: { model: DashaModel; now: number }) {
  const [zoomState, send] = useMachine(zoomMachine);
  const birth = model.birthUtc.getTime();
  // The zoomed MD is re-resolved against the current model (never a stale period).
  const zoom = zoomState.status === 'zoomed' ? resolveAnchor(model.vimshottari.mahadashas, zoomState.anchor) : null;

  const { from, to, rows } = useMemo(() => {
    const vMd = model.vimshottari.mahadashas;
    if (!zoom) {
      const to = Math.min(vMd.at(-1)!.end, birth + 120 * 365.2425 * 864e5);
      const rows: Row[] = [
        { name: 'Vimshottari MD', accent: SYSTEM_ACCENT.vimshottari, periods: vMd, zoomable: true },
        { name: 'Vimshottari AD', accent: SYSTEM_ACCENT.vimshottari, periods: vMd.flatMap((m) => childrenOf(model, m)) },
        { name: 'Yogini MD', accent: SYSTEM_ACCENT.yogini, periods: model.yogini.mahadashas },
        { name: 'Chara MD', accent: SYSTEM_ACCENT.chara, periods: model.chara.mahadashas },
      ];
      return { from: birth, to, rows };
    }
    const from = zoom.start;
    const to = zoom.end;
    const ads = childrenOf(model, zoom);
    const within = (list: DashaPeriod[]) => list.filter((p) => p.end > from && p.start < to);
    const yAd = within(model.yogini.mahadashas).flatMap((m) => within(childrenOf(model, m)));
    const cAd = within(model.chara.mahadashas).flatMap((m) => within(childrenOf(model, m)));
    const rows: Row[] = [
      { name: `${zoom.label} AD`, accent: SYSTEM_ACCENT.vimshottari, periods: ads },
      { name: `${zoom.label} PD`, accent: SYSTEM_ACCENT.vimshottari, periods: ads.flatMap((a) => childrenOf(model, a)) },
      { name: 'Yogini AD', accent: SYSTEM_ACCENT.yogini, periods: yAd },
      { name: 'Chara AD', accent: SYSTEM_ACCENT.chara, periods: cAd },
    ];
    return { from, to, rows };
  }, [model, zoom, birth]);

  const span = to - from;
  const pct = (t: number) => ((Math.min(Math.max(t, from), to) - from) / span) * 100;

  const ticks = useMemo(() => {
    const y0 = utcToLocal(from, model.zone).year;
    const y1 = utcToLocal(to, model.zone).year;
    const years = y1 - y0;
    const step = years > 60 ? 10 : years > 25 ? 5 : years > 8 ? 2 : 1;
    const out: { t: number; label: string }[] = [];
    for (let y = Math.ceil(y0 / step) * step; y <= y1; y += step) {
      const t = Date.UTC(y, 0, 1);
      const at = ((t - from) / (to - from)) * 100;
      if (at >= 2 && at <= 97) out.push({ t, label: String(y) }); // keep labels off the clipped edges
    }
    return out;
  }, [from, to, model.zone]);

  return (
    <Card
      data-state={zoom ? 'zoomed' : 'full'}
      title={zoom ? `Timeline · ${zoom.label} Mahadasha` : 'Timeline · 120 years from birth'}
      icon={<ChartGantt size={16} className="text-indigo-500" />}
      actions={
        zoom ? (
          <Button onClick={() => send({ type: 'RESET' })}>
            <ZoomOut size={14} /> Full life
          </Button>
        ) : (
          <span className="text-xs text-slate-500">Click a Vimshottari MD to zoom</span>
        )
      }
    >
      <div className="overflow-x-auto">
        <div className="min-w-[720px]">
          <div className="relative ml-32 h-6 border-b border-slate-200 text-[10px] text-slate-500 dark:border-slate-700">
            {ticks.map((k) => (
              <span key={k.t} className="absolute -translate-x-1/2 tnum" style={{ left: `${pct(k.t)}%` }}>
                {k.label}
              </span>
            ))}
          </div>
          <div className="relative">
            {rows.map((r) => (
              <div key={r.name} className="flex items-center gap-2 py-1.5">
                <div className="w-30 shrink-0 text-right text-xs font-medium" style={{ color: r.accent }}>
                  {r.name}
                </div>
                <div className="relative h-8 flex-1 overflow-hidden rounded-md bg-slate-100 dark:bg-slate-800">
                  {r.periods.map((p, i) => {
                    const left = pct(p.start);
                    const width = pct(p.end) - left;
                    if (width <= 0) return null;
                    const c = PLANET_COLOR[p.lords[0]];
                    return (
                      <button
                        key={i}
                        onClick={() => r.zoomable && send({ type: 'ZOOM', period: p })}
                        title={`${p.path.length ? p.path.join(' > ') + ' > ' : ''}${p.label} (${p.lords[0]})\n${fmtDate(p.start, model.zone)} → ${fmtDate(p.end, model.zone)}\n${formatDuration(p.end - p.start, model.yearBasis)}`}
                        className="absolute inset-y-0 overflow-hidden border-r border-white/70 text-[10px] font-semibold text-white transition hover:brightness-110 dark:border-slate-900/70"
                        style={{ left: `${left}%`, width: `${width}%`, background: c, cursor: r.zoomable ? 'zoom-in' : 'default' }}
                      >
                        {width > 3 && <span className="px-1">{p.label.slice(0, width > 6 ? 12 : 3)}</span>}
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
            {now > from && now < to && (
              <div className="pointer-events-none absolute inset-y-0 right-0 left-32">
                <div className="absolute inset-y-0 w-0.5 bg-red-500" style={{ left: `${pct(now)}%` }}>
                  <span className="absolute -top-1 left-1 rounded bg-red-500 px-1 text-[9px] font-bold text-white">TODAY</span>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </Card>
  );
}
