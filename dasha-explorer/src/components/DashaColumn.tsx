import type { Planet } from '../lib/astro/constants';
import { LEVEL_ABBR, LEVEL_NAMES, type DashaPeriod, type YearBasis } from '../lib/dasha/types';
import { fmtDate, formatDuration, progress } from '../lib/format';
import { PlanetChip, ProgressBar } from './ui';
import { cx } from './theme';

interface Props {
  title: string;
  accent: string;
  chain: DashaPeriod[];
  at: number;
  zone: string | number;
  basis: YearBasis;
  shared?: Set<Planet>;
  showSign?: boolean;
}

/** Vertical list of the active period at each level for one dasha system. */
export function DashaColumn({ title, accent, chain, at, zone, basis, shared, showSign }: Props) {
  return (
    <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
      <div className="mb-2 flex items-center gap-2">
        <span className="h-2.5 w-2.5 rounded-sm" style={{ background: accent }} />
        <h3 className="text-sm font-semibold">{title}</h3>
      </div>
      {chain.length === 0 && <p className="text-xs text-slate-500">Outside computed range.</p>}
      <ol className="space-y-2.5">
        {chain.map((p, i) => {
          const lord = p.lords[0];
          return (
            <li key={i} className={cx('rounded-lg px-2 py-1.5', shared?.has(lord) && 'bg-amber-50 dark:bg-amber-500/10')}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="flex items-center gap-2">
                  <span className="w-8 text-[11px] font-semibold text-slate-500" title={LEVEL_NAMES[i]}>
                    {LEVEL_ABBR[i]}
                  </span>
                  {showSign ? (
                    <span className="flex items-center gap-1.5">
                      <span className="text-sm font-semibold">{p.label}</span>
                      <PlanetChip planet={lord} highlight={shared?.has(lord)} />
                    </span>
                  ) : (
                    <PlanetChip planet={lord} label={p.label} highlight={shared?.has(lord)} size="md" />
                  )}
                </span>
                <span className="text-[11px] text-slate-500 tnum">{formatDuration(p.end - p.start, basis)}</span>
              </div>
              <div className="mt-1 flex items-center gap-2 text-[11px] text-slate-500 tnum dark:text-slate-400">
                <span>{fmtDate(p.start, zone)}</span>
                <span className="flex-1">
                  <ProgressBar value={progress(p.start, p.end, at)} color={accent} />
                </span>
                <span>{fmtDate(p.end, zone)}</span>
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
