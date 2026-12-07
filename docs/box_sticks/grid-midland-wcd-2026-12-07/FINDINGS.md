# BOX sticks generator 0.14: the grid rung on Midland WCD only

2026-12-07. **Nothing applied, nothing stored, no record touched.** A generator default for the NEXT Midland stick set; sets
24 and 25 and forecast runs 36 and 38 are unchanged. A new set, a forecast run on it and a reprice are each their own go.

This is choice 1 of `docs/box_sticks/grid-midland-2026-11-21/FINDINGS.md` section 6 ("WCD only ... it has not been run; it
needs one more files-only regeneration to check M5"). That regeneration is section 4 below.

## 1. Why now

Steven's capex model (2026-12-07, #eng-updates) flagged Midland WCD stick 10097489 at 7,487 ft TVD, below his zone floor of
7,672 ft. Twelve WCD sticks on three pads on the eastern edge (19318, 19328, 19329; Howard / Mitchell) sit at 7,300 to
7,487 ft. The two nearest WCD producers, 0.9 and 1.1 mi west of pad 19329, landed at 7,791 and 7,787 ft.

Cause, traced on record set 25:

- Every WCD producer within 5 mi lies west-southwest of the pads (bearings 254 to 258 deg). The direct rung needs 3 same-bench
  wells within 2 mi (pad 19329 has 2, 19328 has 1, 19318 none); the thickness rung needs wells on more than one side.
- The landing fell to the offset rung: the pad's WCA_1 depth + one WCA_1-to-WCD separation from the 30 nearest WCD wells
  (5,511 + 1,976 = 7,487 ft at pad 19329).
- The separation is not constant there. It is about 1,800 ft 6 to 7 mi west, 1,930 to 1,990 ft at 2.6 to 3.4 mi, and 2,140 to
  2,160 ft at the two nearest wells: WCA_1 climbs toward the shelf at about 100 ft / mi, WCD at about 30 ft / mi.

## 2. What changes

| File | Change |
|---|---|
| `box/sticks/grid_rung.py` | `MIDLAND_WCD_TABLE`: the Midland table cut to WCD (interval WOLFCAMP_D to STRAWN, held-out error 43.3 / 142.8 ft from bar M1). `BASINS` now holds it. No bound, no flag, no other bench. `MIDLAND_TABLE` (all five benches) stays, switched off |
| `box/sticks/core.py` | `VERSION = "box_sticks_0.14"` |
| `scripts/box_sticks_grid_rung.py` | `score --basin midland` still scores the full table |
| `tests/test_box_sticks_grid_rung.py` | the shipped tables; one new test (12 in the file) |

A WCD landing on the offset rung takes the grid: gridded Wolfcamp D top + the regional fractional position x the gridded
thickness to the Strawn. Direct, thickness and bracket landings of WCD are not moved. A pull now hashes the Midland grid
files too (`grid_inputs`, already written for this case).

## 3. Read-only test on record set 25 (before the code change)

Offset-rung WCD pads, grid prediction at the centroid of each pad's sticks, scored against the median evidence depth of WCD
wells within 2 mi. The grid's fraction is learned from wells 5 to 15 mi away, so those wells are held out for it; the offset
rung has seen them.

| Population | Pads / sticks | Offset rung, median / P90 abs error | Grid, median / P90 | Sticks more than 300 ft off: offset -> grid |
|---|---|---|---|---|
| Offset-rung WCD pads with a WCD well within 2 mi | 233 / 737 | 80 / 312 ft | 71 / 197 ft | 92 -> 47 |
| The pads more than 300 ft off | 29 / 92 | 498 / 1,212 ft | 165 / 1,091 ft | 92 -> 40 |

The grid is closer on 130 of the 233 pads and on 24 of the 29. Control: on the 372 pads where WCD has a direct landing the
grid sits a median 46 ft from it (P90 153 ft), in line with bar M1 (43 / 143 ft).

Not fixed, 40 sticks in three clusters where the grid and the offset rung agree with each other and a lone nearby well
disagrees with both by 600 to 1,500 ft: pads 19506 / 19594 / 19710 (well at 8,560 ft), pads 20698 / 20699 / 20711 / 20765 /
20785 (wells at 9,091 to 9,532 ft), pads 20177 to 20179 and 22251 (well at 11,357 ft). The wells' tags or depths are the
likelier problem; not examined here.

## 4. Files-only regeneration (bar M5 for WCD only)

One fresh read-only pull, 2026-12-07 20:47 UTC, tag run 30. Before: main at `8f57d50`. After: this branch, the landing frame
rebuilt on the same cache. `compare_summary.json`, `compare_moved_midland.csv`, `compare_rungs_midland.csv`.

| | Before | After |
|---|---|---|
| Sticks | 32,863 | 32,855 |
| Benches dropped in a depth conflict (`reconciled_out`), **M5** | 201 | **201** |
| DSU x bench on the grid rung | 0 | 764 (718 with sticks; 2,190 sticks), all WCD |
| DSU x bench whose landing changed | | 726, every one offset -> grid |
| Direct landings changed | | 0 |
| Landings changed on any other bench | | 0 |
| Ids carried | | 32,854 of 32,863 (99.97 %); 9 stop, 1 starts |

- Depth shift of the 726: median 68 ft, 90th percentile 301 ft.
- The 8 sticks net are all WCD, one row each on ten pads (nine lose a row, one gains one): at the new depth a row falls
  inside, or clears, the envelope of an existing well (`envelope_same_landing` 23,815 -> 23,826, `envelope_stacked` 12,294 ->
  12,292). No bench is dropped.
- Pads 19318 / 19328 / 19329: 7,300 / 7,435 / 7,487 ft -> 7,807 / 7,817 / 7,830 ft, 4 sticks each before and after.

**M5 passes for WCD only**, as the 2026-11-21 findings expected.

## 5. Found on the way, NOT part of this change

On this pull the unchanged generator (main) fails its own invariant I2 and refuses to write a Midland set: pad 20753, four
WCB_2 sticks sit 106.4 ft off the half-spacing stagger against WCB_1. The same four violations appear with this branch. For
the comparison above both sets were written by a scratch runner that logged the violations instead of stopping; that runner
is not in the repo. **The next Midland set cannot be generated until pad 20753 is understood**, with or without this PR.

## 6. Not done

- No store, no record flip, no forecast run, no back-test on 0.14 (a store needs one).
- The Delaware was not regenerated; its table is the same object as before and its tests pass unchanged.
- The three clusters of section 3 and pad 20753 are open.
