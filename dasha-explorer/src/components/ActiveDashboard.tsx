import { Activity } from 'lucide-react';
import type { DashaModel } from '../lib/dasha/engine';
import { fmtDate } from '../lib/format';
import { AlignmentView } from './AlignmentView';
import { Card } from './ui';

export function ActiveDashboard({ model, now }: { model: DashaModel; now: number }) {
  return (
    <Card
      title="Current active dasha"
      icon={<Activity size={16} className="text-emerald-500" />}
      actions={
        <span className="flex items-center gap-1.5 text-xs text-slate-500 tnum">
          <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" /> Live · {fmtDate(now, model.zone)} (birth-place time)
        </span>
      }
    >
      <AlignmentView model={model} at={now} />
    </Card>
  );
}
