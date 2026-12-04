import type { Planet } from '../lib/astro/constants';

export const PLANET_COLOR: Record<Planet, string> = {
  Sun: '#f97316',
  Moon: '#64748b',
  Mars: '#ef4444',
  Mercury: '#10b981',
  Jupiter: '#ca8a04',
  Venus: '#db2777',
  Saturn: '#2563eb',
  Rahu: '#7c3aed',
  Ketu: '#92400e',
};

export const SYSTEM_ACCENT = {
  vimshottari: '#4f46e5',
  yogini: '#0d9488',
  chara: '#c2410c',
} as const;

export function cx(...c: (string | false | null | undefined)[]) {
  return c.filter(Boolean).join(' ');
}

export const inputCls =
  'w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 dark:border-slate-700 dark:bg-slate-800';

