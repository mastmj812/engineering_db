---
name: deal-intake
description: Process a Land-department deal (unit shapefile + depth restrictions) through the seven-gate pipeline — narvi locations, erebor Novi forecasts, anduin type curves — into a per-bench forecast-comparison dossier with a decision log. Use when a deal package arrives from Land or the user asks to run/re-run a deal evaluation.
---

# Deal intake v2 — the `dealintake` runner (Land → dossier)

Michael is the **reviewer of exceptions, not the executor of steps**. The
runner (`python -m dealintake`, package `dealintake/` in engineering_db)
computes every signal reproducibly per `config_version`; this playbook says
how to drive it, where it stops for him, and how to read what it writes.

**The first pass is an ECONOMIC SCREEN** (Michael 2026-10-08): gpkg ->
dossier -> handoff -> Blue Ox drop, so Steven runs econs on EVERY DSU; only
what looks economic gets the detailed work-up (landing depth, offset
proximity, spacing, cohort culls, Novi-vs-TC gaps). Default sensibly and
flag hazards on the page; don't stop the screen for per-row or per-cohort
calls. Michael runs it himself:

```
.\di login                          # once; 30-day anduin token in Windows Credential Manager
.\di propose <deal.gpkg> --run-dir runs/<deal>-<date>
.\di evaluate <deal>                # flags remembered per run (evaluate_args.json)
.\di handoff <deal>                 # dry run -> handoff.html (first time: --deal "Rally Caps" --deal-folder "RALLY CAPS")
.\di handoff <deal> --apply         # writes narvi + anduin; then the blueox-curve-drop skill
```
Geology and land calls (benches, correlated window, spacing, strike
extension, TC grouping, culling wells) are surfaced with evidence and
**never auto-decided**.

All thresholds live in `config/thresholds.yaml` (versioned — bump
`config_version` on ANY value change, never hardcode a value in logic; the
run snapshots the file as `thresholds.snapshot.yaml`). The dossier is
rendered by `dealintake/render/dossier.py`; `templates/dossier.md` is the
reading guide to its sections.

**Hard rules (inherit the workspace conventions):**
- Warehouse access is READ-ONLY. No DDL, ever, from this pipeline.
- No economics anywhere. EUR is the raw 50-yr integral. Novi EUR columns
  are a screen, never authoritative.
- Whenever Di appears (dossier, flags, chat), state nominal (per-year) AND
  1-yr effective % side by side. SPE percentile orientation (P10 = HIGH).
- Formation grouping is `formation_blueox` only (narvi's `_b` split suffix
  is stripped by `bench_code`). api10 is the well key. **Locations are BOX
  sticks** (`box.location_stick` of the record set, ids ≥ 10,000,001; only
  sticks that count as inventory — config v18, 2026-11-25). Novi Intelligence
  is comparison only: its sticks feed the Novi-vs-TC figures and nothing else.
- Novi comparison figures are the **median of representative sticks** —
  not a P50, and not the erebor export's cohort mean.
- Curve names carry no spaces and no letter suffixes (Michael 2026-10-08):
  several curves on one bench are named by the abbreviated compass direction
  of the group from the bench's units — `WCB_2_N`, `WCB_2_SE` (4-point rose,
  8-point if needed; DSU name only when interleaved groups still collide).
  The handoff saves the anduin CURVE with the deal codename in front
  (`rallycaps_WCB_2_SE`; codename = the Deal Folder name lowercased, letters
  and digits only); the Blue Ox ZONE / workbook tab stays `WCB_2_SE`. Names are final once a drop ships — the handoff refuses
  to rename a handed-off deal's curves (Rally Caps shipped `WCB_2_Southeast`).
- Nothing auto-drops a well. Every exclusion carries a reason, every
  outlier is a flag, and culling happens in anduin by the reviewer.

## What the run writes, and where

| System | What the runner does | Persists? |
|---|---|---|
| oilgas warehouse | SELECTs only | never |
| C4 (SWD database, `SWD_DSN`) | SELECTs only — injector proximity + cohort exposure tables | never |
| narvi | parcel upload, azimuth, zones, `/api/generate` PREVIEW | nothing saved (no scenario) |
| anduin | fits wells that have NO forecast row yet; TC `compute` previews | new forecast rows only |
| anduin — short-history transfer (ON by default) | overwrites the short wells' **unlocked** forecast rows with cohort-transfer rows | **yes — listed per bench in the dossier** |
| narvi + anduin — `handoff --apply` (gate 8) | one composed scenario per DSU; one saved type curve per dossier curve; the deal + its Blue Ox config | **yes — only on --apply, refusing anything edited since** |

The manual-override guard holds by construction: existing fits are reused,
never refreshed; a refit is refused when a target has `manual_override=TRUE,
locked=FALSE`; locked rows are skipped by the transfer. The transfer resets
`manual_override` on the rows it rewrites (anduin's behavior). Saving the
type curves and the narvi scenarios happens only at gate 8 (`handoff --apply`).

## Prerequisites

- engineering_db `.venv` with `requirements-dealintake.txt` installed.
- C4 (Phillip's SWD database) reachable: `SWD_DSN` in `.env`, else the sibling
  `c4/.env` is read; `c4/start.cmd` brings its Postgres up. Optional: without
  it the dossier states "SWD context unavailable" and everything else runs.
  The SWD section (config `swd:`) is context — injectors within the radius of
  our sticks with vertical standoff, and cohort wells that are both poor and
  exposed (`SUSPECT`) — never a selection or a multiplier (Toucan 2026-10-06:
  exposure did not predict BS2_S performance).
- narvi backend on :8078 (`NARVI_URL` to override); anduin on :8000
  (`ANDUIN_URL`). anduin auth = the token `.\di login` keeps in the Windows
  Credential Manager (`ANDUIN_EMAIL` / `ANDUIN_PASSWORD` in the environment
  still win). **Michael runs `.\di login` himself**; never ask for or handle
  the password. If anduin is requested
  and unavailable the run fails loudly (exit 2) — that is deliberate: a
  silent skip once made a credential-less run look successful.
- `curated.codev_context` (sql/47), `pdp_support_for_geom` (sql/48) and the
  WellSpacing pass-through (sql/49) must exist live. "relation
  codev_context does not exist" = a quarterly rebuild ran from a checkout
  that predates them; re-apply via `scripts/apply_codev_context.py` (needs
  explicit authorization — it is a warehouse write).
- The codev constants (1,320 ft / 180 d / 30 % overlap) are baked into
  sql/47 and mirrored in the yaml; change both or neither. The vertical-
  parent gate (660 ft / 1,000 ft) and shielding live ONLY in sql/50
  (`curated.dev_scenario`, a plain view re-created by every sql/47 apply) —
  the runner reads the view; `scripts/find_analogs.py` and anduin
  `wells_api/filters.py` pin the 660 (workspace cross-repo contract).

## Stage 1 — `propose` (Gates 0–2 inputs), then STOP

```
python -m dealintake.cli propose <deal.gpkg|.zip> --run-dir runs/<deal>-<date>
       [--window MIN_FT MAX_FT --window-basis "who correlated, from what log"]
```

Writes `proposal.json`, `proposal.md`, `thresholds.snapshot.yaml`. Per unit:

- **Snapshot (Gate 0):** production vintage, Novi Intelligence vintage,
  wellspacing vintage, codev_context refresh time, config_version.
- **Ingest (Gate 1):** narvi reprojects and names the parcels. A
  MultiPolygon unit uses its largest part and is reported as a WARNING —
  have Land split it.
- **Planned azimuth = the unit's LONG AXIS** (Michael, 2026-09-26: sticks
  run parallel to the long axis; "a degree or two off" is not how a unit is
  planned). narvi's neighborhood-grid azimuth is advisory: printed beside it
  (true bearing) and a WARNING when a coherent grid disagrees by more than
  `alignment.grid_vs_long_axis_flag_deg` (5°) — the reviewer decides the
  development direction; the runner never switches on its own.
  **Bearing conventions (cross-repo, verified in narvi 2026-09-26):**
  narvi `/api/warehouse/azimuth` returns a TRUE bearing (PostGIS
  `ST_Azimuth` on geography); narvi `/api/generate` lays rows in UTM 13N, so
  its `azimuth_deg` input is a GRID bearing — the runner converts with
  `geo.true_to_grid` (≈ true − 0.9° across the Delaware). Passing a true
  bearing straight through drifts the rows ~0.9° (the VaULt 44-45 and
  2-11-14-23 sticks, first run). narvi itself feeds its true-bearing grid
  azimuth into UTM placement unconverted — the "grid vs lease line" drift its
  edge-snap works around — raised with Michael, not fixed from here.
- **Planned lateral:** median chord along the planned azimuth inside the
  unit buffered **330 ft inward on every side** (2-mi DSU → ~9,900 ft).
  Estimate only — narvi's generation setbacks are unchanged. A stair-stepped
  or skewed unit (VaULt 44-45 S2: the southern band exists only in the east
  half) legitimately yields one full row and one short row — the review
  page's map shows it; it is geometry, not an artifact.
- **Depth window:** declared land depths are echoed verbatim and are **NOT
  local depths** (often a reference-log pick miles away — Toucan 9,515′
  declared ≈ 9,950′ correlated). `--window` passes the engineer's
  CORRELATED window and requires `--window-basis`. Without it the declared
  numbers are used and labelled "declared (NOT local — correlate)".
- **Rights come from the DSU row, never the tracts** (Michael, 2026-09-26).
  The tracts narvi attaches to a DSU carry their own declared windows; the
  runner compares each to the DSU's and lists them on the review page
  (open, amber, plus a WARNING) when they differ — 44-45 S2's DSU says Top
  of Bone Spring → Top of Wolfcamp while its tracts say Surface → COE and
  Surface → 11,950′. The DSU window is used regardless; which paper governs
  is the reviewer's call.
- **Rights bounds (current land SOP):** each DSU row's `Min_Depth` /
  `Max_Depth` is `Surface`, `COE` ("center of earth" = unbounded below), a
  depth, or a **formation phrase** ("Top of Wolfcamp Formation"). A phrase is
  a position in the stratigraphic column (`config/strat_column.yaml`, a
  MIRROR of Engineering's `nomenclature.xlsx` — change the workbook first,
  then the mirror, bump `strat_version`), so the allowed benches follow by
  ORDER and no depth is ever invented: *Top of Bone Spring → Top of Wolfcamp
  = AVA_0 … BS3_S* (Avalon sits inside Bone Spring; WCXY is the top of
  Wolfcamp). An unrecognized phrase is a WARNING and that side stays open.
- **The review surface is `review.html`** (written by `propose`, re-rendered
  by `python -m dealintake.cli review --run-dir …`): a deal overview map by
  lateral class, then one panel per DSU — the map (offset PDP laterals and
  BOX sticks coloured by bench, inside vs crossing, the planned
  chord), the TVD strip (local bench medians against the rights window, the
  declared depth lines drawn as declared-not-local), and the bench table
  (local TVD, vs window, offset PDP ≤3 mi, PDP in unit, BOX sticks in/crossing,
  location source, scope, why), and the **gunbarrel** (Michael, 2026-09-28):
  a cross-section perpendicular to the planned azimuth in the rule-16 frame
  (origin = unit centroid, sign rule v2: reads W → E for N-S-ish plans, S → N
  for E-W-ish; `geo.near_seam` flags plans within 3° of the 45° seam) — the
  PROPOSED rows (one hollow square per stick at the bench's local median
  TVD, "bench: n sticks @ spacing") against the EXISTING producers whose
  lateral overlaps the unit along the laterals (filled = ≥ 30 % co-extent
  in the unit, rule 9; faded = side/partial neighbours; a well entirely
  beyond the unit's ends is not drawn). A bench that KEEPS its BOX sticks
  shows those sticks, each at its own depth — they are the proposal, and what
  `evaluate` adopts (Starlight 2026-11-25: the page drew generated rows for
  kept benches). BOX sticks of other benches are NOT
  drawn — our proposal vs PDP only, nothing outside the depth rights; the
  TVD window is the proposed benches ± 1,500 ft (producers outside it are
  counted in the title, not plotted); a producer at a round-100 TVD is drawn
  hollow (permit depth, suspect — rule 10; VaULt 25-26-27 "WCB_1 at
  13,000 ft" was a 2008 well with a permit TVD). Rows are narvi previews
  at the REVIEWED benches when `benches.yaml` exists, else at the seed. It
  exists so topfill/underfill calls are made by eye on the page (BS3_S rows
  sitting over WCA_1/WCXY producers) — the runner never excludes a bench for
  its development SCENARIO; it does cull rows inside a producer's depletion
  envelope (PDP proximity, next bullet) and draws them. Stacked DSUs say
  "same footprint as …".
- **PDP proximity** (config v14, Michael 2026-10-19, Chevron Farmouts — "from
  my head", every number PROVISIONAL; `dealintake/proximity.py`): a generated
  row is CULLED when an existing producer (any bench, its own included) sits
  within `pdp_proximity.vertical_ft` (300 ft, |producer TVD − our landing
  TVD|) AND `horizontal_ft` (800 ft, the MEDIAN perpendicular gap over the
  shared length — not the midpoint offset) while running alongside ≥
  `overlap_min_frac` (30 %) of OUR stick (rule-9 co-extent, pairwise).
  Producers = every horizontal within 1.5 mi, not just the gunbarrel's
  in-unit set (6-7's BS3_C edge row is culled by a parallel well in the
  next unit, 0 % in ours). The cull runs after `min_leg_ft` and BEFORE
  `keep_side` / `drop_<side>_rows` / `n_wells`, in `propose` (preview) and
  `evaluate` (locations), and the winerack anchor is chosen after it. On a
  first propose a bench with EVERY row culled seeds off ("PDP proximity:
  all n rows within …"), and the stagger is redrawn without it; a partly
  culled bench stays on with the count in its why. The gunbarrel draws
  culled rows as ×, near-misses (inside `near_miss_ratio` 1.25× either
  distance — 375 ft / 1,000 ft) in amber; the bench table has a "PDP
  proximity" column; near-misses, permit-TVD producers (round-100 TVD, rule
  10: flagged, never culled) and all-culled benches go to "Needs a look".
  Benches that keep BOX sticks are flagged (culled per stick only on the
  reviewer's `cull_box_pdp: true`) and never seeded
  off: the rule is read on the kept sticks themselves, at their own depth, and
  the legs inside an envelope are listed in the bench's why (Starlight 215-216:
  the seed had judged a generated row at the local median depth and turned
  WCA_1 off, while its BOX stick sat 319 ft above the producer). NOT the sql/50 660-ft
  vertical-parent gate: that one TAGS analog wells (midpoint offset, 1,000-ft
  band, other-bench parents, shielding) and never removes anything; this one
  removes OUR rows and shares no constant with it. Calibration (Chevron seed,
  2026-10-19): it reproduces Michael's hand calls on 15-22 (west rows 783 /
  123 ft off WCB_1 4238935214) and 6-7; on 49-50-5 BS3_C (332–358 ft over
  the BS3_S producers) survives at 300 ft as near-misses — he dropped it by
  hand. Old `benches.yaml` files with `drop_<side>_rows` written for
  proximity double-drop under v14 (flagged) — remove those keys.
  **Michael reviews the page and states the exceptions in chat; the operator
  records them in `benches.yaml` — he never reads the YAML** (feedback
  2026-09-22).
- **Reviewer keys in `benches.yaml`** (VaULt walkthrough, 2026-09-28) — the
  operator writes these from Michael's calls; `propose` previews and
  `evaluate` honour them: per bench `tvd_ft` (his landing TVD for a bench
  with thin/no local control — a geology call), `spacing_ft` (the pattern —
  overrides the nearby BOX-stick spacing below), `n_wells` (cap, "4-per-section" = 4 @ 1,320), `keep_side:
  west|east|north|south`, `drop_east_rows: n` (and west/north/south — the n
  rows nearest that side, for PDP there or basin-edge conservatism), `role:
  upside`, `winerack: false` (opt OUT of the default stagger — a unit's
  generated benches are placed together, adjacent benches half a spacing
  apart, Michael 2026-10-08; on a narrow unit the stagger can cost a row:
  Rally Caps 1-12 WCB_2 4 -> 3), `pdp_proximity: false` (keep the rows the
  PDP-proximity rule would cull — a reviewer call, decision-logged),
  `pdp_proximity_ignore: [api10, ...]` (exempt named producers from the cull;
  the rest still cull; their would-be culls are listed), `well_type: uturn`
  (narvi U-turns — spacing_ft is LEG-TO-LEG; ONE location per well carrying
  its total completed lateral, as narvi persists it and the Blue Ox drop
  reads it; a U-turn bench is placed on its own, never staggered; its analog
  POOL is drawn on the COMPLETED lateral — sum of the two legs, curve
  excluded — not the unit's planned chord: Michael 2026-10-22; no production
  penalty for being a U-turn, drilled vs completed is Steven's economics),
  `pin_offset_ft` (put a row at that gunbarrel offset, the lattice runs
  through it at spacing_ft — hand-drawn layouts: the RIP Harambe blob mockup
  = WCA_2 `pin_offset_ft: 0` @ 1,320 -> -1,320 / 0 / +1,320; a pinned bench
  is not staggered), `stagger_lead: true` (on ONE staggered bench: it keeps
  its layout whatever the row counts say — RIP Harambe 15-22 forced to
  WCA_2 2 + WCB_1 2 instead of the count rule's 3 + 1); per
  unit `min_leg_ft` (drop stair-step stubs) and `anchor: east|west|center`
  (where narvi hangs the rows — a LEASE-LINE anchor also runs the laterals
  parallel to that line, not the long axis; Michael 2026-10-22, RIP Harambe
  Boondoggle U-turns "anchor to east line", blob "centered" 3 wells =
  `anchor: center` + `n_wells: 3`). `cull_box_pdp: true` (per bench,
  Michael 2026-12-03, Summit: "cull BOX sticks inside a producer's
  envelope") = on a bench that KEEPS BOX sticks, drop each stick inside a
  producer's depletion envelope and keep the rest; default is flag only.
  The handoff culls the same sticks from narvi's adoption by name.
  `azimuth_deg` (unit level, Michael
  2026-12-03, Summit / Pecos Pride "east-west") = the planned bearing,
  degrees TRUE, axial, in place of the unit long axis; re-run `propose`
  after setting it. `end_setback_ft` (unit
  level, Michael 2026-12-01, Snare) = the HEEL / TOE setback when it differs
  from the 330-ft side setback (his narvi plans use 100 ft at the lateral
  ends): propose, evaluate and the handoff's narvi save all generate with it
  (`geo.narvi_setbacks` maps it onto narvi's N/S vs E/W edge setbacks by the
  plan's azimuth). The chord estimate is not recomputed — correct
  `planned_lateral_ft` beside it. Sides are compass
  words; the runner maps them onto the rule-16 frame (on a 162° plan the
  +offset side is WSW, so "east" is the negative side). Every key lands in
  the decision log.
- **Per-unit bench seed → `benches.yaml`:** current-SOP packages carry
  **depth-severed stacked DSUs** (identical polygons, different rights and
  WI/NRI — VaULt "2-11 (Bone Spring)" over "2-11 (WCB)"), so benches are
  decided PER UNIT. `propose` seeds `benches.yaml` with a reason on every
  row: off when outside the rights by stratigraphic order, no local control,
  or thin control; numeric windows judged on LOCAL medians (in → on, out →
  off); a bench within 200 ft of a window edge is decided by the formation
  in the DSU NAME when there is one ("(WCB)"), else inside-edge on /
  outside-edge off; a bench whose every generated row is inside the PDP
  depletion envelope → off (why names the producers). The file also carries
  each unit's `planned_lateral_ft`
  for the reviewer to correct. A re-run of `propose` never overwrites it
  (fresh seed → `benches.seed.yaml`).
- **Bench proposal:** each local bench's offset-median TVD vs the window →
  `in_window | edge (within 200 ft of a boundary) | out | no_window |
  no_depth`. Landing TVD is always offset-well medians, never tops. A bench
  with < 3 real-depth wells is marked thin control.
- **Flow-unit screen at gate 2** (config v20, 2026-12-09; Michael, David / Goliath):
  BOX sets density one bench at a time, so adjacent benches each get full
  credit. The warehouse stores a screen on the record stick sets
  (`box.stick_screen_record`, rule `flow_unit_3`): whole bench rows flagged
  where a 300 ft TVD window of the BOX DSU plans 2 or more laterals above the
  most drilled in those benches within 5 mi. On a FIRST propose a bench whose
  BOX sticks in the unit are ALL flagged seeds OFF, with the screen's numbers
  and the alternate row in its why; a bench flagged in part keeps its seed
  (flag only). The bench table's "Flow-unit screen" column shows it either way.
  Turning a flagged bench on in `benches.yaml` IS the recorded override; the
  page then says "ON: reviewer override" and lists it under "Needs a look".
  Reading the column: `either/or with X` = a substitute bench could give way
  in its place (he keeps the stronger-performing one, checked on offsets in
  anduin); `BS3_S or WCXY: reviewer's choice` = no order holds between those
  two; the "laterals over" number is what he would THIN by where both rows
  have precedent (thinning is a hand edit of the bench's `spacing_ft`, the screen
  only drops whole rows). Flagged sticks are still inventory and still
  forecast: the screen changes the seed, never the warehouse.
- **Gate 2 — location source per (unit × bench)** (Michael, 2026-09-25; on
  BOX sticks since config v18, 2026-11-25):
  keep a bench's BOX sticks ONLY when every stick is inside the
  unit (50-ft digitizing tolerance, every leg) AND the sticks are oriented
  like our plan (axial difference ≤ `alignment.azimuth_tolerance_deg`, 20°)
  AND their LEG length fits our planned lateral (± the basin tolerance).
  Otherwise **narvi generates that WHOLE bench** (never a mixed bench). A
  stick set is laid out in its own DSU polygons, not the deal's unit, so
  crossing sticks and short-leg U-turns under a long-single plan are normal
  and mean "generate". A kept bench adopts the sticks as they are, U-turns
  included (it then pools on the sticks' completed lateral), and narvi saves
  it with bench source `box`. On four past deals (473 unit × bench cells) the
  rule kept 30 cells on BOX sticks against 15 on Novi sticks; 189 cells had a
  BOX stick against 287 with a Novi stick (no BOX sticks in BS2_C / WCC /
  WCXY / WDFD there). The review page shows each bench's BOX stick count,
  azimuth and leg length with the reason. Pad IoU vs `intel_pad_geom` is
  advisory only.
- **Spacing for generated benches** (config v18; v15 Michael 2026-10-22, RIP
  Harambe; `dealintake/spacing.py`, config `planned_spacing:`): reviewer
  `spacing_ft` / `--spacing` → else the SAME bench's **BOX sticks near the
  unit**: the median of the planned spacing those sticks carry
  (`spacing_ft`, set by the stick generator from producing-well spacing),
  within 1 → 2 → 3 mi until ≥ 6 sticks → else the bench's **offset PDP
  `lateral_closer_xy_ft`** within 3 mi (first prod ≥ 2016, NULL / 2,800
  sentinel out, ≥ 6 wells) → else **no number**: the bench is not previewed,
  goes to "Needs a look", and `evaluate` refuses until the reviewer sets
  `spacing_ft`. The 880-ft fallback is retired. Resolved per UNIT (each unit
  generates at its own nearby number; the pool's tight-spacing class uses
  the median over the bench's units; a unit with none of its own borrows
  that median, labelled). The review page shows the source, radius and IQR
  per bench; an IQR wider than 15 % of the median is flagged "mixed", and the
  text says when most of the sticks' spacing was set from wells 10+ miles
  away. Known read: a bench with no BOX sticks (BS2_C, WCC, WCXY, WDFD on
  the 2026-11 record sets) falls to the PDP closer-XY or to the reviewer.
  The chain no longer measures gaps between drawn sticks. The neighbour-gap
  function and its four config knobs stay, because the BOX stick generator
  measures producing-well spacing with them — do not remove them.
- PDP already in the unit (≥ 30 % overlap) per bench — feeds the tier flip.

**Reviewer gate — do not run `evaluate` until Michael confirms:** the
per-unit bench list and planned laterals (he reads `review.html`; the
operator applies his calls to `benches.yaml`, the decision of record), the
correlated window + basis, per-bench planned spacing, and any emerging
bench he wants included despite thin control. Walk him through the
"Needs a look" column of the review page's summary table first.

## Stage 2 — `evaluate` (Gates 2–7)

```
python -m dealintake.cli evaluate --run-dir runs/<deal>-<date>
       [--benches WCA_1 WCA_2 ...]       ONE deal-wide list (simple deals); omit to use benches.yaml
       [--spacing BENCH=FT ...]          per-bench planned spacing (default: nearby BOX sticks, config v18)
       [--radius BENCH=MILES ...]        reviewer pool radius (gate 5a)
       [--tc-single BENCH ...]           reviewer: ONE TC for the bench (escalate resolved / pooled, no multiplier)
       [--tc-groups BENCH=unitA,unitB[;unitC] ...]   reviewer TC grouping (gate 5b)
       [--cohort BENCH=N|pool ...]       reviewer cohort size: nearest N pool wells, or the whole pool
       [--short-history-transfer N | --no-short-history-transfer]
       [--no-anduin]                     warehouse + narvi only; split test falls back to the Novi EUR screen
python -m dealintake.cli render --run-dir ...        re-render dossier.md from signals.json
```

Writes `signals.json`, `dossier.html` (the review surface), `dossier.md`
(text record), `map_<bench>_curve_<a..>.png` (+ `map_<bench>.png` overview on multi-curve benches),
`well_sticks.json` (TC/pool laterals for the maps), `buildup_<bench>_<group>.csv`. A re-run overwrites them — copy the folder
first to keep a comparison. (`runs/` is git-ignored.)

**One pool per bench** (`planned_lateral.pooling: bench`, config v8 —
Michael 2026-09-28): every bench is pooled, split-tested and type-curved
ONCE, per 1,000 ft, and scaled **linearly** to each unit's planned lateral.
The pool's lateral band spans the units: shortest planned lateral × (1 −
tolerance) to longest × (1 + tolerance). The per-lateral-class pools of
v4–v7 were retired as "too cute": 25 mi around VaULt, 13.5k+ ft vs 2-mile
wells ran 0 to −12 % on cum-12 oil per 1,000 ft and −13 % to +8 % (mixed
sign) on 30-yr EUR per 1,000 ft, while the per-class curves moved the
other way — pool composition, not length — and the long classes held 0–12
wells. Two FLAGS replace the classes (flags only, never a filter):

- **Length check** (per bench): median per-1,000-ft of the eligible pool by
  lateral bucket (`planned_lateral.length_check.bucket_edges_ft`) vs the
  pool median; a bucket of ≥ `min_wells` beyond `flag_ratio` (1.15,
  PROVISIONAL) is flagged — linear scaling is suspect for that bench.
- **Lateral support** (per TC group × unit): cohort wells within the
  unit's own band and the cohort's lateral range. A planned lateral
  OUTSIDE the range is flagged `EXTRAPOLATED`; fewer than
  `min_wells_near_planned` (3) in band is flagged thin. The same table
  carries the curve scaled to each unit's lateral (EUR per well).

Known and accepted: a linear scale from a mostly-2-mile pool gets a 3-mile
EUR about right but front-loads year 1 by ~10 %. Say so when a long unit
is flagged. `pooling: class` restores the v4–v7 behaviour (benches keyed
`WCB_1 @ 12,620 ft`). The split test still runs per unit — a GEOGRAPHIC
split is a separate question from length. Every unit's benches + lateral
land in the decision log (gate 1), marked when edited vs the seed.

**The cohort is tier-blind** (`codev.tier_order_scope: none`, config v10 —
Michael 2026-09-29). Each TC group's cohort is the nearest `max_wells` of its
pool, whatever the wells' development scenario. Scenario is controlled at
the reviewer's bench selection (the gunbarrel step drops aggressive
placements); the dossier REPORTS it and never selects on it:

- the tier table shows each cohort well's own history (over/under an
  unshielded vertical parent, pad-mate codev, standalone) with medians;
- the **standoff table** puts each unit's planned sticks (nearest
  other-bench producer inside the 660-ft parent gate, vertical distance)
  beside the cohort's own parent standoff. Units whose sticks are parented
  more often, or tighter, than the cohort are named in ONE flag per TC
  group — the curve does not carry that penalty and the reviewer risks by
  hand. An other-bench producer within `codev.same_landing_ft` (150 ft,
  PROVISIONAL) of a stick is the same landing under a different tag — a
  neighbour, reported apart ("same landing, different tag"): check the tag
  or the placement.

**Cohort size** defaults to the nearest `type_curve.max_wells` (20).
Nearest-first lets the units with the closest offsets set a pooled curve
(VaULt BS3_C: 12 of 20 wells sat beside two units, three units contributed
none, and the curve read 57.0k against a 51.5k pool median). `--cohort
BENCH=N|pool` is the reviewer's override, decision-logged. Show the
"Built from" table by nearest unit before recommending it.

Why (VaULt BS3_C): a topfill-first cohort gave 38.6k bbl/1,000 ft from 9
wells — 4 of them one pad on the east edge with ~9 months of history and
parents at 261–416 ft — applied to sticks with 400–570 ft of standoff.
Geology and scenario could not be separated at that n, and the penalty was
over-applied. `unit` (v9) and `bench` (v7–v8) remain as config values. A
reviewer `--tc-single` / `--tc-groups` call is scoped to the units it was
made on — re-confirm it when the pool definition changes.

Order of operations is fixed and matters: **classify the pool → fit the
whole pool in anduin → transfer → split test → fill each group's cohort**.
Filling before splitting starved remote units and hid a real split (Toucan).

### Gate 3 — bench support

Per location: `pdp_count_3mi`, live from `pdp_support_for_geom` (same sql/30
predicate set) for kept BOX sticks and narvi-generated sticks alike. Bench
status per unit = median vs `bench_inclusion.pdp_count_3mi_min`:
`pass | escalate (marginal: live re-count before excluding) | escalate
(unscorable)`. It counts RAW producers (no vintage floor, no lateral band,
no months check) — passing Gate 3 never guarantees Gate 5 finds 10 TC wells.
The quarterly matview under-states support between vintages; a marginal
fail is a re-count, never an auto-exclude. TVD excess vs 3-mi offsets is
shown beside it (WCB_2 deep-TVD context).

### Gate 5a — eligible pool

Candidates = producing horizontals in the TVD-corrected bench within the
radius. **Reviewer pool rule** (config v16, Michael 2026-11-04, Eggs Tyrone —
deep rights under a developed WCA, WCB_1/WCB_2 tags unreliable, no underfill
analogs exist): a deal-level `pools:` section in `benches.yaml`, one entry per
bench —
```
pools:
  WCB_2: {tags: [WCB_1, WCB_2], below: [WCA_1, WCA_2], min_standoff_ft: 400}
```
`tags` = the formation_blueox tags drawn into the pool; `below` +
`min_standoff_ft` keep only wells at least that far below the MEDIAN TVD of the
`below` benches' producers around each candidate (config `pool_standoff:` —
1 mi, then 2 mi, ≥ 3 wells, round-100 permit TVDs never in the reference).
Exclusions read `standoff<400`, `no_standoff_ref`, `permit_tvd` (a candidate at a
round-100 TVD). The pool flags count the wells per tag, give the standoff range,
and name the wells within 25 ft under the threshold (one pad can straddle it —
TVD is a lateral median). The water cohort keeps the bench tag (BOX's rule;
flagged). `admit_standalone: [api10, ...]` (Michael 2026-12-01, Snare) keeps the
NAMED wells despite the `spacing_standalone` exclusion — for a planned stick that
is itself unbounded in its bench (one WCB_2 well; Longfellow 802H, the first well
at that depth, read 2,800 ft). Every other exclusion still applies; the pool flag
and the decision log name the wells. The buildup table carries each well's TVD and standoff. Set the
planned bench's own `tvd_ft` to match (Eggs Tyrone: 11,150 ft ≈ 440 ft under
the WCA). Excluded WITH REASONS (a well can carry several): first production
before `first_prod_after`; lateral outside the pool band — shortest planned
lateral × (1 − tol) to longest × (1 + tol), tol = the per-basin tolerance
(delaware 25 % / midland 40 % — mirrors ledger §9), widened to
`long_lateral.tolerance` (0.40) for a planned lateral ≥
`type_curve.long_lateral.min_ft` (12,500 ft);
`months < min_months_data`; spacing class `standalone` (NULL or ≥ 2,800
sentinel) or `tight` (< 0.65 × planned spacing), judged AS-OF-FIRST-
PRODUCTION; no codev context.

Radius steps 5 → 7.5 → 10 mi until the pool reaches `min_wells`. The
**edge trigger** (median distance to nearest in-bench PDP > 15,840 ft, or
ring decay `pdp_count_1mi / pdp_count_5mi` < 0.04 — both PROVISIONAL)
blocks concentric extension and routes to a reviewer-confirmed
strike-biased set. **Emerging benches false-positive it**: thin in-bench
development reads as a basin edge (Toucan BS2_S: stuck at 2 wells / 5 mi).
Remedy: `--radius BENCH=MILES` — exactly that radius, edge block bypassed,
decision-logged. `min_wells: 10` is an uncalibrated scaffold value; under
it the cohort gets an `under_count` flag, not a block.

### Gate 5 — scenario tiers and the fill

**First-order scenario tiering (Michael, 2026-09-28).** For each bench ×
class the runner reads what is PRODUCING IN THE UNITS within
`codev.scenario_band_ft` (1,000 ft) above/below the planned bench (from the
gunbarrel's in-unit producers) — that set is the cohort's parent test, not
the deal-wide planned stack: `topfill_underfill` = the candidate had an
**unshielded vertical parent** in one of those benches; `codev` = an
ADJACENT planned bench came on within ±180 d (pad-mates, the greenfield
analog); `stack_standalone` = the rest. Later-child wells no longer tier as
topfill_underfill. Scenarios are NEVER chained ("WCB_2 under WCA" is
matched; "…and co-developed with WCB_1" is not — the data thins out and the
plan does not need it; VaULt: WCB_2-as-WCA-underfill has 31 analogs within
25 mi, the chained case 2). Michael's stated basis for dropping a bench is
often experience of poor performance, not zone absence; the dev_scenario
medians can test it (WCB_1 under WCA near VaULt: cum-12 13.0k vs codev
14.0k per 1,000 ft — no significant degradation) — offer the numbers, keep
his call. "Vertical parent" is the **house rule of record, `curated.dev_scenario`
(sql/50, Michael 2026-09-23)**: online > 180 d earlier, closest parent's
lateral MIDPOINT within **660 ft** of the subject lateral, TVD within
**1,000 ft**, and not **shielded** — a co-developed other-bench well sitting
between subject and parent hides it (Hellfire East E 8HU). The runner reads
the view's gated parent lists and re-checks shielding per adjacent bench
from `bench_context`; it copies no threshold. A parent beyond the gate is
NOT a parent (the ungated co-extent rule diluted the Midland topfill
hindcast signal 1.23× → 1.05×; gated 1.12–1.22×). Default order codev →
stack_standalone → topfill_underfill; **flips** to topfill_underfill first
when a STRICT MAJORITY of the class's units have producers within the band
of the bench (tie keeps the default). Fill: first tier nearest-first up to `max_wells`
(20); later tiers only top up to `min_wells`. Flags: `first tier capped`,
`under_count`, `first_tier_share < 50 %`. Per-tier median Novi EUR/1,000 ft
is shown so the bias direction of the tier mix is visible. The buildup
table and CSV carry each well's `scenario_class` (sandwich > topfill >
underfill > codev_stack > standalone) beside its deal tier — the tier is
relative to the DEAL's adjacent benches; the class is relative to ANY bench.

**Scenario-matched analogs outside the runner** (same rule, same answers):
- `python -m scripts.find_analogs --bench WCB_2 --scenario underfill
  --polygon unit.geojson` (or `--near LAT,LON --radius-mi R`) — API10 list +
  scenario detail + cum per 1,000 ft; `--parent-bench LSSH --parent-side
  above` for a bench-pair pull ("WCA_1 beneath LSSH", no vertical window,
  no shielding); `--min-parent-age-days` for parent age. Use it when the
  reviewer wants "wells that saw what these sticks will see" for a cohort
  the tiers don't express (e.g. sandwich only, or a specific parent bench).
- anduin's **Development scenario** filter section (class, subject bench,
  parent bench + side + age) is the same view synced onto `wells.scenario_*`;
  a `find_analogs` pull and an anduin lasso with the same filters return the
  same API10s (49/49 parity, 2026-09-25). The buildup waterfall has a
  `scenario` stage after spacing, so a scenario-filtered TC saved in anduin
  documents its culls. Both are the reviewer's tools for building the REAL
  curve after the runner's preview; the runner itself does not filter by
  class — it tiers and fills.

### Fault context — reported, never selected on (config v19, `faults:`)

Michael 2026-12-01 (Snare): he overlays two Horne 2022 layers in anduin —
**basement faults** (Delaware Basin + Central Basin Platform) and **shallow
normal faults** (a dissolution feature) — and compares wells that CROSS a
trace with wells that do not, to judge whether a feature matters at the depth
of interest ("not in all cases"). `dealintake/faults.py` makes that read
reproducible from the GeoJSON layers in `dealintake/fault_layers`. Per layer
a lateral is **crosses** (intersects a mapped trace), **near** (no crossing,
nearest trace within `near_ft`, 1,000 ft PROVISIONAL) or **clear**. Per TC
group the dossier shows:

- each unit's planned sticks by class, the traces through the unit, and the
  nearest trace — marked when the nearest point is the trace's **mapped end**
  (a drawn tip is an interpretation; the fault need not stop there);
- the cohort's median performance by class, and a well table (crossers first);
- ONE flag per layer when both sides hold `split_min_wells` (3) and the
  crossing median is ≤ `split_flag_ratio` (0.8, PROVISIONAL) × the rest.

Read it with these limits, and say them: the traces are 2-D map lines (the
basement layer is drawn at the Top Ellenburger, not at the landing depth),
mostly regional interpretations; the split is uncontrolled (operator, vintage,
completion and location are not separated). Calibration case: Snare WCB_2 —
5 of 10 cohort wells cross a basement trace, median 34,628 vs 65,686 bbl per
1,000 ft; the 55,272 curve blended both, and the unit sits at the mapped end
of two faults. The runner never drops a well for it: which population the
sticks belong to is the reviewer's call (a `_v2` curve, or risking). A missing
layer file is a stated flag, not a failure.

### Gate 5.5 — anduin fits + short-history transfer

Missing fits are created for the whole pool; existing fits are reused.
Then, ON BY DEFAULT (`type_curve.short_history_transfer_months: 9`): wells
with < 9 months AFTER PEAK receive the pool's long-well **median Di/b** per
stream, keeping their own peak qi. Hindcast basis: own-fit next-12-month
oil bias +12–16 % at 9 months → +6–11 % with the transfer; it adds
per-well scatter, so it is for type curves, not single-well forecasts.
The dossier lists lenders, lender medians (nominal + effective), rewritten
api10s, locked rows kept, and a **vintage-gap flag** when lenders are ≥ 3
years older than the short wells. anduin refuses (422, no writes) below 5
long-well lenders — recorded, not fatal; the short wells keep their own fits.

**With vs without:** for each TC group that contains transferred wells the
runner refits only those wells, computes the without-transfer TC, then
re-runs the transfer so anduin ends in the default state. A bold
**"did not reproduce the donor medians"** flag means anduin may NOT be in
the default state — stop and check before anything else touches those wells.

### Gate 5b — one type curve or several

Run on the whole pool, metric = anduin oil EUR/1,000 ft (Novi EUR screen
under `--no-anduin`). Units with ≥ 6 pool wells are testable. **Split only
when BOTH** max/min unit median > 1.25 AND the rank test is significant at
0.05 (Mann-Whitney for 2, Kruskal-Wallis for > 2); exactly one → `escalate`;
neither → `single_tc`. Indistinguishable units are merged into clusters;
units under 6 wells never split — they borrow the nearest cluster's curve
(document a multiplier if the reviewer sees a difference). The per-unit
"pool wells" count assigns each well to ONE unit (containing, else nearest),
so two adjacent units can read 29 and 0 while sharing the same offsets
(VaULt 44-45 S2 / N2); the "offsets ≤ 1 mi (shared)" column beside it is the
non-exclusive count — read that one for "does this unit have analogs". The along-axis
gradient (bbl/1,000 ft per mile, R²) is always reported. On `escalate` with
a continuous gradient and no clean break, Michael decides: one TC with the
gradient noted, or a cut where geology says — pass it back as `--tc-groups`
(named groups; the unnamed rest pool together). It is decision-logged with
what the test said.

### Gate 6 — autoforecast QC (flags only)

Per TC group: cohort table per stream (n, median 1-yr effective, IQR,
median nominal Di, median b) and per-well flags — `fit_at_bound` (anduin's own
bound check, passed through — flagged, never "fixed" by widening), `di_dispersion` (|De − cohort median|
> 10 pts), `eur_per_1000ft_outlier` (robust z > 3.5), `peak_month_vs_cohort`
(± 2 months, per-stream peaks). **The Di LEVEL is never a flag** — 65–75 %
effective is typical but varies by area/bench; SPREAD within a cohort is
the signal (different reservoir or an unreliable autofit). Di spread flags
oil only; gas and water spreads are report-only (gas tracks real GOR
behavior; TX water is often a vendor-calculated flat WOR).

### Gate 6b — screen water from MEASURED-water analogs (config v12, `water:`)

The cohort's own water is often vendor-calculated (a frozen filing WOR). So each TC
group's water is rebuilt as BOX does it (D107 / D110; Michael, Option A, 2026-10-19).

1. **Pick the measured-water cohort.** `dealintake/water.py` selects same-bench wells
   whose water is MEASURED, around the group's units:
   - "measured" = sql/41 measured; NM wells unless insufficient; seller VDR daily water;
   - a well above `water.wor_cap` (15) total water / total oil over months 1-24 is left out,
     whatever its label, here and in the fallback (config v22; BOX's rule of 2026-12-25).
     A flag appears when the cap took a well the selection would otherwise have used;
   - same rules as the oil cohort, on circles of 5 → 20 mi, then 30 / 40 / 50 mi, until
     10 wells are eligible;
   - if fewer than 3 are found at 50 mi, fall back to the bench's mixed water, flagged.
2. **Fill missing forecasts.** anduin fits any of those wells that lack one.
3. **Preview water.** Water = WOR vs cumulative oil fitted on that cohort × the TC's own
   oil (anduin `ratio_cohorts`).

The dossier shows it beside the Arps water, with:
- the cohort's size, reach and source;
- its **water tier**: validated only on Delaware WCA_1 / WCA_2 / BS2_S (where BOX water
  passed its one-time holdout), provisional elsewhere, including all of Midland.

`water.save_ratio` decides what the handoff saves.
- **true** (config v13 onward, the default): the curve is saved with
  `stream_modes.water = ratio` + `ratio_cohorts.water`, and the tier and source go in
  `filter_spec.dealintake.water`. The Blue Ox drop ships that water as P50 volumes and
  declares it as `zone_water_basis[<zone>]` (ledger §14).
- **false:** the saved curve keeps Arps water.

This is the SCREEN drop only. Michael's manual drop uses his own TCs.

### Gate 7 — the comparison, and the surface

Charts per TC group: rate vs time (log) AND cumulative vs time, oil and gas,
per 1,000 ft (Michael, 2026-09-26).

**`dossier.html` is what Michael reads** (written by `evaluate` and
`render`; `dossier.md` beside it is the plain-text record). It opens with
the unit plan and a one-row-per-curve summary (pool, n, oil EUR/1,000 ft
vs Novi and the % gap, Di nominal + effective, b, gas EUR, split verdict,
QC flag count) linking to each bench × class panel: map, pool + tiers +
transfer, split test, then per TC group the **rate-time overlay** (anduin
TC per 1,000 ft, oil + gas, log scale, 120 months — the Novi
representative-stick median as a 2-segment Arps dashed beside it, the
no-transfer curve dotted when one exists), the three-stream table, QC and
the buildup table (collapsed). Walk him through the page, not the markdown.


A curve with no representative Novi stick (none of the bench within 1 mi in
the lateral band — Starlight WCA_1 / WCA_2) carries the flag "no Novi
comparison"; the type curve stands alone.

Per TC group, all three streams: Novi (median of the unit's representative
sticks; segment-1 Di with the share pinned at Novi's 3.65 /yr cap, segment-2
Di beside it) vs the anduin TC preview, plus **gas two ways** — independent
Arps and ratio-to-cum-oil on the TC's own oil curve (GOR fit R² shown).
Hindcast context: gas Arps runs low (−6 % → −14 % with more history, GOR
rises in the holdout); the ratio method inherits the oil forecast's error.
Arps stays the default until more deals are compared. **Gas basis =
anduin** (Michael 2026-09-28); any stream where Novi and the TC differ by
more than `qc_flags.stream_gap_flag_ratio` (1.5×) is flagged on the group
and shown as "Gas: Novi/TC" in the summary table (VaULt WCB_1 @ 9,900: Novi
gas 3.6× the TC). The Novi representative-stick pull for generated legs ≥
`type_curve.long_lateral.min_ft` uses the long-lateral tolerance (0.40) —
a deal-intake-specific reading of ledger §9 so 15,000-ft legs still get a
Novi comparison; the other §9 consumers are unchanged. Which forecast goes
to finance is Michael's call per bench — the dossier presents, never picks.

### Proximity + lateral normalization — PROTOTYPE, report-only (config v17, `normalize:`)

Michael 2026-11-04 (Eggs Tyrone): read BOX's own machinery on the deal. `dealintake/normalize.py` (lazy-imported; a
failure is written to the section, never fails the run) computes per bench, per unit:
- **stick factor** — D150 continuous proximity (`box/record23.d150`: level × F_rule, Delaware R2 / Midland R3) on each
  generated row, counting every producer ≥ 12 months on at the production-vintage date (D115 stick side, BOX pair metric
  in UTM-13N feet, BOX's exclusion list);
- **analog factor** — the same model on each cohort well, drilled side (parents ≥ 12 months on at ITS first production,
  permit TVDs out);
- **Cui** — `box/lateral.relative` (D50): E(unit lateral) ÷ mean E(cohort laterals).

Reading **A** = curve of record × (stick ÷ mean analog factor) × Cui. Reading **B** = the nearest `cohort_size` wells of
the bench's pool rule WITHOUT its `scenario_classes`, analogs inside `lateral_window_ft` (5,000–15,000 ft, BOX 16b), with
their own anduin TC preview, × the same ratio and Cui; "B per well" does the translation well by well (median). The ratio,
not the absolute factor, is what applies: the cohort's own production already carries its depletion. Cohort B fits missing
anduin forecasts (only_missing); nothing else is written, and nothing in the curve, cohort or handoff changes. Eggs Tyrone
first read: 21-28 −3 % (stick 0.93), 9-16 −22 % (stick 0.75; WCB_1 producers within 150 ft of our landing count as
same-depth neighbours).

### Gate 8 — handoff to narvi + anduin (`.\di handoff <deal> [--apply]`)

`dealintake/handoff.py`. The dry run writes `handoff_plan.json` +
`handoff.html` (status READY/BLOCKED, curves = Blue Ox zones in tab order,
the narvi scenarios, a plan view + gunbarrel cross-section per DSU); it
writes nothing. `--apply` writes, in order:

1. **narvi** — one composed scenario per DSU through narvi's own save
   (`deal_id` = narvi's slug of the parcel label, `scenario_id` =
   `plan_<slug>`, name = label — the UI convention, so a reload in narvi
   re-saves the same row). narvi has no row rules, so the plan previews the
   identical recipe, matches every leg to a dossier location (<= 50 ft) and
   sends the rest as `culled_wells`; staggered benches carry evaluate's
   `pin_offset_ft`. Any dossier location the recipe can't reproduce =
   BLOCKED. After each save the planned sticks per bench are read back and
   must equal the dossier, or it stops before anduin.
2. **anduin type curves** — name = the dossier's compass name, members = the
   dossier cohort, peak_ramp, per lateral ft, Arps on every stream; the saved
   oil EUR is reported against the dossier preview.
3. **anduin deal** + the curves assigned to it. The deal is matched by name, then by the
   same name or codename ignoring case and spacing, then by a saved Blue Ox config carrying
   this codename; it is created only when nothing matches, and two candidates are refused
   (Snare 2026-12-01: the reviewer's deal was `snare`, the handoff asked for `Snare` and
   created a second deal on the same codename). The dry run prints which deal `--apply`
   would write to.
4. **Blue Ox config** — one zone per curve (PUD; UPSIDE when every unit has
   `role: upside`), scope = that curve's units, tab order shallow -> deep;
   codename from the run; existing levels / months / prepared_by kept. A deal that already has zones this
   handoff never wrote (the reviewer's own drop config) is NOT re-pointed: the curves are
   saved beside his and the apply stops, `--replace` to overwrite. The
   PUT pins the narvi scenarios, so the drop skill starts with nothing stale.

`handoff_state.json` records what the handoff wrote. A re-run skips
unchanged rows, updates its OWN untouched curves in place when a fresh
evaluate changed a cohort (same id: membership + re-aggregate), and
**refuses** anything edited since: a curve whose membership / fit /
overrides / risking changed (always — no override flag), a narvi re-save or
a hand-edited Blue Ox config (`--replace` overwrites those two). anduin
"versions" are never used (Michael 2026-10-08). The handoff curve is the
frozen SCREEN record; when a zone earns a work-up, Michael builds a separate
`<name>_v2` curve on the same deal in the normal anduin flow and compares the
two. Next: the `blueox-curve-drop` skill from step 0.

**Stagger** (default, Michael 2026-10-08): a unit's generated benches are
placed together. The bench that keeps the most rows after its row rules
(tie -> the deeper bench) keeps its layout; the others are pinned half a
spacing off it (`pipeline.winerack_legs`), so a row rule never costs the
other bench a well (Rally Caps 1-12: WCB_2 4, WCB_1 3 between them).

## Reading the result with Michael

Lead with numbers and units; walk the dossier in this order:
1. Deal-level FLAGs (e.g. planned laterals differ > 25 % → per-unit bands).
2. Bench matrix: any `escalate`, any `generate`, Edge = yes.
3. Per bench: pool size + radius, transfer block (mismatch flag?), split
   recommendation, then each TC group's comparison and QC flags.
4. Weak or odd wells: name them (api10, operator, EUR/1,000 ft vs cohort
   median, what Novi's screen says) and ask **cull or keep** — never decide.
5. Decision log: every reviewer override must appear there.

Reviewer levers, all decision-logged or visible in the dossier:
`--benches`, `--spacing`, `--radius`, `--tc-groups`,
`--short-history-transfer N` / `--no-short-history-transfer`.

## Known gaps (state them, don't paper over)

- **anduin oil b = 1.00 is an ARTIFACT**, not a fit: the cum-fit's harmonic
  branch has zero gradient in b at the 1.0 start value. Every TC and lender
  median shows it. Being handled in a separate anduin session — do not fix
  or compensate from here.
- **Gate 4's `inflation_ratio` band is NOT in the v2 dossier.** The runner
  reads the column but reports the TC-vs-Novi three-stream comparison
  instead; the yaml `forecast_source` section is unused by the runner. The
  ratio is still visible in erebor's Highgrade tab.
- The strike-biased well set is not generated — on an edge trigger the
  runner flags and stops extending; the reviewer supplies a radius or a
  manual set.
- Provisional / uncalibrated: edge-trigger thresholds, `min_wells: 10`,
  `di_bounds_per_stream`, every `pdp_proximity` distance (300 / 800 ft, the
  1.25× near-miss band — one deal of calibration). Residual +6–11 % transfer bias is unexplained
  (vintage-matched lenders did not remove it).
- A well's `scenario_class` is relative to ANY bench; the tier is relative
  to what is producing in the unit within the band. Read the class column
  as context, the tier as the selection driver.
- The `codev` tier still uses the DEAL-wide planned stack for "adjacent"
  (pad-mates); with stacked DSUs a bench can count as adjacent because the
  twin plans it. Genuinely overlapping polygons that enable
  the SAME bench would each get locations for it — the reviewer owns that
  double count in `benches.yaml`. Do NOT infer overlap from DSU names:
  VaULt "2-11-14-23" and "2-11" share section numbers in different blocks
  and sit 5.5 mi apart (caught by Michael 2026-09-28) — check geometry.
- The planned-lateral chord estimate misreads odd-shaped units and units
  whose azimuth fell back to the long axis (VaULt 44-45 S2: 4,620 ft) —
  correct it in `benches.yaml`. Unit key `azimuth_deg` (2026-12-03, Summit /
  Pecos Pride: a square section whose every offset runs E-W) sets the planned
  bearing — TRUE compass degrees, axial; re-run `propose` after setting it
  (chord, preview and gunbarrel frame all follow), then fix
  `planned_lateral_ft` to the new chord. Since
  2026-09-26 the plan is the unit long axis and the grid is advisory; the
  runner still does NOT read the in-unit PDP azimuth. When a unit's PDP run
  against its long axis (VaULt 36-37-38: one 70° well under a 162° plan;
  25-26-27: 55/70° and 158/162° mixed), show Michael the numbers and take
  his azimuth.
- narvi places U-turns only at leg-to-leg spacing at or above its floor
  (`uturn_min_leg_to_leg_ft`); below it a `well_type: uturn` bench comes back
  as singles. `propose` flags it ("U-TURN NOT PLACED") and does not override
  the floor (Pecos Pride, 918 ft, 2026-12-03).
- A bench's planned-stack TVD can rest on one well (thin control) — it is
  printed in the proposal; say so when it happens.
- `pdp_support_for_geom` is live while `intel_pdp_support` is quarterly —
  small count differences between them are data drift, not a defect.
