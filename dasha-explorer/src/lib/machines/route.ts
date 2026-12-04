import { useCallback, useEffect, useState } from 'react';

/**
 * Top-level view routing through the URL hash (#explorer, #check-date …), so
 * views can be bookmarked, shared, restored by Back/Forward and opened directly
 * by people and agents. Plain `#name` only (works inside the artifact viewer).
 */
export const TAB_IDS = ['dashboard', 'explorer', 'timeline', 'check-date', 'export'] as const;
export type TabId = (typeof TAB_IDS)[number];
export const DEFAULT_TAB: TabId = 'dashboard';

export function tabFromHash(hash: string): TabId {
  const id = hash.replace(/^#/, '');
  return (TAB_IDS as readonly string[]).includes(id) ? (id as TabId) : DEFAULT_TAB;
}

export function useHashTab(): [TabId, (t: TabId) => void] {
  const [tab, setTab] = useState<TabId>(() => tabFromHash(window.location.hash));
  useEffect(() => {
    const onHash = () => setTab(tabFromHash(window.location.hash));
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  const go = useCallback((t: TabId) => {
    setTab(t);
    if (tabFromHash(window.location.hash) !== t || !window.location.hash) {
      try {
        window.location.hash = t;
      } catch {
        /* sandboxed viewers may refuse – state still updates */
      }
    }
  }, []);
  return [tab, go];
}
