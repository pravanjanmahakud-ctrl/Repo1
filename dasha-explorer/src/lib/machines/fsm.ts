/**
 * Minimal finite-state-machine core (no dependencies).
 *
 * A machine is a declarative transition table: for every `status` it lists
 * the events it accepts and the pure function producing the next state.
 * Events not listed for the current status are ignored — that is the point:
 * impossible transitions (double submits, stale async results, timers firing
 * after the user moved on) cannot change state.
 *
 *   const m = createMachine('export', { status: 'idle' }, {
 *     idle:   { START: (_, e) => ({ status: 'saving', format: e.format }) },
 *     saving: { SUCCESS: () => ({ status: 'idle' }) },
 *   });
 *   m.transition(state, event) // pure, unit-testable
 *   m.can(state, 'START')      // for disabling UI
 *   const [state, send] = useMachine(m) // React binding
 */
import { useCallback, useReducer } from 'react';

export interface StateBase {
  status: string;
}
export interface EventBase {
  type: string;
}

type Handler<S extends StateBase, E extends EventBase, K extends S['status'], T extends E['type']> = (
  state: Extract<S, { status: K }>,
  event: Extract<E, { type: T }>,
) => S;

export type TransitionTable<S extends StateBase, E extends EventBase> = {
  [K in S['status']]: { [T in E['type']]?: Handler<S, E, K, T> };
};

export interface Machine<S extends StateBase, E extends EventBase> {
  readonly name: string;
  readonly initial: S;
  readonly table: TransitionTable<S, E>;
  /** Pure transition. Returns the same object when the event is not accepted. */
  transition(state: S, event: E): S;
  /** Whether `type` is accepted in the current status. */
  can(state: S, type: E['type']): boolean;
}

export type MachineTracer = (name: string, from: StateBase, event: EventBase, to: StateBase) => void;
let tracer: MachineTracer | null = null;

/** Observe every accepted transition (debugging, tests, agents). Pass null to stop. */
export function setMachineTracer(fn: MachineTracer | null): void {
  tracer = fn;
}

export function createMachine<S extends StateBase, E extends EventBase>(
  name: string,
  initial: S,
  table: TransitionTable<S, E>,
): Machine<S, E> {
  const lookup = (state: S, type: string) =>
    (table as Record<string, Record<string, ((s: S, e: E) => S) | undefined>>)[state.status]?.[type];
  return {
    name,
    initial,
    table,
    transition(state, event) {
      const handler = lookup(state, event.type);
      if (!handler) return state;
      const next = handler(state, event);
      tracer?.(name, state, event, next);
      return next;
    },
    can: (state, type) => lookup(state, type) !== undefined,
  };
}

/** React binding: `[state, send]` backed by useReducer. */
export function useMachine<S extends StateBase, E extends EventBase>(machine: Machine<S, E>, initial?: NoInfer<S> | (() => NoInfer<S>)) {
  const [state, dispatch] = useReducer(
    (s: S, e: E) => machine.transition(s, e),
    undefined,
    () => (typeof initial === 'function' ? (initial as () => S)() : (initial ?? machine.initial)),
  );
  const send = useCallback((e: E) => dispatch(e), []);
  return [state, send] as const;
}
