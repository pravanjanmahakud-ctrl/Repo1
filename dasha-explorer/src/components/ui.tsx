import type { ReactNode } from 'react';
import { PLANET_ABBR, type Planet } from '../lib/astro/constants';
import { PLANET_COLOR, cx } from './theme';

export function Card({ title, icon, actions, children, className, 'data-state': dataState }: { title?: ReactNode; icon?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; 'data-state'?: string }) {
  return (
    <section data-state={dataState} className={cx('rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900', className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3 dark:border-slate-800">
          <h2 className="flex items-center gap-2 text-sm font-semibold tracking-wide text-slate-700 dark:text-slate-200">
            {icon}
            {title}
          </h2>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export function PlanetChip({ planet, label, highlight, size = 'sm' }: { planet: Planet; label?: string; highlight?: boolean; size?: 'sm' | 'md' }) {
  const c = PLANET_COLOR[planet];
  return (
    <span
      title={planet}
      className={cx(
        'inline-flex items-center gap-1 whitespace-nowrap rounded-full border font-medium',
        size === 'sm' ? 'px-2 py-0.5 text-xs' : 'px-2.5 py-1 text-sm',
        highlight && 'ring-2 ring-amber-400 ring-offset-1 ring-offset-white dark:ring-offset-slate-900',
      )}
      style={{ background: `${c}1a`, color: c, borderColor: `${c}55` }}
    >
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: c }} />
      {label ?? planet}
      {label && label !== planet && <span className="opacity-70">({PLANET_ABBR[planet]})</span>}
    </span>
  );
}

export function Button({
  children,
  onClick,
  variant = 'default',
  title,
  disabled,
  type = 'button',
  'data-state': dataState,
}: {
  children: ReactNode;
  onClick?: () => void;
  variant?: 'default' | 'primary' | 'ghost' | 'danger';
  title?: string;
  disabled?: boolean;
  type?: 'button' | 'submit';
  'data-state'?: string;
}) {
  const styles = {
    default: 'border border-slate-200 bg-white hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:hover:bg-slate-700',
    primary: 'bg-indigo-600 text-white hover:bg-indigo-500',
    ghost: 'hover:bg-slate-100 dark:hover:bg-slate-800',
    danger: 'border border-red-200 text-red-600 hover:bg-red-50 dark:border-red-900 dark:text-red-400 dark:hover:bg-red-950',
  }[variant];
  return (
    <button type={type} title={title} data-state={dataState} disabled={disabled} onClick={onClick} className={cx('inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition disabled:opacity-50', styles)}>
      {children}
    </button>
  );
}

export function Segmented<T extends string>({ value, options, onChange }: { value: T; options: { value: T; label: ReactNode }[]; onChange: (v: T) => void }) {
  return (
    <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 dark:border-slate-700 dark:bg-slate-800">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          onClick={() => onChange(o.value)}
          className={cx(
            'rounded-md px-2.5 py-1 text-xs font-medium transition',
            value === o.value ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-600 dark:text-white' : 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function ProgressBar({ value, color = '#4f46e5' }: { value: number; color?: string }) {
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
      <div className="h-full rounded-full" style={{ width: `${(value * 100).toFixed(2)}%`, background: color }} />
    </div>
  );
}

export function Field({ label, children, hint, error }: { label: string; children: ReactNode; hint?: ReactNode; error?: string }) {
  return (
    <label className="block" data-invalid={error ? 'true' : undefined}>
      <span className="mb-1 block text-xs font-medium text-slate-600 dark:text-slate-400">{label}</span>
      {children}
      {error ? (
        <span role="alert" className="mt-1 block text-xs text-red-500">
          {error}
        </span>
      ) : (
        hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>
      )}
    </label>
  );
}
