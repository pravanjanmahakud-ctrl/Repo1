import { ChevronRight, Crosshair, Home, Layers } from 'lucide-react';
import { useMemo } from 'react';
import { childrenOf, type DashaModel } from '../lib/dasha/engine';
import { activeChain, LEVEL_ABBR, LEVEL_NAMES, contains } from '../lib/dasha/types';
import { SYSTEM_DEPTH, SYSTEM_LABEL, type SystemId } from '../lib/export';
import { fmtDate, formatDuration, progress } from '../lib/format';
import { drillMachine, resolvePath, useMachine } from '../lib/machines';
import { SYSTEM_ACCENT, cx } from './theme';
import { Button, Card, PlanetChip, ProgressBar, Segmented } from './ui';

export function Explorer({ model, now }: { model: DashaModel; now: number }) {
  const [nav, send] = useMachine(drillMachine);
  const { system } = nav;
  const depth = SYSTEM_DEPTH[system];
  const children = useMemo(() => (p: Parameters<typeof childrenOf>[1]) => childrenOf(model, p), [model]);
  // Anchors are resolved against the *current* model, so recalculations never show stale dates.
  const stack = useMemo(() => resolvePath(model[system].mahadashas, nav.path, children), [model, system, nav.path, children]);
  const parent = stack.at(-1);
  const list = useMemo(() => (parent ? children(parent) : model[system].mahadashas), [model, parent, system, children]);
  const level = parent ? parent.level + 1 : 1;
  const accent = SYSTEM_ACCENT[system];

  const jumpToNow = () => send({ type: 'JUMP', periods: activeChain(model[system].mahadashas, now, children, depth - 1) });

  return (
    <Card
      title="Drill-down explorer"
      icon={<Layers size={16} className="text-indigo-500" />}
      actions={
        <>
          <Segmented
            value={system}
            onChange={(s: SystemId) => send({ type: 'SELECT_SYSTEM', system: s })}
            options={(['vimshottari', 'yogini', 'chara'] as SystemId[]).map((s) => ({ value: s, label: SYSTEM_LABEL[s] }))}
          />
          <Button onClick={jumpToNow} title="Open the currently running periods">
            <Crosshair size={14} /> Now
          </Button>
        </>
      }
    >
      <nav aria-label="Breadcrumb" data-depth={stack.length} className="sticky top-14 z-10 -mx-4 -mt-4 mb-3 flex flex-wrap items-center gap-1 border-b border-slate-100 bg-white/90 px-4 py-2 text-sm backdrop-blur dark:border-slate-800 dark:bg-slate-900/90">
        <button onClick={() => send({ type: 'UP_TO', depth: 0 })} className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-medium hover:bg-slate-100 dark:hover:bg-slate-800">
          <Home size={13} /> {SYSTEM_LABEL[system]}
        </button>
        {stack.map((p, i) => (
          <span key={i} className="inline-flex items-center gap-1">
            <ChevronRight size={14} className="text-slate-400" />
            <button onClick={() => send({ type: 'UP_TO', depth: i + 1 })} aria-current={i === stack.length - 1 ? 'page' : undefined} className="rounded px-1.5 py-0.5 hover:bg-slate-100 dark:hover:bg-slate-800">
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
                  onClick={() => canDrill && send({ type: 'OPEN', period: p, maxDepth: depth })}
                  onKeyDown={(e) => canDrill && (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), send({ type: 'OPEN', period: p, maxDepth: depth }))}
                  tabIndex={canDrill ? 0 : undefined}
                  data-state={active ? 'active' : past ? 'past' : 'future'}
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
