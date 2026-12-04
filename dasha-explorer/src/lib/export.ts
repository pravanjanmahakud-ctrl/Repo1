import { SIGNS } from './astro/constants';
import { formatDMS } from './astro/constants';
import { AYANAMSHA_LABEL } from './astro/ayanamsha';
import { formatOffset } from './astro/time';
import { childrenOf, type DashaModel } from './dasha/engine';
import { LEVEL_ABBR, type DashaPeriod } from './dasha/types';
import { fmtDate } from './format';
import { getCapability, type DownloadsApi } from './claude';

export type SystemId = DashaPeriod['system'];

export const SYSTEM_DEPTH: Record<SystemId, number> = { vimshottari: 5, yogini: 3, chara: 2 };
export const SYSTEM_LABEL: Record<SystemId, string> = {
  vimshottari: 'Vimshottari',
  yogini: 'Yogini',
  chara: 'Chara (Jaimini)',
};

export interface FlatRow {
  system: string;
  level: string;
  path: string;
  period: string;
  lord: string;
  start: string;
  end: string;
  startUtc: string;
  endUtc: string;
  days: number;
}

export function flatten(model: DashaModel, system: SystemId, depth: number): FlatRow[] {
  const roots = model[system].mahadashas;
  const rows: FlatRow[] = [];
  const max = Math.min(depth, SYSTEM_DEPTH[system]);
  const walk = (p: DashaPeriod) => {
    rows.push({
      system: SYSTEM_LABEL[system],
      level: LEVEL_ABBR[p.level - 1],
      path: [...p.path, p.label].join(' > '),
      period: p.label,
      lord: p.lords.join('/'),
      start: fmtDate(p.start, model.zone),
      end: fmtDate(p.end, model.zone),
      startUtc: new Date(p.start).toISOString(),
      endUtc: new Date(p.end).toISOString(),
      days: Math.round(((p.end - p.start) / 864e5) * 1000) / 1000,
    });
    if (p.level < max) childrenOf(model, p).forEach(walk);
  };
  roots.forEach(walk);
  return rows;
}

function summary(model: DashaModel) {
  const c = model.chart;
  const pr = model.profile;
  return {
    name: pr.name,
    birthLocal: `${pr.date} ${pr.time}`,
    place: pr.place,
    latitude: pr.lat,
    longitude: pr.lon,
    zone: typeof model.zone === 'number' ? formatOffset(model.zone) : model.zone,
    birthUtc: model.birthUtc.toISOString(),
    ayanamsha: `${AYANAMSHA_LABEL[pr.ayanamsha]} ${formatDMS(c.ayanamshaDeg)}`,
    yearBasis: model.yearBasis === 'gregorian' ? '365.2425 days' : '360 days (Savana)',
    lagna: `${SIGNS[c.ascSign]} ${formatDMS(c.ascendant, { withinSign: true })}`,
    moonSign: SIGNS[c.planets.Moon.sign],
    nakshatra: `${c.moonNakshatra.name} pada ${c.moonNakshatra.pada}`,
    moonLongitude: formatDMS(c.planets.Moon.lon),
  };
}

const csvCell = (v: string | number) => {
  const s = String(v);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

export function toCSV(model: DashaModel, depth: Record<SystemId, number>): string {
  const head: (keyof FlatRow)[] = ['system', 'level', 'path', 'period', 'lord', 'start', 'end', 'startUtc', 'endUtc', 'days'];
  const lines = [head.join(',')];
  for (const sys of ['vimshottari', 'yogini', 'chara'] as SystemId[])
    for (const r of flatten(model, sys, depth[sys])) lines.push(head.map((k) => csvCell(r[k])).join(','));
  return lines.join('\n');
}

interface Nested {
  label: string;
  lords: string[];
  start: string;
  end: string;
  startUtc: string;
  endUtc: string;
  children?: Nested[];
}

export function toJSON(model: DashaModel, depth: Record<SystemId, number>): string {
  const nest = (p: DashaPeriod, max: number): Nested => ({
    label: p.label,
    lords: p.lords,
    start: fmtDate(p.start, model.zone),
    end: fmtDate(p.end, model.zone),
    startUtc: new Date(p.start).toISOString(),
    endUtc: new Date(p.end).toISOString(),
    ...(p.level < max ? { children: childrenOf(model, p).map((c) => nest(c, max)) } : {}),
  });
  const sys = (s: SystemId) => model[s].mahadashas.map((p) => nest(p, Math.min(depth[s], SYSTEM_DEPTH[s])));
  return JSON.stringify(
    {
      generator: 'Dasha Explorer',
      generatedAt: new Date().toISOString(),
      birth: summary(model),
      charaSignYears: model.chara.table.map((r) => ({ sign: SIGNS[r.sign], lord: r.lord, rule: r.lordRule, years: r.years })),
      vimshottari: sys('vimshottari'),
      yogini: sys('yogini'),
      chara: sys('chara'),
    },
    null,
    2,
  );
}

export async function toPDF(model: DashaModel, depth: Record<SystemId, number>): Promise<Blob> {
  const [{ jsPDF }, { autoTable }] = await Promise.all([import('jspdf'), import('jspdf-autotable')]);
  const doc = new jsPDF({ unit: 'pt', format: 'a4' });
  const s = summary(model);
  doc.setFontSize(16);
  doc.text(`Dasha Report – ${s.name}`, 40, 48);
  doc.setFontSize(9);
  const info = [
    `Birth: ${s.birthLocal} (${s.zone})  ·  UTC ${s.birthUtc}`,
    `Place: ${s.place}  (${s.latitude.toFixed(4)}, ${s.longitude.toFixed(4)})`,
    `Lagna: ${s.lagna}  ·  Moon: ${s.moonSign} ${s.moonLongitude}  ·  ${s.nakshatra}`,
    `Ayanamsha: ${s.ayanamsha}  ·  Year: ${s.yearBasis}`,
  ];
  info.forEach((l, i) => doc.text(l, 40, 68 + i * 12));
  let y = 68 + info.length * 12 + 10;
  for (const sys of ['vimshottari', 'yogini', 'chara'] as SystemId[]) {
    const rows = flatten(model, sys, depth[sys]);
    autoTable(doc, {
      startY: y,
      head: [[`${SYSTEM_LABEL[sys]}`, 'Level', 'Lord', 'Start', 'End', 'Days']],
      body: rows.map((r) => [r.path, r.level, r.lord, r.start, r.end, r.days.toFixed(1)]),
      styles: { fontSize: 7, cellPadding: 2 },
      headStyles: { fillColor: [79, 70, 229] },
      didParseCell: (d) => {
        if (d.section === 'body' && rows[d.row.index]?.level === 'MD') d.cell.styles.fontStyle = 'bold';
      },
    });
    y = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 20;
  }
  return doc.output('blob');
}

export async function download(name: string, data: Blob | string, type = 'text/plain') {
  const blob = typeof data === 'string' ? new Blob([data], { type }) : data;
  const downloads = await getCapability<DownloadsApi>('downloads');
  if (downloads) {
    await downloads.save({ filename: name, data: blob });
    return;
  }
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
