import { Loader2, LocateFixed, MapPin, Save, X } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { AYANAMSHA_LABEL, type AyanamshaId } from '../lib/astro/ayanamsha';
import { formatOffset, isValidTimeZone, parseOffset, tzOffsetMinutes } from '../lib/astro/time';
import { profileBirthUtc, type BirthProfile } from '../lib/dasha/engine';
import { searchNominatim, searchOffline, timeZoneFor, type PlaceResult } from '../lib/geo/search';
import { Button, Field } from './ui';
import { inputCls } from './theme';

interface Props {
  initial: BirthProfile;
  isNew: boolean;
  onSave: (p: BirthProfile) => void;
  onCancel: () => void;
}

export function BirthForm({ initial, isNew, onSave, onCancel }: Props) {
  const [p, setP] = useState<BirthProfile>(initial);
  const [query, setQuery] = useState(initial.place);
  const [osm, setOsm] = useState<{ q: string; rows: PlaceResult[] }>({ q: '', rows: [] });
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [netError, setNetError] = useState(false);
  const [offsetText, setOffsetText] = useState(initial.utcOffsetOverride == null ? '' : formatOffset(initial.utcOffsetOverride));
  const abort = useRef<AbortController | null>(null);

  const set = <K extends keyof BirthProfile>(k: K, v: BirthProfile[K]) => setP((s) => ({ ...s, [k]: v }));

  const offline = useMemo(() => searchOffline(query), [query]);
  const results = useMemo(() => {
    const extra = osm.q === query.trim() ? osm.rows.filter((r) => !offline.some((o) => Math.abs(o.lat - r.lat) < 0.05 && Math.abs(o.lon - r.lon) < 0.05)) : [];
    return [...offline, ...extra];
  }, [offline, osm, query]);

  useEffect(() => {
    const q = query.trim();
    if (!open || q.length < 3) return;
    const t = setTimeout(async () => {
      abort.current?.abort();
      abort.current = new AbortController();
      setLoading(true);
      try {
        const rows = await searchNominatim(q, abort.current.signal);
        setNetError(false);
        setOsm({ q, rows });
      } catch (e) {
        if ((e as Error).name !== 'AbortError') setNetError(true);
      } finally {
        setLoading(false);
      }
    }, 700);
    return () => clearTimeout(t);
  }, [query, open]);

  const pick = (r: PlaceResult) => {
    setP((s) => ({ ...s, place: r.label, lat: r.lat, lon: r.lon, timeZone: r.timeZone }));
    setQuery(r.label);
    setOpen(false);
  };

  const offsetInfo = useMemo(() => {
    try {
      const utc = profileBirthUtc(p);
      if (Number.isNaN(utc.getTime())) return null;
      const off = p.utcOffsetOverride ?? tzOffsetMinutes(p.timeZone, utc.getTime());
      return { utc, off };
    } catch {
      return null;
    }
  }, [p]);

  const tzValid = isValidTimeZone(p.timeZone);
  const valid =
    p.name.trim() && /^\d{4}-\d{2}-\d{2}$/.test(p.date) && /^\d{2}:\d{2}(:\d{2})?$/.test(p.time) && Math.abs(p.lat) <= 90 && Math.abs(p.lon) <= 180 && (tzValid || p.utcOffsetOverride != null) && offsetInfo;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!valid) return;
    onSave({ ...p, time: p.time.length === 5 ? `${p.time}:00` : p.time, place: query || p.place });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-900/50 p-4 backdrop-blur-sm" onMouseDown={onCancel}>
      <form onSubmit={submit} onMouseDown={(e) => e.stopPropagation()} className="mt-8 w-full max-w-2xl rounded-2xl border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4 dark:border-slate-800">
          <h2 className="text-lg font-semibold">{isNew ? 'New birth profile' : 'Edit birth profile'}</h2>
          <button type="button" onClick={onCancel} className="rounded-lg p-1 hover:bg-slate-100 dark:hover:bg-slate-800" aria-label="Close">
            <X size={18} />
          </button>
        </div>
        <div className="grid gap-4 p-5 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <Field label="Name">
              <input className={inputCls} value={p.name} onChange={(e) => set('name', e.target.value)} required autoFocus />
            </Field>
          </div>
          <Field label="Date of birth">
            <input type="date" className={inputCls} value={p.date} min="1800-01-01" max="2200-12-31" onChange={(e) => set('date', e.target.value)} required />
          </Field>
          <Field label="Time of birth (HH:MM:SS, local clock)">
            <input type="time" step={1} className={`${inputCls} tnum`} value={p.time} onChange={(e) => set('time', e.target.value)} required />
          </Field>
          <div className="relative sm:col-span-2">
            <Field label="Place of birth" hint={netError ? 'Online search unavailable – showing offline cities. You can type coordinates below.' : 'Offline city list + OpenStreetMap search'}>
              <div className="relative">
                <MapPin size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  className={`${inputCls} pl-9`}
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setOpen(true);
                  }}
                  onFocus={() => setOpen(true)}
                  onBlur={() => setTimeout(() => setOpen(false), 150)}
                  placeholder="Start typing a city…"
                />
                {loading && <Loader2 size={16} className="absolute right-3 top-1/2 -translate-y-1/2 animate-spin text-slate-400" />}
              </div>
            </Field>
            {open && results.length > 0 && (
              <ul className="absolute z-10 mt-1 max-h-64 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg dark:border-slate-700 dark:bg-slate-800">
                {results.map((r, i) => (
                  <li key={i}>
                    <button type="button" onMouseDown={() => pick(r)} className="flex w-full items-start justify-between gap-3 px-3 py-2 text-left text-sm hover:bg-slate-50 dark:hover:bg-slate-700">
                      <span className="line-clamp-2">{r.label}</span>
                      <span className="shrink-0 text-xs text-slate-500 tnum">
                        {r.lat.toFixed(2)}, {r.lon.toFixed(2)} · {r.timeZone}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <Field label="Latitude (° N +, S −)">
            <input type="number" step="0.0001" min={-90} max={90} className={`${inputCls} tnum`} value={p.lat} onChange={(e) => set('lat', Number(e.target.value))} />
          </Field>
          <Field label="Longitude (° E +, W −)">
            <input type="number" step="0.0001" min={-180} max={180} className={`${inputCls} tnum`} value={p.lon} onChange={(e) => set('lon', Number(e.target.value))} />
          </Field>
          <Field label="Time zone (IANA, historical DST aware)" hint={!tzValid ? <span className="text-red-500">Unknown zone</span> : undefined}>
            <div className="flex gap-2">
              <input className={inputCls} value={p.timeZone} onChange={(e) => set('timeZone', e.target.value.trim())} />
              <Button title="Detect from coordinates" onClick={() => set('timeZone', timeZoneFor(p.lat, p.lon))}>
                <LocateFixed size={14} />
              </Button>
            </div>
          </Field>
          <Field label="UTC offset override (optional)" hint="e.g. +05:30 – leave blank to use the zone's historical rules">
            <input
              className={`${inputCls} tnum`}
              value={offsetText}
              placeholder="auto"
              onChange={(e) => {
                setOffsetText(e.target.value);
                set('utcOffsetOverride', e.target.value.trim() ? parseOffset(e.target.value) : null);
              }}
            />
          </Field>
          <Field label="Ayanamsha">
            <select className={inputCls} value={p.ayanamsha} onChange={(e) => set('ayanamsha', e.target.value as AyanamshaId)}>
              {(Object.keys(AYANAMSHA_LABEL) as AyanamshaId[]).map((k) => (
                <option key={k} value={k}>
                  {AYANAMSHA_LABEL[k]}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Rahu / Ketu">
            <select className={inputCls} value={p.node} onChange={(e) => set('node', e.target.value as BirthProfile['node'])}>
              <option value="mean">Mean node</option>
              <option value="true">True node</option>
            </select>
          </Field>
          <div className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600 sm:col-span-2 dark:bg-slate-800/60 dark:text-slate-300">
            {offsetInfo ? (
              <span className="tnum">
                Offset at birth: <b>{formatOffset(offsetInfo.off)}</b> · Birth in UTC: <b>{offsetInfo.utc.toISOString().replace('T', ' ').slice(0, 19)}</b>
              </span>
            ) : (
              <span className="text-red-500">Enter a valid date, time and zone.</span>
            )}
          </div>
        </div>
        <div className="flex justify-end gap-2 border-t border-slate-100 px-5 py-4 dark:border-slate-800">
          <Button onClick={onCancel}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!valid}>
            <Save size={14} /> Save & calculate
          </Button>
        </div>
      </form>
    </div>
  );
}
