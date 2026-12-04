# Dasha Explorer – guide for agents and contributors

A React 19, TypeScript, Vite and Tailwind v4 app with no backend. The astro and
dasha maths are pure TypeScript in `src/lib`, and the UI is in `src/components`.

## Commands (run from `dasha-explorer/`)

```bash
npm test          # vitest, all pure: ephemeris, dasha engines, state machines
npm run lint      # oxlint, must report 0 warnings
npm run build     # tsc -b + vite build → dist/
npm run dev       # http://localhost:5173
```

A change is done only when `npm test`, `npm run lint` and `npm run build` all
pass.

## Where things live

| Concern | Location |
| --- | --- |
| Sidereal positions, ayanamsha, time zones | `src/lib/astro/` |
| Vimshottari, Yogini and Chara engines; `buildModel`, `snapshotAt` | `src/lib/dasha/` |
| **All UI state machines and derived states** | `src/lib/machines/` (see `docs/state-machines.md`) |
| Exports (JSON/CSV/PDF) | `src/lib/export.ts` |
| Claude artifact capabilities (desktop install, downloads) | `src/lib/claude.ts` |

## Rules

- **Add state as a machine.** New UI state with a lifecycle (async work,
  timers, multi-step flows) must be a machine in `src/lib/machines/` built
  with `createMachine`. It needs a header diagram comment, an export from
  `index.ts`, tests in `tests/machines.test.ts` and a row in
  `docs/state-machines.md`. Do not add `useState` flags such as `loading`,
  `busy`, `isOpen` or `confirm` for these.
- **Never keep a `DashaPeriod` in React state.** Keep an `Anchor`
  (`anchorOf(period)`) and resolve it with `resolveAnchor` or `resolvePath`
  against the current model.
- **Change persisted data only through events.** Profiles, selection,
  settings and theme change only by dispatching an `AppEvent` to
  `appReducer` (`src/lib/machines/app.ts`).
- **Show machine state in the DOM.** Machine-driven elements carry
  `data-state="<status>"`. Keep them when editing markup, because browser
  tests and agents select on them.
- **Tabs are URL hashes.** The ids are `#dashboard`, `#explorer`,
  `#timeline`, `#check-date` and `#export`. Do not use reserved names such as
  `#settings` or `#downloads`.
- **Keep astro results accurate.** Results must keep matching Swiss
  Ephemeris; `tests/ephemeris.test.ts` holds the reference values.

## Driving the UI (browser automation)

Stable hooks:

| Element | Selector |
| --- | --- |
| Profile picker | `#profile-select` |
| Tabs | `[role=tab]` (selected one has `aria-selected=true`) |
| Explorer breadcrumb | `nav[aria-label=Breadcrumb][data-depth]` |
| Explorer rows | `tbody tr[data-state=active\|past\|future]`, Enter to drill |
| Timeline | `section[data-state=full\|zoomed]` |
| Export | `section[data-state=idle\|saving\|saved\|failed]` |
| Date check | `section[data-state=empty\|beforeBirth\|ready]` |
| Birth form | `form[role=dialog][data-state=valid\|invalid]` |
| Form fields | `#profile-name`, `-date`, `-time`, `-place`, `-lat`, `-lon`, `-tz`, `-offset` |

To trace transitions while debugging, call
`setMachineTracer((m, from, e, to) => console.log(m, from.status, e.type, to.status))`.
