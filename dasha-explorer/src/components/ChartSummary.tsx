import { ChevronDown, Orbit } from 'lucide-react';
import { useState } from 'react';
import { AYANAMSHA_LABEL } from '../lib/astro/ayanamsha';
import { PLANETS, SIGNS, SIGN_SANSKRIT, formatDMS } from '../lib/astro/constants';
import { formatOffset } from '../lib/astro/time';
import type { DashaModel } from '../lib/dasha/engine';
import { nakshatraOf } from '../lib/astro/ephemeris';
import { DEBILITATION, EXALTATION } from '../lib/astro/constants';
import { formatDuration } from '../lib/format';
import { YEAR_DAYS, yearMs } from '../lib/dasha/types';
import { Card, PlanetChip } from './ui';
import { cx } from './theme';

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-xl bg-slate-50 px-4 py-3 dark:bg-slate-800/60">
      <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">{label}</div>
      <div className="mt-0.5 text-lg font-semibold tnum">{value}</div>
      {sub && <div className="text-xs text-slate-500 tnum dark:text-slate-400">{sub}</div>}
    </div>
  );
}

export function ChartSummary({ model }: { model: DashaModel }) {
  const [open, setOpen] = useState(false);
  const c = model.chart;
  const moon = c.planets.Moon;
  const nk = c.moonNakshatra;
  const Y = yearMs(model.yearBasis);
  const zoneLabel = typeof model.zone === 'number' ? formatOffset(model.zone) : model.zone;
  return (
    <Card
      title={`${model.profile.name} · ${model.profile.date} ${model.profile.time}`}
      icon={<Orbit size={16} className="text-indigo-500" />}
      actions={
        <span className="text-xs text-slate-500 dark:text-slate-400">
          {model.profile.place} · {model.profile.lat.toFixed(4)}, {model.profile.lon.toFixed(4)} · {zoneLabel}
        </span>
      }
    >
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Ascendant (Lagna)" value={`${SIGNS[c.ascSign]} ${formatDMS(c.ascendant, { withinSign: true })}`} sub={SIGN_SANSKRIT[c.ascSign]} />
        <Stat label="Moon sign (Rashi)" value={SIGNS[moon.sign]} sub={SIGN_SANSKRIT[moon.sign]} />
        <Stat label="Birth Nakshatra" value={`${nk.name} · Pada ${nk.pada}`} sub={`#${nk.number} · ${formatDMS(nk.remainingMin / 60)} arc remaining`} />
        <Stat label="Sidereal Moon" value={formatDMS(moon.lon)} sub={`${formatDMS(moon.lon, { withinSign: true })} ${SIGNS[moon.sign]}`} />
      </div>

      <div className="mt-3 grid gap-2 text-xs text-slate-600 sm:grid-cols-3 dark:text-slate-300">
        <div>
          <b>Vimshottari balance:</b> <PlanetChip planet={model.vimshottari.balance.lord} /> {formatDuration(model.vimshottari.balance.balanceYears * Y, model.yearBasis)}
        </div>
        <div>
          <b>Yogini balance:</b> <PlanetChip planet={model.yogini.balance.yogini.lord} label={model.yogini.balance.yogini.name} /> {formatDuration(model.yogini.balance.balanceYears * Y, model.yearBasis)}
        </div>
        <div>
          <b>Chara direction:</b> {model.chara.direction === 1 ? 'Savya (zodiacal)' : 'Apasavya (reverse)'} — 9th {SIGNS[(c.ascSign + 8) % 12]}
        </div>
      </div>

      <button onClick={() => setOpen(!open)} className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400">
        <ChevronDown size={14} className={cx('transition', open && 'rotate-180')} />
        {open ? 'Hide' : 'Show'} planetary positions & Chara sign years
      </button>
      {open && (
        <div className="mt-3 grid gap-4 lg:grid-cols-2">
          <div className="overflow-x-auto">
            <table className="w-full text-sm tnum">
              <thead className="text-left text-xs text-slate-500">
                <tr>
                  <th className="py-1">Graha</th>
                  <th>Longitude</th>
                  <th>Sign</th>
                  <th>Nakshatra</th>
                  <th>Dignity</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                <tr>
                  <td className="py-1 font-medium">Lagna</td>
                  <td>{formatDMS(c.ascendant)}</td>
                  <td>{SIGNS[c.ascSign]}</td>
                  <td />
                  <td />
                </tr>
                {PLANETS.map((p) => {
                  const pos = c.planets[p];
                  return (
                    <tr key={p}>
                      <td className="py-1">
                        <PlanetChip planet={p} />
                        {pos.retrograde && p !== 'Rahu' && p !== 'Ketu' && <span className="ml-1 text-xs text-red-500">R</span>}
                      </td>
                      <td>{formatDMS(pos.lon)}</td>
                      <td>{SIGNS[pos.sign]}</td>
                      <td className="text-xs">{nakshatraOf(pos.lon).name} {nakshatraOf(pos.lon).pada}</td>
                      <td className="text-xs">{pos.sign === EXALTATION[p] ? <span className="text-emerald-600">Exalted</span> : pos.sign === DEBILITATION[p] ? <span className="text-red-500">Debilitated</span> : ''}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-slate-500">
              {AYANAMSHA_LABEL[model.profile.ayanamsha]} ayanamsha {formatDMS(c.ayanamshaDeg)} · {model.profile.node} node · year = {YEAR_DAYS[model.yearBasis]} days · birth UTC {model.birthUtc.toISOString().slice(0, 19).replace('T', ' ')}
            </p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm tnum">
              <thead className="text-left text-xs text-slate-500">
                <tr>
                  <th className="py-1">Chara sign</th>
                  <th>Lord</th>
                  <th>Count</th>
                  <th>Adj.</th>
                  <th>Years</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {model.chara.table.map((r) => (
                  <tr key={r.sign}>
                    <td className="py-1">{SIGNS[r.sign]}</td>
                    <td title={r.lordRule}>
                      <PlanetChip planet={r.lord} />
                      {(r.sign === 7 || r.sign === 10) && <span className="ml-1 text-[10px] text-slate-500">{r.lordRule}</span>}
                    </td>
                    <td>{r.count === 0 ? 'own' : r.count}</td>
                    <td>{r.adjustment > 0 ? '+1 exalt' : r.adjustment < 0 ? '−1 debil' : ''}</td>
                    <td className="font-semibold">{r.years}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Card>
  );
}
