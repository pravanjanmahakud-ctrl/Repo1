import type { AyanamshaId } from '../astro/ayanamsha';
import { PLANETS, type Planet } from '../astro/constants';
import { computeChart, type BirthChart, type NodeType } from '../astro/ephemeris';
import { localToUtc } from '../astro/time';
import {
  charaActive,
  charaDirection,
  charaMahadashas,
  charaSignYears,
  charaSequence,
  charaSubPeriods,
  type CharaSignYears,
  type Placements,
} from './charaDasha';
import type { DashaPeriod, YearBasis } from './types';
import { vimshottariActive, vimshottariBalance, vimshottariMahadashas, vimshottariSubPeriods, type VimshottariBalance } from './vimshottari';
import { yoginiActive, yoginiBalance, yoginiMahadashas, yoginiSubPeriods, type YoginiBalance } from './yogini';

export interface BirthProfile {
  id: string;
  name: string;
  /** YYYY-MM-DD */
  date: string;
  /** HH:MM:SS */
  time: string;
  place: string;
  lat: number;
  lon: number;
  /** IANA zone, e.g. Asia/Kolkata. */
  timeZone: string;
  /** Manual UTC offset in minutes; overrides the IANA zone when set. */
  utcOffsetOverride: number | null;
  ayanamsha: AyanamshaId;
  node: NodeType;
}

export interface Settings {
  yearBasis: YearBasis;
}

export interface DashaModel {
  profile: Profile;
  birthUtc: Date;
  zone: string | number;
  chart: BirthChart;
  vimshottari: { balance: VimshottariBalance; mahadashas: DashaPeriod[] };
  yogini: { balance: YoginiBalance; mahadashas: DashaPeriod[] };
  chara: { direction: 1 | -1; table: CharaSignYears[]; mahadashas: DashaPeriod[]; placements: Placements };
  yearBasis: YearBasis;
}
type Profile = BirthProfile;

export function profileZone(p: BirthProfile): string | number {
  return p.utcOffsetOverride ?? p.timeZone;
}

export function profileBirthUtc(p: BirthProfile): Date {
  const [year, month, day] = p.date.split('-').map(Number);
  const [hour, minute, second = 0] = p.time.split(':').map(Number);
  return localToUtc({ year, month, day, hour, minute, second }, profileZone(p));
}

export function buildModel(profile: BirthProfile, settings: Settings): DashaModel {
  const birthUtc = profileBirthUtc(profile);
  const chart = computeChart(birthUtc, profile.lat, profile.lon, profile.ayanamsha, profile.node);
  const b = birthUtc.getTime();
  const moon = chart.planets.Moon.lon;
  const placements = Object.fromEntries(
    PLANETS.map((p) => [p, { sign: chart.planets[p].sign, degInSign: chart.planets[p].degInSign }]),
  ) as Placements;
  return {
    profile,
    birthUtc,
    zone: profileZone(profile),
    chart,
    yearBasis: settings.yearBasis,
    vimshottari: { balance: vimshottariBalance(moon), mahadashas: vimshottariMahadashas(b, moon, settings.yearBasis) },
    yogini: { balance: yoginiBalance(moon), mahadashas: yoginiMahadashas(b, moon, settings.yearBasis) },
    chara: {
      direction: charaDirection(chart.ascSign),
      table: charaSequence(chart.ascSign).map((s) => charaSignYears(s, placements)),
      mahadashas: charaMahadashas(b, chart.ascSign, placements, settings.yearBasis),
      placements,
    },
  };
}

export function childrenOf(model: DashaModel, p: DashaPeriod): DashaPeriod[] {
  if (p.system === 'vimshottari') return vimshottariSubPeriods(p);
  if (p.system === 'yogini') return yoginiSubPeriods(p);
  return charaSubPeriods(p, model.chara.placements);
}

export interface ActiveSnapshot {
  at: number;
  vimshottari: DashaPeriod[];
  yogini: DashaPeriod[];
  chara: DashaPeriod[];
  /** Planets that rule a period in at least two systems. */
  shared: { planet: Planet; where: string[] }[];
}

const LV = ['MD', 'AD', 'PD', 'SD', 'PrD'];

export function snapshotAt(model: DashaModel, at: number): ActiveSnapshot {
  const vimshottari = vimshottariActive(model.vimshottari.mahadashas, at);
  const yogini = yoginiActive(model.yogini.mahadashas, at);
  const chara = charaActive(model.chara.mahadashas, at, model.chara.placements);
  const hits = new Map<Planet, { systems: Set<string>; where: string[] }>();
  const add = (sys: string, chain: DashaPeriod[], name: string) =>
    chain.forEach((p, i) => {
      for (const lord of p.lords) {
        const h = hits.get(lord) ?? { systems: new Set(), where: [] };
        h.systems.add(sys);
        h.where.push(`${name} ${LV[i]}`);
        hits.set(lord, h);
      }
    });
  add('v', vimshottari, 'Vimshottari');
  add('y', yogini, 'Yogini');
  add('c', chara, 'Chara');
  const shared = [...hits.entries()]
    .filter(([, h]) => h.systems.size >= 2)
    .map(([planet, h]) => ({ planet, where: h.where }))
    .sort((a, b) => b.where.length - a.where.length);
  return { at, vimshottari, yogini, chara, shared };
}
