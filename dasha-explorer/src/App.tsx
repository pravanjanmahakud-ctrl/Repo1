import { AppWindow, Check, CalendarSearch, ChartGantt, Download, LayoutDashboard, Layers, Moon, Pencil, Plus, Sparkles, Sun, Trash2 } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { ActiveDashboard } from './components/ActiveDashboard';
import { BirthForm } from './components/BirthForm';
import { ChartSummary } from './components/ChartSummary';
import { DateCheck } from './components/DateCheck';
import { Explorer } from './components/Explorer';
import { ExportPanel } from './components/ExportPanel';
import { Timeline } from './components/Timeline';
import { Button, Segmented } from './components/ui';
import { cx } from './components/theme';
import { buildModel, type BirthProfile } from './lib/dasha/engine';
import type { YearBasis } from './lib/dasha/types';
import { drawAppIcon, getCapability, type DesktopApi } from './lib/claude';
import { SAMPLE_PROFILE, loadState, newId, saveState, type StoredState } from './lib/storage';

type Tab = 'dashboard' | 'explorer' | 'timeline' | 'check' | 'export';

const TABS: { id: Tab; label: string; icon: React.ReactNode }[] = [
  { id: 'dashboard', label: 'Dashboard', icon: <LayoutDashboard size={15} /> },
  { id: 'explorer', label: 'Explorer', icon: <Layers size={15} /> },
  { id: 'timeline', label: 'Timeline', icon: <ChartGantt size={15} /> },
  { id: 'check', label: 'Check Date', icon: <CalendarSearch size={15} /> },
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

/** Install / open button when running as a Claude artifact; sets the desktop app icon. */
function useDesktop() {
  const [api, setApi] = useState<DesktopApi | null>(null);
  const [state, setState] = useState<'available' | 'installed' | 'unavailable'>('unavailable');
  useEffect(() => {
    let alive = true;
    getCapability<DesktopApi>('desktop').then(async (d) => {
      if (!alive || !d) return;
      setApi(d);
      d.app?.dock.setIcon(drawAppIcon()).catch(() => {});
      try {
        const st = await d.install.state();
        if (alive) setState(st);
      } catch {
        /* not offered here */
      }
    });
    return () => {
      alive = false;
    };
  }, []);
  // Inside the installed app's own window `app` exists: no button needed.
  const inApp = !!api?.app;
  return { api, state: inApp ? 'unavailable' : state, setState };
}

export default function App() {
  const [state, setState] = useState<StoredState>(loadState);
  const [tab, setTab] = useState<Tab>('dashboard');
  const [editing, setEditing] = useState<{ profile: BirthProfile; isNew: boolean } | null>(null);
  const now = useNow();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const desktop = useDesktop();

  useEffect(() => saveState(state), [state]);
  useEffect(() => {
    document.documentElement.classList.toggle('dark', state.theme === 'dark');
  }, [state.theme]);

  const active = state.profiles.find((p) => p.id === state.activeId) ?? state.profiles[0] ?? null;

  const { model, error } = useMemo(() => {
    if (!active) return { model: null, error: null };
    try {
      return { model: buildModel(active, state.settings), error: null };
    } catch (e) {
      return { model: null, error: (e as Error).message };
    }
  }, [active, state.settings]);

  const saveProfile = (p: BirthProfile) => {
    setState((s) => {
      const exists = s.profiles.some((x) => x.id === p.id);
      return { ...s, profiles: exists ? s.profiles.map((x) => (x.id === p.id ? p : x)) : [...s.profiles, p], activeId: p.id };
    });
    setEditing(null);
  };

  const deleteActive = () => {
    if (!active) return;
    if (!confirmDelete) {
      setConfirmDelete(true);
      setTimeout(() => setConfirmDelete(false), 4000);
      return;
    }
    setConfirmDelete(false);
    setState((s) => {
      const profiles = s.profiles.filter((p) => p.id !== active.id);
      return { ...s, profiles, activeId: profiles[0]?.id ?? null };
    });
  };

  const newProfile = () =>
    setEditing({ isNew: true, profile: { ...SAMPLE_PROFILE, id: newId(), name: '', date: '1990-01-01', time: '12:00:00' } });

  return (
    <div className="min-h-screen">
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
              aria-label="Active profile"
              className="max-w-44 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
              value={active?.id ?? ''}
              onChange={(e) => setState((s) => ({ ...s, activeId: e.target.value }))}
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
                <Button onClick={() => setEditing({ profile: active, isNew: false })} title="Edit profile">
                  <Pencil size={14} />
                </Button>
                <Button variant="danger" onClick={deleteActive} title={confirmDelete ? `Click again to delete "${active.name}"` : 'Delete profile'}>
                  {confirmDelete ? (
                    <>
                      <Check size={14} /> Delete?
                    </>
                  ) : (
                    <Trash2 size={14} />
                  )}
                </Button>
              </>
            )}
            {desktop.api && desktop.state === 'available' && (
              <Button
                title="Install Dasha Explorer as a desktop app"
                onClick={() => desktop.api!.install.request().then((r) => r === 'installed' && desktop.setState('installed'), () => {})}
              >
                <AppWindow size={14} />
                <span className="hidden md:inline">Install app</span>
              </Button>
            )}
            {desktop.api?.install.open && desktop.state === 'installed' && (
              <Button title="Open the installed desktop app" onClick={() => desktop.api!.install.open!().catch(() => {})}>
                <AppWindow size={14} />
                <span className="hidden md:inline">Open app</span>
              </Button>
            )}
            <Button variant="ghost" title="Toggle dark mode" onClick={() => setState((s) => ({ ...s, theme: s.theme === 'dark' ? 'light' : 'dark' }))}>
              {state.theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-4 px-4 py-5">
        {!active && (
          <div className="rounded-2xl border border-dashed border-slate-300 p-10 text-center dark:border-slate-700">
            <p className="mb-3 text-slate-600 dark:text-slate-400">No birth profiles yet.</p>
            <Button variant="primary" onClick={newProfile}>
              <Plus size={15} /> Add a birth profile
            </Button>
          </div>
        )}
        {error && <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300">Calculation failed: {error}</div>}
        {model && (
          <>
            <ChartSummary model={model} />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <nav className="flex flex-wrap gap-1">
                {TABS.map((t) => (
                  <button
                    key={t.id}
                    onClick={() => setTab(t.id)}
                    className={cx(
                      'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition',
                      tab === t.id ? 'bg-indigo-600 text-white shadow-sm' : 'text-slate-600 hover:bg-slate-200/60 dark:text-slate-300 dark:hover:bg-slate-800',
                    )}
                  >
                    {t.icon}
                    {t.label}
                  </button>
                ))}
              </nav>
              <div className="flex items-center gap-2 text-xs text-slate-500">
                Dasha year
                <Segmented<YearBasis>
                  value={state.settings.yearBasis}
                  onChange={(v) => setState((s) => ({ ...s, settings: { ...s.settings, yearBasis: v } }))}
                  options={[
                    { value: 'gregorian', label: '365.2425 d' },
                    { value: 'savana', label: '360 d Savana' },
                  ]}
                />
              </div>
            </div>
            {tab === 'dashboard' && (
              <>
                <ActiveDashboard model={model} now={now} />
                <Timeline model={model} now={now} />
              </>
            )}
            {tab === 'explorer' && <Explorer key={model.profile.id} model={model} now={now} />}
            {tab === 'timeline' && <Timeline model={model} now={now} />}
            {tab === 'check' && <DateCheck key={model.profile.id} model={model} now={now} />}
            {tab === 'export' && <ExportPanel model={model} />}
          </>
        )}
        <footer className="pt-4 text-center text-[11px] text-slate-500">
          Sidereal positions computed locally with astronomy-engine (VSOP87 / ELP), validated against Swiss Ephemeris. No data leaves your browser except optional OpenStreetMap place search.
        </footer>
      </main>

      {editing && <BirthForm initial={editing.profile} isNew={editing.isNew} onSave={saveProfile} onCancel={() => setEditing(null)} />}
    </div>
  );
}
