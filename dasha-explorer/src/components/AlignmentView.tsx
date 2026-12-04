import { Link2 } from 'lucide-react';
import { snapshotAt, type DashaModel } from '../lib/dasha/engine';
import { DashaColumn } from './DashaColumn';
import { PlanetChip } from './ui';
import { SYSTEM_ACCENT } from './theme';

/** 3-column Vimshottari / Yogini / Chara view at an instant, with shared rulers highlighted. */
export function AlignmentView({ model, at }: { model: DashaModel; at: number }) {
  const snap = snapshotAt(model, at);
  const shared = new Set(snap.shared.map((s) => s.planet));
  return (
    <div className="space-y-3">
      <div className="grid gap-3 lg:grid-cols-3">
        <DashaColumn title="Vimshottari (master)" accent={SYSTEM_ACCENT.vimshottari} chain={snap.vimshottari} at={at} zone={model.zone} basis={model.yearBasis} shared={shared} />
        <DashaColumn title="Yogini" accent={SYSTEM_ACCENT.yogini} chain={snap.yogini} at={at} zone={model.zone} basis={model.yearBasis} shared={shared} />
        <DashaColumn title="Jaimini Chara" accent={SYSTEM_ACCENT.chara} chain={snap.chara} at={at} zone={model.zone} basis={model.yearBasis} shared={shared} showSign />
      </div>
      <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3 dark:border-amber-500/30 dark:bg-amber-500/5">
        <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-amber-800 dark:text-amber-300">
          <Link2 size={15} /> Cross-system confirmation
        </div>
        {snap.shared.length === 0 ? (
          <p className="text-xs text-slate-600 dark:text-slate-400">No planet rules periods in more than one system at this moment.</p>
        ) : (
          <ul className="space-y-1.5">
            {snap.shared.map((s) => (
              <li key={s.planet} className="flex flex-wrap items-center gap-2 text-xs">
                <PlanetChip planet={s.planet} highlight />
                <span className="text-slate-600 dark:text-slate-300">{s.where.join(' · ')}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
