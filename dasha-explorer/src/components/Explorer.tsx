import { ChevronRight, Crosshair, Home, Layers } from 'lucide-react';
import { useMemo, useState } from 'react';
import { childrenOf, type DashaModel } from '../lib/dasha/engine';
import { SYSTEM_DEPTH, SYSTEM_LABEL, type SystemId } from '../lib/export';
import { LEVEL_ABBR, LEVEL_NAMES, contains, type DashaPeriod } from '../lib/dasha/types';
import { fmtDate, formatDuration, progress } from '../lib/format';
import { Button, Card, PlanetChip, ProgressBar, Segmented } from './ui';
import { SYSTEM_ACCENT, cx } from './theme';

export function Explorer({ model, now }: { model: DashaModel; now: number }) {
  const [system, setSystem] = useState<SystemId>('vimshottari');
  const [stack, setStack] = useState<DashaPeriod[]>([]);
  const depth = SYSTEM_DEPTH[system];
  const parent = stack.at(-1);
  const list = useMemo(() => (parent ? childrenOf(model, parent) : model[system].mahadashas), [model, parent, system]);
  const level = parent ? parent.level + 1 : 1;
  const accent = SYSTEM_ACCENT[system];

  const switchSystem = (s: SystemId) => {
    setSystem(s);
    setStack([]);
  };

  const jumpToNow = () => {
    const chain: DashaPeriod[] = [];
    let l = model[system].mahadashas;
    for (let i = 0; i < depth - 1; i++) {
      const hit = l.find((p) => contains(p, now));
      if (!hit) break;
      chain.push(hit);
      l = childrenOf(model, hit);
    }
    setStack(chain);
  };

  return (
    <Card
      title="Drill-down explorer"
      icon={<Layers size={16} className="text-indigo-500" />}
      actions={
        <>
          <Segmented
            value={system}
            onChange={switchSystem}
            options={(['vimshottari', 'yogini', 'chara'] as SystemId[]).map((s) => ({ value: s, label: SYSTEM_LABEL[s] }))}
          />
          <Button onClick={jumpToNow} title="Open the currently running periods">
            <Crosshair size={14} /> Now
          </Button>
        </>
      }
    >
      <nav className="sticky top-14 z-10 -mx-4 -mt-4 mb-3 flex flex-wrap items-center gap-1 border-b border-slate-100 bg-white/90 px-4 py-2 text-sm backdrop-blur dark:border-slate-800 dark:bg-slate-900/90">
        <button onClick={() => setStack([])} className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-medium hover:bg-slate-100 dark:hover:bg-slate-800">
          <Home size={13} /> {SYSTEM_LABEL[system]}
        </button>
        {stack.map((p, i) => (
          <span key={i} className="inline-flex items-center gap-1">
            <ChevronRight size={14} className="text-slate-400" />
            <button onClick={() => setStack(stack.slice(0, i + 1))} className="rounded px-1.5 py-0.5 hover:bg-slate-100 dark:hover:bg-slate-800">
              <span className="text-[11px] font-semibold text-slate-500">{LEVEL_ABBR[p.level - 1]}</span> {p.label}
            </button>
          </span>
        ))}
        <span className="ml-auto text-xs text-slate-500">{LEVEL_NAMES[level - 1]}s</span>
      </nav>
      <div className="overflow-x-auto">
        <table className="w-full text-sm tnum">
          <thead className="text-left text-xs uppercase tracking-wider text-slate-500">
            <tr>
              <th className="py-2 pr-2">{LEVEL_ABBR[level - 1]}</th>
              <th className="pr-2">Start</th>
              <th className="pr-2">End</th>
              <th className="pr-2">Duration</th>
              <th className="w-40 pr-2">Progress</th>
              <th />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {list.map((p, i) => {
              const active = contains(p, now);
              const past = p.end <= now;
              const canDrill = p.level < depth;
              return (
                <tr
                  key={i}
                  onClick={() => canDrill && setStack([...stack, p])}
                  className={cx(canDrill && 'cursor-pointer', 'transition hover:bg-slate-50 dark:hover:bg-slate-800/50', active && 'bg-indigo-50/70 dark:bg-indigo-500/10', past && 'text-slate-400 dark:text-slate-500')}
                >
                  <td className="py-2 pr-2">
                    <span className="flex items-center gap-2">
                      {system === 'chara' ? (
                        <>
                          <span className="font-semibold">{p.label}</span>
                          <PlanetChip planet={p.lords[0]} />
                        </>
                      ) : (
                        <PlanetChip planet={p.lords[0]} label={p.label} />
                      )}
                      {active && <span className="rounded bg-indigo-600 px-1.5 py-0.5 text-[10px] font-bold uppercase text-white">Now</span>}
                      {p.nominalStart !== undefined && <span className="text-[10px] text-slate-500" title={`Nominal start ${fmtDate(p.nominalStart, model.zone)}`}>balance</span>}
                    </span>
                  </td>
                  <td className="pr-2">{fmtDate(p.start, model.zone)}</td>
                  <td className="pr-2">{fmtDate(p.end, model.zone)}</td>
                  <td className="pr-2 text-xs">{formatDuration(p.end - p.start, model.yearBasis)}</td>
                  <td className="pr-2">
                    <ProgressBar value={progress(p.start, p.end, now)} color={accent} />
                  </td>
                  <td className="text-right">{canDrill && <ChevronRight size={16} className="inline text-slate-400" />}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
