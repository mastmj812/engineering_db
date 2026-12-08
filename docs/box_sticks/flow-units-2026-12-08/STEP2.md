# Flow-unit screen, step 2: rule `flow_unit_1` scored against its bars

Read-only. Nothing stored. Same pull as step 1 (2026-12-08). Bars: `BARS.md`, committed before scoring (a1fca1b).
Oil EUR = the stored 50-yr technical EUR of the record runs (Delaware run 36, Midland run 38).

Reproduce: `python -m scripts.box_sticks_flow_screen --out docs/box_sticks/flow-units-2026-12-08 --cache runs/flow_units/cache
--runs <the seven deal run dirs> --unit 12997 --box-pad 11341` (add `--sensitivity` for the grid in section 3).

## 1. Result: the rule as written FAILS three bars

| Bar | Result | Pass |
|---|---|---|
| F1 David / Goliath flags BS2_C and WCXY whole | BS2_C 6 of 6, WCXY 6 of 6 | yes |
| F2 no stick flagged in the reviewer's kept BOX rows | BS3_S 4 of 4 flagged (BS2_S, BS3_C, WCA_1: 0) | **no** |
| F3 kept BOX rows flagged across the deal runs, <= 10 % | 6 of 33 (18 %) | **no** |
| F4 reviewer-off rows flagged (reported) | 20 of 106; of the 43 with a recorded reviewer call, 4 | - |
| F5 flagged laterals 1 % to 8 % per basin | Delaware 15.0 % (8,078 of 53,782), Midland 12.0 % (4,373 of 36,524) | **no** |
| F6 no window left over | 0 DSUs | yes |
| F7 only inventory sticks, U-turns whole, no producer | 0 violations | yes |
| F8 re-run identical | identical | yes |
| F9 no DSU loses all inventory | 0 | yes |

Size: 11,098 of 78,667 inventory sticks flagged (14.1 %) in 2,341 of 7,923 DSUs, 3,311 bench rows. Flagged oil
5,152 MMbbl of 33,827 MMbbl inventory (15.2 %); 9,833 of the flagged sticks carry a forecast. Two DSUs had a window
with no precedent (not judged).

## 2. Why it fails

- **Whole rows overshoot a small excess.** A third of the flagged rows (1,116 of 3,311) were 1 to 2 laterals over
  their cap and lost 4 to 7 sticks each. Median excess 2.5 laterals.
- **The cap is stricter than step 1 sized.** Step 1 compared against the neighbours' densest window at any depth.
  The rule reads precedent for the same benches (correct), and drops the single highest DSU. Both lower the cap.
- **David / Goliath, in the rule's order** (`screen_unit_log.csv`): the BS3_S + WCXY + WCA_1 window holds 17
  laterals against a cap of 10.2 per section (7.1 over). The weakest-precedent test took BS3_S first (34 drilled
  wells within 5 mi against 37 for WCXY: a near tie decided the wrong way), then WCXY (4.2 over), then BS2_C (4.0
  over), then WCB_2 (3.3 over; the reviewer had it off for no control). Michael kept BS3_S.
- **Where the flags fall:** Delaware WCB_1 32 % and WCB_2 30 % of their inventory, WCXY 28 %, BS2_C 27 %, BS3_S
  18 %; Midland DEAN 45 %, JM 19 %, WCB_2 18 %, WCA_1 14 %. Full table `screen_by_bench.csv`.
- **Other kept rows flagged (F3):** EOG 304711 BS1_S (5), Reagan 58226 WCA_1 (2 U-turns), CJM 165847 DEAN (2) and
  WCB_1 (1), Oxy 155796 WCB_2 (2).

## 3. Sensitivity (NOT the rule; for the gate)

Same rule, two knobs: the cap statistic and the excess needed before a row gives way.

| Cap | Excess needed | Sticks flagged | Share | Flagged oil MMbbl | Rows flagged at David / Goliath | Kept BOX rows flagged |
|---|---|---|---|---|---|---|
| second-highest (the rule) | 1 lateral | 11,098 | 14.1 % | 5,152 | BS2_C, BS3_S, WCB_2, WCXY | 6 of 33 |
| second-highest | 2 | 8,043 | 10.2 % | 3,858 | BS2_C, BS3_S, WCB_2, WCXY | 4 of 33 |
| second-highest | 3 | 5,101 | 6.5 % | 2,504 | BS2_C, BS3_S, WCB_2, WCXY | 3 of 33 |
| maximum | 1 | 7,632 | 9.7 % | 3,673 | BS2_C, BS3_S, WCB_2, WCXY | 4 of 33 |
| **maximum** | **2** | **4,982** | **6.3 %** | **2,428** | **BS2_C, WCXY** | **2 of 33** |
| maximum | 3 | 2,625 | 3.3 % | 1,347 | WCXY | 2 of 33 |

"Maximum, 2 laterals" reproduces the David / Goliath reviewer edit exactly and would pass F1, F2, F3 (6 %) and F5.
It was found after scoring, on the same seven deal runs, so it is fitted to them: it needs a fresh check (cards)
before it is called a rule. The plain maximum also brings back the outlier risk step 1 named.

## 4. Second look at 600 ft (reported, flags nothing)

The same rule with a 600 ft window alone would flag 22,085 laterals. Run after the 300 ft rule it would take
10,909 more. A 600 ft window spans benches that are drilled as separate targets; not proposed as a rule.

## 5. David / Goliath card

`unit_gunbarrels_screened.png`: BOX full (48 laterals with the 3 producers), screened by the rule as written (28),
the reviewer plan (32), three drilled DSUs within 5 mi. The screened panel differs from the reviewer plan by the
BS3_S row (and the reviewer's generated BS1_S / WCB_1 rows sit at slightly different offsets than the BOX rows).

## 6. Decisions for Michael at this gate

1. **Rule strictness.** The rule as accepted is too strict by its own bars. Recommend re-basing on "maximum, 2
   laterals", restated as `flow_unit_2` with new bars, and checked on cards drawn from DSUs outside the seven deal
   runs before it is adopted.
2. **Tie-break for which row gives way.** Drilled-well count picked BS3_S over WCXY on 34 vs 37 wells. Options:
   prefer the row with fewer laterals in the window only on a clear margin, or a fixed order per flow unit
   (e.g. WCXY gives way to WCA_1 and BS3_S; BS2_C to BS2_S). His call.
3. **Whole rows vs the size of the excess.** Whole rows are what keeps the forecasts untouched. The 2-lateral
   threshold is the cheap guard against a 1-lateral overrun costing a 6-stick row. Thinning stays deferred.
4. Step 3 (storing the flag) is not started and should wait for the rule to pass its bars.
