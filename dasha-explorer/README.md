# Dasha Explorer

A browser-only Vedic (Jyotish) dasha calculator and visualiser.

- **Vimshottari** (120 years) is the master timeline, computed to 5 levels:
  Mahadasha › Antardasha › Pratyantardasha › Sookshmadasha › Pranadasha.
- **Yogini** (36 years, 3 levels) and **Jaimini Chara** (sign-based, 2 levels)
  are used to cross-check events.

Positions are calculated locally. The app needs no paid API and no server.

## Quick start

```bash
cd dasha-explorer
npm install
npm run dev        # http://localhost:5173
npm test           # 73 unit tests (vitest)
npm run build      # static site in dist/, can be opened from any host
```

## Features

| Area | What it does |
| --- | --- |
| Birth data | Name, date, time (HH:MM:SS), place autocomplete (offline list of about 130 cities plus OpenStreetMap Nominatim), lat/long, IANA zone with historical DST, manual UTC-offset override, Lahiri / Raman / KP ayanamsha, mean or true node |
| Summary header | Lagna, Rashi, Nakshatra & Pada, sidereal Moon `D°MM'SS"`, birth balances, planet table with dignity, and the Chara sign-years table with the rule used for each dual lord |
| Live dashboard | Active Vimshottari MD › AD › PD › SD › PrD, Yogini MD › AD › PD and Chara MD › AD, with progress bars. Planets that rule periods in two or more systems are highlighted |
| Explorer | Drill down from any MD to Pranadasha, with a sticky breadcrumb and a **Now** button that jumps to the running periods |
| Timeline | Gantt view of 120 years (Vimshottari MD/AD, Yogini MD, Chara MD). Click an MD to zoom into its AD/PD alongside the Yogini and Chara ADs |
| Check Date | Pick any date and time to get the 3-column alignment view and the shared ruling planets |
| Export | JSON (nested), CSV (flat) or PDF, with a selectable depth for each system |
| Profiles | Several profiles are saved in LocalStorage. Light and dark mode |
| Year length | 365.2425-day Gregorian year (default) or 360-day Savana year |

## State management

The UI's state is held in small, explicit state machines (`src/lib/machines/`),
each with pure, tested transitions. [docs/state-machines.md](docs/state-machines.md)
lists them all with diagrams, and [AGENTS.md](AGENTS.md) gives the conventions
for contributors and coding agents.

## Folder structure

```
dasha-explorer/
├── src/
│   ├── lib/
│   │   ├── astro/
│   │   │   ├── constants.ts    planets, signs, nakshatras, dignities, DMS formatting
│   │   │   ├── ayanamsha.ts    Lahiri / Raman / KP (IAU-2006 precession model)
│   │   │   ├── ephemeris.ts    sidereal planets, nodes, ascendant, nakshatra/pada
│   │   │   └── time.ts         local ↔ UTC through the IANA tz database (Intl)
│   │   ├── dasha/
│   │   │   ├── types.ts        DashaPeriod, year basis, active-chain helper
│   │   │   ├── vimshottari.ts  balance + 5-level proportional sub-division
│   │   │   ├── yogini.ts       (nakshatra + 3) mod 8 start, 3 levels
│   │   │   ├── charaDasha.ts   Savya/Apasavya, sign years, dual lords, AD order
│   │   │   └── engine.ts       builds the full model; snapshot + shared rulers
│   │   ├── machines/           explicit UI state machines + derived states
│   │   ├── geo/                offline cities, Nominatim search, tz-lookup
│   │   ├── export.ts           JSON / CSV / PDF (jsPDF + autotable)
│   │   ├── format.ts, storage.ts
│   └── components/             React UI (Tailwind v4, lucide-react)
└── tests/                      vitest unit tests
```

## Astronomical accuracy

- Planets come from `astronomy-engine` (VSOP87, with the ELP/Brown lunar theory
  for the Moon): apparent geocentric longitude on the true ecliptic of date.
- Nutation (Δψ) is removed and the **mean** ayanamsha is subtracted. This is the
  same convention as the Swiss Ephemeris `SEFLG_SIDEREAL`.
- Each ayanamsha uses its Swiss Ephemeris J2000 value, carried forward by the
  IAU-2006 general precession in longitude. It matches `swe_get_ayanamsa_ut`
  to within 1″ from 1900 to 2100.
- The ascendant uses apparent sidereal time and the true obliquity.
- `tests/ephemeris.test.ts` compares the results with Swiss Ephemeris 2.10
  (pyswisseph) for 5 charts between 1900 and 2024. The Moon and ascendant agree
  to within 11″ and the planets to within 18″. The Moon error moves dasha dates by
  a few hours at most.

## Rules implemented

**Vimshottari.** `Balance = remaining arc / 800′ × lord years`. Each sub-period is
`parent × lord years / 120` and starts with the parent's own lord. The MD running
at birth is divided over its whole nominal span (starting before birth), and its
sub-periods are clipped at birth. This is the classical method.

**Yogini.** The starting Yogini is `(nakshatra + 3) mod 8`, with a remainder of 0
counted as 8. The balance comes from the Moon's remaining arc. Sub-periods are
`parent × years / 36`.

**Chara (K.N. Rao school).**
- *Order of signs:* the dasha starts from the Lagna. It runs forward if the 9th
  sign from the Lagna is savya (Ar, Ta, Ge, Li, Sc, Sg), otherwise in reverse.
- *Sign years:* count from the sign to its lord, forward for a savya sign and
  backward for an apasavya sign, then subtract 1. A lord in its own sign gives
  12 years. Add 1 if the lord is exalted, subtract 1 if it is debilitated
  (minimum 1).
- *Second cycle:* each sign gets 12 minus its first-cycle years.
- *Antardashas:* 12 equal parts. They start from the sign after the MD sign,
  move in the MD sign's own direction, and end with the MD sign.
- *Scorpio (Mars/Ketu) and Aquarius (Saturn/Rahu):* the rules are tried in this
  order:
  1. If one lord sits in the sign, use the other one.
  2. The lord with more planets conjoined.
  3. The exalted lord (a debilitated lord loses).
  4. The lord with the higher degree. For Rahu and Ketu, which move backwards,
     the degree is counted as 30° − degree.

## Edge cases covered by tests

- **Leap days:** birth on 29 Feb.
- **Nakshatra junctions:**
  - The Revati/Ashwini Gandanta at 359°59′59″ gives a Mercury balance of about 0.2 days, then Ketu.
  - At exactly 120° (Ashlesha/Magha) the dasha is Ketu.
  - At 0° (Ashwini) the full 7 years of Ketu remain.
- **Time zones:**
  - Ambiguous times when DST ends.
  - The IST war-time offset of +06:30 (1942–45).
  - A manual offset override.
- **Exact sub-division:** the 5-level split is checked to cover each parent exactly.
- **Year length:** the 360-day Savana option.
- **Yogini start:** the remainder-0 → Sankata case.
- **Scorpio/Aquarius dual lords:** each strength rule, and the case where both lords are in the sign.
- **Chara sequence:** the second cycle, and the antardasha order for savya and apasavya signs.
