import { Download, FileJson, FileSpreadsheet, FileText, Loader2 } from 'lucide-react';
import { useState } from 'react';
import type { DashaModel } from '../lib/dasha/engine';
import { LEVEL_ABBR } from '../lib/dasha/types';
import { SYSTEM_DEPTH, SYSTEM_LABEL, download, toCSV, toJSON, toPDF, type SystemId } from '../lib/export';
import { Button, Card } from './ui';

export function ExportPanel({ model }: { model: DashaModel }) {
  const [depth, setDepth] = useState<Record<SystemId, number>>({ vimshottari: 3, yogini: 2, chara: 2 });
  const [busy, setBusy] = useState(false);
  const base = `dasha-${model.profile.name.replace(/[^\w-]+/g, '_')}`;

  const rowsFor = (s: SystemId) => {
    const n = model[s].mahadashas.length;
    const fan = s === 'vimshottari' ? 9 : s === 'yogini' ? 8 : 12;
    let total = 0;
    for (let l = 0; l < depth[s]; l++) total += n * fan ** l;
    return total;
  };

  return (
    <Card title="Export dasha tables" icon={<Download size={16} className="text-indigo-500" />}>
      <div className="grid gap-3 sm:grid-cols-3">
        {(Object.keys(SYSTEM_DEPTH) as SystemId[]).map((s) => (
          <label key={s} className="block text-xs">
            <span className="mb-1 block font-medium text-slate-600 dark:text-slate-400">{SYSTEM_LABEL[s]} depth</span>
            <select
              className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
              value={depth[s]}
              onChange={(e) => setDepth({ ...depth, [s]: Number(e.target.value) })}
            >
              {Array.from({ length: SYSTEM_DEPTH[s] }, (_, i) => (
                <option key={i} value={i + 1}>
                  {LEVEL_ABBR.slice(0, i + 1).join(' › ')}
                </option>
              ))}
            </select>
            <span className="mt-1 block text-slate-500 tnum">≈ {rowsFor(s).toLocaleString()} rows</span>
          </label>
        ))}
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button onClick={() => download(`${base}.json`, toJSON(model, depth), 'application/json')}>
          <FileJson size={14} /> JSON
        </Button>
        <Button onClick={() => download(`${base}.csv`, toCSV(model, depth), 'text/csv')}>
          <FileSpreadsheet size={14} /> CSV
        </Button>
        <Button
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              download(`${base}.pdf`, await toPDF(model, depth));
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? <Loader2 size={14} className="animate-spin" /> : <FileText size={14} />} PDF
        </Button>
      </div>
      <p className="mt-2 text-xs text-slate-500">Times are in the birth-place zone; UTC ISO timestamps are included in JSON/CSV. Large 5-level Vimshottari exports (≈ 66k rows) are best as CSV.</p>
    </Card>
  );
}
