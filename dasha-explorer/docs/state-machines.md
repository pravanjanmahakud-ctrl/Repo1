# State machines

Every piece of UI state that has a lifecycle is an explicit machine or an
explicit derived state. The machines live in `src/lib/machines/` and are all
exported from `src/lib/machines/index.ts`.

## How a machine works (`fsm.ts`)

```ts
createMachine(name, initial, {
  status: { EVENT: (state, event) => nextState },
});
```

- **Transitions are pure.** `machine.transition(state, event)` has no side
  effects, so it can be unit-tested without React (`tests/machines.test.ts`).
- **Unlisted events do nothing.** An event that a state does not list returns
  the same state object. That is how double-clicks, late network responses and
  late timers are made harmless.
- **`machine.can(state, type)`** tells the UI whether an event is accepted,
  for example to disable a button.
- **`useMachine(machine)`** returns `[state, send]` and is a thin wrapper
  over `useReducer`.
- **`setMachineTracer(fn)`** logs every accepted transition. Use it for
  debugging or for tests.
- **Effects live in components.** Timers, fetches and installs run in
  `useEffect` and are keyed on the current state. Cleanup runs when the state
  changes (it clears the timer or aborts the fetch).
- **The DOM shows the state.** Machine-driven elements expose
  `data-state="<status>"`, so tests, agents and CSS can see the current state.

## Inventory

| Machine | File | States | Used in |
| --- | --- | --- | --- |
| `confirmDelete` | `confirm.ts` | idle · armed(id) · confirmed(id) | Header delete button |
| `profileEditor` | `editor.ts` | closed · creating(draft) · editing(profile) | New/Edit dialog |
| `placeSearch` | `placeSearch.ts` | idle · debouncing · searching · ready · failed | Birth form place field |
| `export` | `exportJob.ts` | idle · saving · saved · failed | Export tab |
| `desktopInstall` | `install.ts` | probing · unavailable · available · requesting · installed · opening · inApp | Header install button |
| `explorerDrill` | `drill.ts` | browsing(system, anchor path) | Explorer tab |
| `timelineZoom` | `zoom.ts` | full · zoomed(anchor) | Timeline |
| App data | `app.ts` | `appReducer` events: SELECT_PROFILE, UPSERT_PROFILE, DELETE_PROFILE, SET_YEAR_BASIS, TOGGLE_THEME | `App.tsx` (persisted to LocalStorage) |

### Derived states

These have no events. A pure function turns the inputs into a tagged union.

| State | File | Values |
| --- | --- | --- |
| Main view | `app.ts` `computeView` | empty · error(message) · ready(model) |
| Offset input | `forms.ts` `parseOffsetInput` | auto · valid(minutes) · invalid(text) |
| Profile form | `forms.ts` `validateProfile` | valid(profile, birthUtc, offset) · invalid(errors per field) |
| Date check input | `dateCheck.ts` `parseDateCheck` | empty · beforeBirth · ready(at) |
| Current tab | `route.ts` `useHashTab` | `#dashboard` · `#explorer` · `#timeline` · `#check-date` · `#export` |

## Diagrams

```mermaid
stateDiagram-v2
  direction LR
  state "confirmDelete" as cd {
    [*] --> idle
    idle --> armed: REQUEST(id)
    armed --> confirmed: REQUEST(same id)
    armed --> armed: REQUEST(other id)
    armed --> idle: TIMEOUT / CANCEL
    confirmed --> idle: DONE
  }
```

```mermaid
stateDiagram-v2
  direction LR
  [*] --> idle
  idle --> debouncing: TYPE (≥3 chars)
  debouncing --> searching: DEBOUNCED (700 ms)
  searching --> ready: RESOLVED (same query)
  searching --> failed: REJECTED (same query)
  ready --> debouncing: TYPE
  failed --> debouncing: TYPE
  debouncing --> idle: TYPE (<3) / RESET
  searching --> idle: RESET
```

```mermaid
stateDiagram-v2
  direction LR
  [*] --> probing
  probing --> available: PROBED
  probing --> installed: PROBED
  probing --> unavailable: PROBED
  probing --> inApp: PROBED (in app window)
  available --> requesting: REQUEST
  requesting --> installed: REQUEST_DONE installed
  requesting --> available: cancelled / failed
  requesting --> unavailable: unavailable
  installed --> opening: OPEN
  opening --> installed: OPEN_DONE
```

```mermaid
stateDiagram-v2
  direction LR
  [*] --> idle
  idle --> saving: START(format)
  saving --> saved: SUCCESS
  saving --> failed: FAILURE
  saved --> saving: START
  failed --> saving: START
```

## Anchors: why the UI never stores periods

A `DashaPeriod` comes from the profile plus the settings. If a component keeps
one in state, it goes stale when the year length (365.2425 ↔ 360 days), the
ayanamsha or the birth time changes. The explorer and timeline therefore store
**anchors** instead: `{ label, mid }`. On every render, `resolveAnchor` and
`resolvePath` look the anchors up in the current model. They match the same
label containing the midpoint, or else the same label nearest to it. This
keeps the user's place across recalculations and always shows fresh dates.

## Bugs these machines fixed

All have regression tests in `tests/machines.test.ts`.

1. **Stale drill-down and zoom dates.** After toggling the year length or
   editing a profile, the explorer and timeline showed dates from the old
   calculation.
2. **Delete without confirmation.** Arming delete on profile A, switching to
   B, then clicking once deleted B. The re-arm timer was also never cleared.
3. **Place-search spinner.** An aborted request turned the spinner off while
   a newer request was still running.
4. **Silent offset typos.** A typo in the UTC offset (`+5:3x`) was saved as
   "auto". It is now an invalid field that blocks saving.
5. **Double-firing buttons.** Install and export could be triggered twice
   while the first request was still running.
6. **Lost view on refresh.** The open tab was lost on reload. It now lives in
   the URL hash, so views can be bookmarked and Back/Forward works.
