import { Loader2, LocateFixed, MapPin, Save, X } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { AYANAMSHA_LABEL, type AyanamshaId } from '../lib/astro/ayanamsha';
import { formatOffset } from '../lib/astro/time';
import type { BirthProfile } from '../lib/dasha/engine';
import { searchNominatim, searchOffline, timeZoneFor, type PlaceResult } from '../lib/geo/search';
import {
  DEBOUNCE_MS,
  mergeResults,
  parseOffsetInput,
  placeSearchMachine,
  useMachine,
  validateProfile,
  type ProfileField,
} from '../lib/machines';
import { inputCls } from './theme';
import { Button, Field } from './ui';

interface Props {
  initial: BirthProfile;
  isNew: boolean;
  onSave: (p: BirthProfile) => void;
  onCancel: () => void;
}

const LIST_ID = 'place-options';

export function BirthForm({ initial, isNew, onSave, onCancel }: Props) {
  const [p, setP] = useState<BirthProfile>(initial);
  const [query, setQuery] = useState(initial.place);
  const [search, sendSearch] = useMachine(placeSearchMachine, () => ({ status: 'idle' as const, query: initial.place }));
  const [listOpen, setListOpen] = useState(false);
  const [highlight, setHighlight] = useState(0);
  const [offsetText, setOffsetText] = useState(initial.utcOffsetOverride == null ? '' : formatOffset(initial.utcOffsetOverride));
  const [submitted, setSubmitted] = useState(false);

  const set = <K extends keyof BirthProfile>(k: K, v: BirthProfile[K]) => setP((s) => ({ ...s, [k]: v }));

  // debouncing → searching, only while the suggestion list is open
  useEffect(() => {
    if (search.status !== 'debouncing' || !listOpen) return;
    const t = setTimeout(() => sendSearch({ type: 'DEBOUNCED' }), DEBOUNCE_MS);
    return () => clearTimeout(t);
  }, [search, listOpen, sendSearch]);

  // searching → ready | failed; leaving `searching` aborts the request
  useEffect(() => {
    if (search.status !== 'searching') return;
    const ctrl = new AbortController();
    const q = search.query;
    searchNominatim(q, ctrl.signal).then(
      (rows) => sendSearch({ type: 'RESOLVED', query: q, rows }),
      (e: Error) => e.name !== 'AbortError' && sendSearch({ type: 'REJECTED', query: q }),
    );
    return () => ctrl.abort();
  }, [search, sendSearch]);

  const offline = useMemo(() => searchOffline(query), [query]);
  const results = useMemo(() => mergeResults(offline, search), [offline, search]);
  const showList = listOpen && results.length > 0;

  const pick = (r: PlaceResult) => {
    setP((s) => ({ ...s, place: r.label, lat: r.lat, lon: r.lon, timeZone: r.timeZone }));
    setQuery(r.label);
    sendSearch({ type: 'RESET', query: r.label });
    setListOpen(false);
  };

  const offset = useMemo(() => parseOffsetInput(offsetText), [offsetText]);
  const validation = useMemo(() => validateProfile(p, offset, query), [p, offset, query]);
  const err = (f: ProfileField) => (validation.status === 'invalid' && (submitted || f === 'offset' || f === 'timeZone') ? validation.errors[f] : undefined);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitted(true);
    if (validation.status === 'valid') onSave(validation.profile);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key !== 'Escape') return;
    e.stopPropagation();
    if (showList) setListOpen(false);
    else onCancel();
  };

  const onPlaceKey = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!showList) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      const d = e.key === 'ArrowDown' ? 1 : -1;
      setHighlight((h) => (h + d + results.length) % results.length);
    } else if (e.key === 'Enter') {
      e.preventDefault();
      pick(results[Math.min(highlight, results.length - 1)]);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-900/50 p-4 backdrop-blur-sm" onMouseDown={onCancel} onKeyDown={onKeyDown}>
      <form
        role="dialog"
        aria-modal="true"
        aria-labelledby="birth-form-title"
        noValidate
        data-state={validation.status}
        onSubmit={submit}
        onMouseDown={(e) => e.stopPropagation()}
        className="mt-8 w-full max-w-2xl rounded-2xl border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4 dark:border-slate-800">
          <h2 id="birth-form-title" className="text-lg font-semibold">{isNew ? 'New birth profile' : 'Edit birth profile'}</h2>
          <button type="button" onClick={onCancel} className="rounded-lg p-1 hover:bg-slate-100 dark:hover:bg-slate-800" aria-label="Close">
            <X size={18} />
          </button>
        </div>
        <div className="grid gap-4 p-5 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <Field label="Name" error={err('name')}>
              <input id="profile-name" className={inputCls} value={p.name} onChange={(e) => set('name', e.target.value)} required autoFocus />
            </Field>
          </div>
          <Field label="Date of birth" error={err('date')}>
            <input id="profile-date" type="date" className={inputCls} value={p.date} min="1800-01-01" max="2200-12-31" onChange={(e) => set('date', e.target.value)} required />
          </Field>
          <Field label="Time of birth (HH:MM:SS, local clock)" error={err('time')}>
            <input id="profile-time" type="time" step={1} className={`${inputCls} tnum`} value={p.time} onChange={(e) => set('time', e.target.value)} required />
          </Field>
          <div className="relative sm:col-span-2" data-state={search.status}>
            <Field
              label="Place of birth"
              hint={
                search.status === 'failed'
                  ? 'Online search unavailable – showing offline cities. You can type coordinates below.'
                  : 'Offline city list + OpenStreetMap search · ↑ ↓ to choose, Enter to pick'
              }
            >
              <div className="relative">
                <MapPin size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  id="profile-place"
                  role="combobox"
                  aria-expanded={showList}
                  aria-controls={LIST_ID}
                  aria-autocomplete="list"
                  aria-activedescendant={showList ? `${LIST_ID}-${Math.min(highlight, results.length - 1)}` : undefined}
                  autoComplete="off"
                  className={`${inputCls} pl-9`}
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    sendSearch({ type: 'TYPE', query: e.target.value });
                    setHighlight(0);
                    setListOpen(true);
                  }}
                  onFocus={() => setListOpen(true)}
                  onBlur={() => setListOpen(false)}
                  onKeyDown={onPlaceKey}
                  placeholder="Start typing a city…"
                />
                {search.status === 'searching' && (
                  <Loader2 size={16} aria-label="Searching" className="absolute right-3 top-1/2 -translate-y-1/2 animate-spin text-slate-400" />
                )}
              </div>
            </Field>
            {showList && (
              <ul id={LIST_ID} role="listbox" className="absolute z-10 mt-1 max-h-64 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg dark:border-slate-700 dark:bg-slate-800">
                {results.map((r, i) => (
                  <li key={`${r.source}-${r.lat}-${r.lon}-${i}`} id={`${LIST_ID}-${i}`} role="option" aria-selected={i === highlight}>
                    <button
                      type="button"
                      tabIndex={-1}
                      onMouseDown={(e) => {
                        e.preventDefault();
                        pick(r);
                      }}
                      onMouseEnter={() => setHighlight(i)}
                      className={`flex w-full items-start justify-between gap-3 px-3 py-2 text-left text-sm ${i === highlight ? 'bg-slate-100 dark:bg-slate-700' : ''}`}
                    >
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
          <Field label="Latitude (° N +, S −)" error={err('lat')}>
            <input id="profile-lat" type="number" step="0.0001" min={-90} max={90} className={`${inputCls} tnum`} value={p.lat} onChange={(e) => set('lat', Number(e.target.value))} />
          </Field>
          <Field label="Longitude (° E +, W −)" error={err('lon')}>
            <input id="profile-lon" type="number" step="0.0001" min={-180} max={180} className={`${inputCls} tnum`} value={p.lon} onChange={(e) => set('lon', Number(e.target.value))} />
          </Field>
          <Field label="Time zone (IANA, historical DST aware)" error={err('timeZone')} hint={offset.status !== 'auto' ? 'Ignored while a UTC offset override is set' : undefined}>
            <div className="flex gap-2">
              <input id="profile-tz" className={inputCls} value={p.timeZone} onChange={(e) => set('timeZone', e.target.value.trim())} />
              <Button title="Detect from coordinates" onClick={() => set('timeZone', timeZoneFor(p.lat, p.lon))}>
                <LocateFixed size={14} />
              </Button>
            </div>
          </Field>
          <Field label="UTC offset override (optional)" error={err('offset')} hint="e.g. +05:30 – leave blank to use the zone's historical rules">
            <input
              id="profile-offset"
              data-state={offset.status}
              className={`${inputCls} tnum`}
              value={offsetText}
              placeholder="auto"
              onChange={(e) => setOffsetText(e.target.value)}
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
            {validation.status === 'valid' ? (
              <span className="tnum" aria-live="polite">
                Offset at birth: <b>{formatOffset(validation.offsetMinutes)}</b> · Birth in UTC: <b>{validation.birthUtc.toISOString().replace('T', ' ').slice(0, 19)}</b>
              </span>
            ) : (
              <span aria-live="polite">Complete the fields above to see the birth time in UTC.</span>
            )}
          </div>
        </div>
        <div className="flex justify-end gap-2 border-t border-slate-100 px-5 py-4 dark:border-slate-800">
          <Button onClick={onCancel}>Cancel</Button>
          <Button type="submit" variant="primary">
            <Save size={14} /> Save & calculate
          </Button>
        </div>
      </form>
    </div>
  );
}
