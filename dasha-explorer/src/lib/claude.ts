/**
 * Optional integration with the Claude artifact runtime. When the app is
 * published as a Claude artifact, `window.claude.use(name)` gives access to
 * platform capabilities (desktop install, file downloads). Everywhere else
 * these helpers resolve null and the app falls back to plain web APIs.
 */

type InstallState = 'available' | 'installed' | 'unavailable';

export interface DesktopApi {
  install: {
    state(): Promise<InstallState>;
    request(): Promise<'installed' | 'cancelled' | 'unavailable' | 'failed'>;
    open?(): Promise<'opened' | 'cancelled' | 'unavailable' | 'failed'>;
  };
  app?: { dock: { setIcon(pngDataUrl: string): Promise<{ written: boolean }> } };
}

export interface DownloadsApi {
  save(file: { filename: string; data: Blob | string | Uint8Array }): Promise<unknown>;
}

interface ClaudeRuntime {
  use(name: string): Promise<unknown>;
}

const cache = new Map<string, Promise<unknown>>();

export function getCapability<T>(name: string): Promise<T | null> {
  let p = cache.get(name);
  if (!p) {
    const rt = (window as unknown as { claude?: ClaudeRuntime }).claude;
    p = rt?.use ? rt.use(name).catch(() => null) : Promise.resolve(null);
    cache.set(name, p);
  }
  return p as Promise<T | null>;
}

/** Draws the app icon (indigo disc, gold rings) as a 256 px PNG data URL. */
export function drawAppIcon(): string {
  const c = document.createElement('canvas');
  c.width = c.height = 256;
  const g = c.getContext('2d')!;
  const grad = g.createLinearGradient(0, 0, 256, 256);
  grad.addColorStop(0, '#6366f1');
  grad.addColorStop(1, '#3730a3');
  g.fillStyle = grad;
  g.beginPath();
  g.roundRect(8, 8, 240, 240, 56);
  g.fill();
  g.strokeStyle = '#fbbf24';
  g.lineWidth = 10;
  g.beginPath();
  g.arc(128, 128, 78, 0, Math.PI * 2);
  g.stroke();
  g.lineWidth = 4;
  g.globalAlpha = 0.6;
  g.beginPath();
  g.arc(128, 128, 52, 0, Math.PI * 2);
  g.stroke();
  g.globalAlpha = 1;
  // nine graha dots on the outer ring
  for (let i = 0; i < 9; i++) {
    const a = (i / 9) * Math.PI * 2 - Math.PI / 2;
    g.fillStyle = i === 0 ? '#ffffff' : '#fde68a';
    g.beginPath();
    g.arc(128 + Math.cos(a) * 78, 128 + Math.sin(a) * 78, i === 0 ? 13 : 8, 0, Math.PI * 2);
    g.fill();
  }
  g.fillStyle = '#fbbf24';
  g.beginPath();
  g.arc(128, 128, 22, 0, Math.PI * 2);
  g.fill();
  return c.toDataURL('image/png');
}
