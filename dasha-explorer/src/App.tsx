import { AppWindow, CalendarSearch, ChartGantt, Check, Download, LayoutDashboard, Layers, Loader2, Moon, Pencil, Plus, Sparkles, Sun, Trash2 } from 'lucide-react';
import { useEffect, useMemo, useReducer, useState } from 'react';
import { ActiveDashboard } from './components/ActiveDashboard';
import { BirthForm } from './components/BirthForm';
import { ChartSummary } from './components/ChartSummary';
import { DateCheck } from './components/DateCheck';
import { Explorer } from './components/Explorer';
import { ExportPanel } from './components/ExportPanel';
import { Timeline } from './components/Timeline';
import { cx } from './components/theme';
import { Button, Segmented } from './components/ui';
import { drawAppIcon, getCapability, type DesktopApi } from './lib/claude';
import type { YearBasis } from './lib/dasha/types';
import {
  CONFIRM_WINDOW_MS,
  activeProfile,
  appReducer,
  computeView,
  confirmMachine,
  editorMachine,
  installMachine,
  isArmedFor,
  useHashTab,
  useMachine,
  type TabId,
} from './lib/machines';
import { SAMPLE_PROFILE, loadState, newId, saveState } from './lib/storage';

const TABS: { id: TabId; label: string; icon: React.ReactNode }[] = [
  { id: 'dashboard', label: 'Dashboard', icon: <LayoutDashboard size={15} /> },
  { id: 'explorer', label: 'Explorer', icon: <Layers size={15} /> },
  { id: 'timeline', label: 'Timeline', icon: <ChartGantt size={15} /> },
  { id: 'check-date', label: 'Check Date', icon: <CalendarSearch size={15} /> },
  { id: 'export', label: 'Export', icon: <Download size={15} /> },
];

function useNow(intervalMs = 30_000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return now;
}

/** Desktop install machine wired to the Claude `desktop` capability (no-op elsewhere). */
function useDesktopInstall() {
  const [state, send] = useMachine(installMachine);
  const [api, setApi] = useState<DesktopApi | null>(null);
  useEffect(() => {
    let alive = true;
    getCapability<DesktopApi>('desktop').then(async (d) => {
      if (!alive) return;
      if (!d) return send({ type: 'PROBED', result: 'unavailable', inApp: false });
      setApi(d);
      d.app?.dock.setIcon(drawAppIcon()).catch(() => {});
      const result = await d.install.state().catch(() => 'unavailable' as const);
      if (alive) send({ type: 'PROBED', result, inApp: !!d.app });
    });
    return () => {
      alive = false;
    };
  }, [send]);

  const request = () => {
    if (!api || !installMachine.can(state, 'REQUEST')) return;
    send({ type: 'REQUEST' });
    api.install.request().then(
      (result) => send({ type: 'REQUEST_DONE', result }),
      () => send({ type: 'REQUEST_DONE', result: 'failed' }),
    );
  };
  const open = () => {
    if (!api?.install.open || !installMachine.can(state, 'OPEN')) return;
    send({ type: 'OPEN' });
    api.install.open().finally(() => send({ type: 'OPEN_DONE' }));
  };
  return { state, request, open, canOpen: !!api?.install.open };
}

export default function App() {
  const [state, dispatch] = useReducer(appReducer, undefined, loadState);
  const [tab, setTab] = useHashTab();
  const [editor, sendEditor] = useMachine(editorMachine);
  const [confirm, sendConfirm] = useMachine(confirmMachine);
  const install = useDesktopInstall();
  const now = useNow();

  useEffect(() => saveState(state), [state]);
  useEffect(() => {
    document.documentElement.classList.toggle('dark', state.theme === 'dark');
  }, [state.theme]);

  // armed → idle after a short window; the timer belongs to the armed state.
  useEffect(() => {
    if (confirm.status !== 'armed') return;
    const t = setTimeout(() => sendConfirm({ type: 'TIMEOUT' }), CONFIRM_WINDOW_MS);
    return () => clearTimeout(t);
  }, [confirm, sendConfirm]);

  const active = activeProfile(state);
  const view = useMemo(() => computeView(active, state.settings), [active, state.settings]);
  const armed = isArmedFor(confirm, active?.id);

  const requestDelete = () => {
    if (!active) return;
    const event = { type: 'REQUEST', id: active.id } as const;
    const next = confirmMachine.transition(confirm, event);
    sendConfirm(event);
    if (next.status === 'confirmed') {
      dispatch({ type: 'DELETE_PROFILE', id: next.id });
      sendConfirm({ type: 'DONE' });
    }
  };

  const newProfile = () =>
    sendEditor({ type: 'NEW', draft: { ...SAMPLE_PROFILE, id: newId(), name: '', date: '1990-01-01', time: '12:00:00' } });

  return (
    <div className="min-h-screen" data-view={view.status}>
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/85 backdrop-blur dark:border-slate-800 dark:bg-slate-950/85">
        <div className="mx-auto flex h-14 max-w-7xl items-center gap-3 px-4">
          <div className="flex items-center gap-2">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-indigo-600 text-amber-300">
              <Sparkles size={17} />
            </span>
            <div className="leading-tight">
              <div className="text-sm font-bold">Dasha Explorer</div>
              <div className="hidden text-[10px] text-slate-500 sm:block">Vimshottari · Yogini · Chara</div>
            </div>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <select
              id="profile-select"
              aria-label="Active profile"
              className="max-w-44 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
              value={active?.id ?? ''}
              onChange={(e) => {
                sendConfirm({ type: 'CANCEL' });
                dispatch({ type: 'SELECT_PROFILE', id: e.target.value });
              }}
            >
              {state.profiles.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <Button variant="primary" onClick={newProfile} title="New profile">
              <Plus size={15} />
              <span className="hidden sm:inline">New</span>
            </Button>
            {active && (
              <>
                <Button onClick={() => sendEditor({ type: 'EDIT', profile: active })} title="Edit profile">
                  <Pencil size={14} />
                </Button>
                <Button
                  variant="danger"
                  onClick={requestDelete}
                  data-state={armed ? 'armed' : 'idle'}
                  title={armed ? `Click again to delete "${active.name}"` : 'Delete profile'}
                >
                  {armed ? (
                    <>
                      <Check size={14} /> Delete {active.name}?
                    </>
                  ) : (
                    <Trash2 size={14} />
                  )}
                </Button>
              </>
            )}
            {(install.state.status === 'available' || install.state.status === 'requesting') && (
              <Button title="Install Dasha Explorer as a desktop app" onClick={install.request} disabled={install.state.status === 'requesting'} data-state={install.state.status}>
                {install.state.status === 'requesting' ? <Loader2 size={14} className="animate-spin" /> : <AppWindow size={14} />}
                <span className="hidden md:inline">{install.state.status === 'requesting' ? 'Installing…' : 'Install app'}</span>
              </Button>
            )}
            {install.canOpen && (install.state.status === 'installed' || install.state.status === 'opening') && (
              <Button title="Open the installed desktop app" onClick={install.open} disabled={install.state.status === 'opening'} data-state={install.state.status}>
                <AppWindow size={14} />
                <span className="hidden md:inline">Open app</span>
              </Button>
            )}
            <Button variant="ghost" title={state.theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'} onClick={() => dispatch({ type: 'TOGGLE_THEME' })}>
              {state.theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-4 px-4 py-5">
        {view.status === 'empty' && (
          <div className="rounded-2xl border border-dashed border-slate-300 p-10 text-center dark:border-slate-700">
            <p className="mb-3 text-slate-600 dark:text-slate-400">No birth profiles yet.</p>
            <Button variant="primary" onClick={newProfile}>
              <Plus size={15} /> Add a birth profile
            </Button>
          </div>
        )}
        {view.status === 'error' && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300">
            Calculation failed: {view.message}.{' '}
            {active && (
              <button className="font-semibold underline" onClick={() => sendEditor({ type: 'EDIT', profile: active })}>
                Edit the profile
              </button>
            )}
          </div>
        )}
        {view.status === 'ready' && (
          <>
            <ChartSummary model={view.model} />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <nav role="tablist" aria-label="Views" className="flex flex-wrap gap-1">
                {TABS.map((t) => (
                  <a
                    key={t.id}
                    href={`#${t.id}`}
                    role="tab"
                    aria-selected={tab === t.id}
                    onClick={(e) => {
                      e.preventDefault();
                      setTab(t.id);
                    }}
                    className={cx(
                      'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition',
                      tab === t.id ? 'bg-indigo-600 text-white shadow-sm' : 'text-slate-600 hover:bg-slate-200/60 dark:text-slate-300 dark:hover:bg-slate-800',
                    )}
                  >
                    {t.icon}
                    {t.label}
                  </a>
                ))}
              </nav>
              <div className="flex items-center gap-2 text-xs text-slate-500">
                Dasha year
                <Segmented<YearBasis>
                  value={state.settings.yearBasis}
                  onChange={(basis) => dispatch({ type: 'SET_YEAR_BASIS', basis })}
                  options={[
                    { value: 'gregorian', label: '365.2425 d' },
                    { value: 'savana', label: '360 d Savana' },
                  ]}
                />
              </div>
            </div>
            <div role="tabpanel" data-tab={tab}>
              {tab === 'dashboard' && (
                <div className="space-y-4">
                  <ActiveDashboard model={view.model} now={now} />
                  <Timeline key={view.model.profile.id} model={view.model} now={now} />
                </div>
              )}
              {tab === 'explorer' && <Explorer key={view.model.profile.id} model={view.model} now={now} />}
              {tab === 'timeline' && <Timeline key={view.model.profile.id} model={view.model} now={now} />}
              {tab === 'check-date' && <DateCheck key={view.model.profile.id} model={view.model} now={now} />}
              {tab === 'export' && <ExportPanel model={view.model} />}
            </div>
          </>
        )}
        <footer className="pt-4 text-center text-[11px] text-slate-500">
          Sidereal positions computed locally with astronomy-engine (VSOP87 / ELP), validated against Swiss Ephemeris. No data leaves your browser except optional OpenStreetMap place search.
        </footer>
      </main>

      {editor.status !== 'closed' && (
        <BirthForm
          initial={editor.status === 'creating' ? editor.draft : editor.profile}
          isNew={editor.status === 'creating'}
          onSave={(profile) => {
            dispatch({ type: 'UPSERT_PROFILE', profile });
            sendEditor({ type: 'CLOSE' });
          }}
          onCancel={() => sendEditor({ type: 'CLOSE' })}
        />
      )}
    </div>
  );
}
