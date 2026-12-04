import { CalendarSearch, RotateCcw } from 'lucide-react';
import { useState } from 'react';
import { formatLocal } from '../lib/astro/time';
import { parseDateCheck } from '../lib/machines';
import type { DashaModel } from '../lib/dasha/engine';
import { AlignmentView } from './AlignmentView';
import { Button, Card } from './ui';
import { inputCls } from './theme';

const toInput = (ms: number, zone: string | number) => formatLocal(ms, zone).replace(' ', 'T');

export function DateCheck({ model, now }: { model: DashaModel; now: number }) {
  const [value, setValue] = useState(() => toInput(now, model.zone));
  const [eventName, setEventName] = useState('');
  const input = parseDateCheck(value, model.zone, model.birthUtc.getTime());

  return (
    <Card data-state={input.status} title="Check any date · event cross-verification" icon={<CalendarSearch size={16} className="text-indigo-500" />}>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-400">Date & time (birth-place clock)</span>
          <input type="datetime-local" className={`${inputCls} tnum`} value={value} onChange={(e) => setValue(e.target.value)} />
        </label>
        <label className="block min-w-48 flex-1">
          <span className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-400">Event label (optional)</span>
          <input className={inputCls} value={eventName} placeholder="e.g. Marriage, job change…" onChange={(e) => setEventName(e.target.value)} />
        </label>
        <Button onClick={() => setValue(toInput(Date.now(), model.zone))}>
          <RotateCcw size={14} /> Today
        </Button>
      </div>
      {input.status === 'empty' ? (
        <p className="text-sm text-slate-500">Pick a date.</p>
      ) : input.status === 'beforeBirth' ? (
        <p className="text-sm text-red-500">The selected date is before birth.</p>
      ) : (
        <>
          {eventName && (
            <p className="mb-3 text-sm">
              <b>{eventName}</b> · {formatLocal(input.at, model.zone)}
            </p>
          )}
          <AlignmentView model={model} at={input.at} />
        </>
      )}
    </Card>
  );
}
