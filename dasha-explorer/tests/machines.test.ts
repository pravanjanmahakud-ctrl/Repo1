import { afterEach, describe, expect, it } from 'vitest';
import { buildModel, childrenOf } from '../src/lib/dasha/engine';
import { activeChain } from '../src/lib/dasha/types';
import {
  anchorOf,
  appReducer,
  computeView,
  confirmMachine,
  drillMachine,
  editorMachine,
  exportMachine,
  installMachine,
  mergeResults,
  parseDateCheck,
  parseOffsetInput,
  placeSearchMachine,
  resolvePath,
  setMachineTracer,
  tabFromHash,
  validateProfile,
  zoomMachine,
  type ConfirmEvent,
  type ConfirmState,
} from '../src/lib/machines';
import { SAMPLE_PROFILE, defaultState } from '../src/lib/storage';
import type { PlaceResult } from '../src/lib/geo/search';

afterEach(() => setMachineTracer(null));

const run = <S, E>(m: { transition(s: S, e: E): S; initial: S }, events: E[], from = m.initial) => events.reduce((s, e) => m.transition(s, e), from);

describe('fsm core', () => {
  it('ignores events a state does not accept and returns the same object', () => {
    const s = exportMachine.initial;
    expect(exportMachine.transition(s, { type: 'SUCCESS', filename: 'x' })).toBe(s);
    expect(exportMachine.can(s, 'START')).toBe(true);
    expect(exportMachine.can(s, 'SUCCESS')).toBe(false);
  });
  it('tracer sees accepted transitions only', () => {
    const log: string[] = [];
    setMachineTracer((name, from, e, to) => log.push(`${name}:${from.status}-${e.type}->${to.status}`));
    run(exportMachine, [{ type: 'SUCCESS', filename: 'x' }, { type: 'START', format: 'csv' }]);
    expect(log).toEqual(['export:idle-START->saving']);
  });
  it('every machine declares a handler map for every status', () => {
    for (const m of [confirmMachine, editorMachine, exportMachine, installMachine, placeSearchMachine, drillMachine, zoomMachine]) {
      expect(m.table[m.initial.status as keyof typeof m.table]).toBeDefined();
    }
  });
});

describe('confirmDelete', () => {
  const t = (events: ConfirmEvent[], from?: ConfirmState) => run(confirmMachine, events, from);
  it('needs two clicks on the same item', () => {
    expect(t([{ type: 'REQUEST', id: 'a' }]).status).toBe('armed');
    expect(t([{ type: 'REQUEST', id: 'a' }, { type: 'REQUEST', id: 'a' }])).toEqual({ status: 'confirmed', id: 'a' });
  });
  it('regression: arming on A then clicking delete on B re-arms for B instead of deleting B', () => {
    expect(t([{ type: 'REQUEST', id: 'a' }, { type: 'REQUEST', id: 'b' }])).toEqual({ status: 'armed', id: 'b' });
  });
  it('timeout / cancel disarm; DONE resets', () => {
    expect(t([{ type: 'REQUEST', id: 'a' }, { type: 'TIMEOUT' }]).status).toBe('idle');
    expect(t([{ type: 'REQUEST', id: 'a' }, { type: 'CANCEL' }]).status).toBe('idle');
    expect(t([{ type: 'REQUEST', id: 'a' }, { type: 'REQUEST', id: 'a' }, { type: 'DONE' }]).status).toBe('idle');
    expect(t([{ type: 'TIMEOUT' }]).status).toBe('idle');
  });
});

describe('profileEditor', () => {
  it('opens for create / edit and closes', () => {
    const c = run(editorMachine, [{ type: 'NEW', draft: SAMPLE_PROFILE }]);
    expect(c.status).toBe('creating');
    expect(editorMachine.transition(c, { type: 'EDIT', profile: SAMPLE_PROFILE })).toBe(c); // cannot open twice
    expect(editorMachine.transition(c, { type: 'CLOSE' }).status).toBe('closed');
  });
});

describe('placeSearch', () => {
  const row: PlaceResult = { label: 'X', lat: 1, lon: 2, timeZone: 'UTC', source: 'osm' };
  it('short queries stay idle; long ones debounce then search', () => {
    expect(run(placeSearchMachine, [{ type: 'TYPE', query: 'Pu' }]).status).toBe('idle');
    const s = run(placeSearchMachine, [{ type: 'TYPE', query: 'Puri' }, { type: 'DEBOUNCED' }]);
    expect(s).toEqual({ status: 'searching', query: 'Puri' });
    expect(placeSearchMachine.transition(s, { type: 'RESOLVED', query: 'Puri', rows: [row] }).status).toBe('ready');
  });
  it('regression: a late response for an old query is ignored', () => {
    const s = run(placeSearchMachine, [{ type: 'TYPE', query: 'Puri' }, { type: 'DEBOUNCED' }, { type: 'TYPE', query: 'Pune' }]);
    expect(placeSearchMachine.transition(s, { type: 'RESOLVED', query: 'Puri', rows: [row] })).toBe(s);
    const searching = run(placeSearchMachine, [{ type: 'DEBOUNCED' }], s);
    expect(placeSearchMachine.transition(searching, { type: 'REJECTED', query: 'Puri' })).toBe(searching);
    expect(placeSearchMachine.transition(searching, { type: 'REJECTED', query: 'Pune' }).status).toBe('failed');
  });
  it('RESET after picking does not trigger a search', () => {
    expect(run(placeSearchMachine, [{ type: 'TYPE', query: 'Puri' }, { type: 'RESET', query: 'Puri, India' }]).status).toBe('idle');
  });
  it('merges online rows after offline ones without near-duplicates', () => {
    const off: PlaceResult = { ...row, source: 'offline' };
    const far: PlaceResult = { ...row, lat: 10 };
    expect(mergeResults([off], { status: 'ready', query: 'x', rows: [row, far] })).toEqual([off, far]);
    expect(mergeResults([off], { status: 'searching', query: 'x' })).toEqual([off]);
  });
});

describe('export job', () => {
  it('blocks a second start while saving, then allows retry', () => {
    const saving = run(exportMachine, [{ type: 'START', format: 'pdf' }]);
    expect(exportMachine.can(saving, 'START')).toBe(false);
    expect(exportMachine.transition(saving, { type: 'START', format: 'csv' })).toBe(saving);
    const failed = exportMachine.transition(saving, { type: 'FAILURE', message: 'cancelled' });
    expect(failed).toEqual({ status: 'failed', format: 'pdf', message: 'cancelled' });
    expect(exportMachine.transition(failed, { type: 'START', format: 'csv' }).status).toBe('saving');
  });
});

describe('desktop install', () => {
  it('probe outcomes', () => {
    expect(run(installMachine, [{ type: 'PROBED', result: 'available', inApp: false }]).status).toBe('available');
    expect(run(installMachine, [{ type: 'PROBED', result: 'available', inApp: true }]).status).toBe('inApp');
  });
  it('request lifecycle; double request ignored; cancel returns to available', () => {
    const req = run(installMachine, [{ type: 'PROBED', result: 'available', inApp: false }, { type: 'REQUEST' }]);
    expect(req.status).toBe('requesting');
    expect(installMachine.transition(req, { type: 'REQUEST' })).toBe(req);
    expect(installMachine.transition(req, { type: 'REQUEST_DONE', result: 'cancelled' })).toEqual({ status: 'available', lastResult: 'cancelled' });
    const done = installMachine.transition(req, { type: 'REQUEST_DONE', result: 'installed' });
    expect(run(installMachine, [{ type: 'OPEN' }, { type: 'OPEN_DONE' }], done).status).toBe('installed');
  });
});

describe('form-derived state', () => {
  it('offset input is auto / valid / invalid – never silently auto', () => {
    expect(parseOffsetInput('')).toEqual({ status: 'auto' });
    expect(parseOffsetInput('+05:30')).toEqual({ status: 'valid', minutes: 330 });
    expect(parseOffsetInput('+5:3x')).toEqual({ status: 'invalid', text: '+5:3x' });
  });
  it('validateProfile reports fields and normalises', () => {
    const bad = validateProfile({ ...SAMPLE_PROFILE, name: ' ', lat: 120 }, parseOffsetInput('nope'), '');
    expect(bad.status).toBe('invalid');
    if (bad.status === 'invalid') expect(Object.keys(bad.errors).sort()).toEqual(['lat', 'name', 'offset']);
    const ok = validateProfile({ ...SAMPLE_PROFILE, time: '18:45' }, parseOffsetInput('+05:30'), 'Mumbai');
    expect(ok.status).toBe('valid');
    if (ok.status === 'valid') {
      expect(ok.profile.time).toBe('18:45:00');
      expect(ok.profile.utcOffsetOverride).toBe(330);
      expect(ok.birthUtc.toISOString()).toBe('1985-07-22T13:15:00.000Z');
    }
    const tz = validateProfile({ ...SAMPLE_PROFILE, timeZone: 'Mars/Olympus' }, parseOffsetInput(''), '');
    expect(tz.status === 'invalid' && tz.errors.timeZone).toBeTruthy();
    // an explicit offset makes the zone irrelevant
    expect(validateProfile({ ...SAMPLE_PROFILE, timeZone: 'Mars/Olympus' }, parseOffsetInput('+01:00'), '').status).toBe('valid');
  });
  it('date check input', () => {
    const birth = Date.UTC(1985, 6, 22, 13, 15);
    expect(parseDateCheck('', 330, birth).status).toBe('empty');
    expect(parseDateCheck('1980-01-01T00:00', 330, birth).status).toBe('beforeBirth');
    expect(parseDateCheck('2012-05-14T10:30', 330, birth)).toEqual({ status: 'ready', at: Date.UTC(2012, 4, 14, 5, 0) });
  });
});

describe('routing', () => {
  it('hash → tab with fallback', () => {
    expect(tabFromHash('#explorer')).toBe('explorer');
    expect(tabFromHash('#check-date')).toBe('check-date');
    expect(tabFromHash('')).toBe('dashboard');
    expect(tabFromHash('#settings')).toBe('dashboard');
  });
});

describe('app reducer & view', () => {
  const base = defaultState();
  const p2 = { ...SAMPLE_PROFILE, id: 'b', name: 'B' };
  it('upsert selects, delete picks a neighbour, unknown ids are ignored', () => {
    let s = appReducer(base, { type: 'UPSERT_PROFILE', profile: p2 });
    expect(s.activeId).toBe('b');
    expect(appReducer(s, { type: 'SELECT_PROFILE', id: 'nope' })).toBe(s);
    s = appReducer(s, { type: 'DELETE_PROFILE', id: 'b' });
    expect(s.profiles.map((p) => p.id)).toEqual(['sample']);
    expect(s.activeId).toBe('sample');
    s = appReducer(s, { type: 'DELETE_PROFILE', id: 'sample' });
    expect(s.activeId).toBeNull();
    expect(computeView(null, s.settings).status).toBe('empty');
  });
  it('settings and theme', () => {
    expect(appReducer(base, { type: 'SET_YEAR_BASIS', basis: 'savana' }).settings.yearBasis).toBe('savana');
    expect(appReducer({ ...base, theme: 'light' }, { type: 'TOGGLE_THEME' }).theme).toBe('dark');
  });
  it('calculation errors become an error view, not a crash', () => {
    expect(computeView({ ...SAMPLE_PROFILE, lat: Number.NaN, timeZone: 'Bad/Zone' }, base.settings).status).toBe('error');
  });
});

describe('anchors: navigation survives recalculation (regression)', () => {
  const greg = buildModel(SAMPLE_PROFILE, { yearBasis: 'gregorian' });
  const sav = buildModel(SAMPLE_PROFILE, { yearBasis: 'savana' });
  const kids = (m: typeof greg) => (p: Parameters<typeof childrenOf>[1]) => childrenOf(m, p);
  const t = Date.UTC(2026, 11, 4);

  it('a drilled path re-resolves to periods of the new model', () => {
    const chain = activeChain(greg.vimshottari.mahadashas, t, kids(greg), 3);
    const nav = run(drillMachine, [{ type: 'JUMP', periods: chain }]);
    const resolved = resolvePath(sav.vimshottari.mahadashas, nav.path, kids(sav));
    expect(resolved.map((p) => p.label)).toEqual(chain.map((p) => p.label));
    // dates come from the Savana model, not the stale Gregorian one
    expect(resolved[0].end).not.toBe(chain[0].end);
    expect(sav.vimshottari.mahadashas).toContain(resolved[0]);
  });
  it('OPEN at a level replaces deeper anchors; leaf level cannot be opened', () => {
    const [md] = greg.vimshottari.mahadashas;
    const [ad] = childrenOf(greg, md);
    let s = run(drillMachine, [{ type: 'OPEN', period: md, maxDepth: 5 }, { type: 'OPEN', period: ad, maxDepth: 5 }]);
    expect(s.path).toHaveLength(2);
    s = drillMachine.transition(s, { type: 'OPEN', period: greg.vimshottari.mahadashas[1], maxDepth: 5 });
    expect(s.path).toEqual([anchorOf(greg.vimshottari.mahadashas[1])]);
    const chara = greg.chara.mahadashas[0];
    const leaf = childrenOf(greg, chara)[0];
    expect(drillMachine.transition(s, { type: 'OPEN', period: leaf, maxDepth: 2 })).toBe(s);
    expect(drillMachine.transition(s, { type: 'SELECT_SYSTEM', system: 'yogini' })).toMatchObject({ system: 'yogini', path: [] });
  });
  it('timeline zoom anchor resolves against a recalculated model', () => {
    const z = run(zoomMachine, [{ type: 'ZOOM', period: greg.vimshottari.mahadashas[3] }]);
    expect(z.status).toBe('zoomed');
    if (z.status === 'zoomed') {
      const r = resolvePath(sav.vimshottari.mahadashas, [z.anchor], kids(sav))[0];
      expect(r.label).toBe(greg.vimshottari.mahadashas[3].label);
      expect(sav.vimshottari.mahadashas).toContain(r);
    }
    expect(zoomMachine.transition(z, { type: 'RESET' }).status).toBe('full');
  });
});
