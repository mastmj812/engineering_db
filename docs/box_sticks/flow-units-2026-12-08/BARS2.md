# Flow-unit screen, step 2b: rule `flow_unit_2` and its bars

Written and committed BEFORE `flow_unit_2` was scored (2026-12-08). `flow_unit_1` failed bars F2, F3 and F5
(`STEP2.md`). Michael, 2026-12-08: "Yes, re-base" on the plain local maximum with a 2-lateral threshold, and BS3_S /
WCXY read as one target (his reading: which of the two an operator lands is ownership or tagging, not preference).

**What is and is not a test here.** The cap statistic and the threshold were picked from the `flow_unit_1`
sensitivity grid, which was scored on the same seven deal runs. Bars G1 to G5 therefore CONFIRM the choice; they do
not test it. The test is G11: cards from DSUs outside those runs, scored by Michael.

## Rule `flow_unit_2` (changes from `flow_unit_1` in bold)

Per DSU, on the record BOX stick sets. Read-only: a list of flagged sticks, nothing stored.

1. Pool = inventory stick laterals + producers in the DSU's cross-section with a depth.
2. Window = any 300 ft TVD interval starting at a pool lateral's depth; bench set S = the benches inside it; density =
   pool laterals per section of developed width.
3. Cap = **the HIGHEST** density drilled, inside any 300 ft window, by wells tagged with a bench of S, among DSUs
   within 5 mi (10 mi when fewer than 5 such DSUs; still fewer: not judged).
4. Over = the window holds at least **2.0** laterals more than its cap allows, and inventory sticks of at least two
   benches are inside it.
5. **Targets.** Benches that are alternatives for one target are pooled. A pair is a substitute pair when, in the
   step 1 pair table (`pair_summary.csv`, drilled DSUs showing a density): median TVD gap <= 300 ft, each bench shows
   a density in >= 30 DSUs, and the DSUs developing BOTH are <= 1/3 of the smaller of the two counts. Pairs sharing
   a bench chain into one target. Applied to the committed table this gives: Delaware {BS3_S, WCXY} and
   {WCB_1, WCB_2, WCC}; Midland {WCB_2, WCC}. Every other bench is its own target.
6. **Give way.** In the window with the largest excess, the TARGET with the fewest drilled wells within 5 mi (all its
   benches summed; planned-survey wells excluded) gives up one whole row; ties go to the target with fewer laterals
   in the window, then the deeper. When that target has stick rows of several benches in the window, the row that
   goes is the one closest in depth to the window's laterals of OTHER targets (the row with the least vertical
   standoff); with no other target in the window, the row with fewer laterals, then the deeper.
7. **Either/or.** A flag on a row whose target has another stick row in the window names that row as the alternate,
   and says whether flagging the alternate instead would also bring the window under the threshold. The reviewer may
   swap to match the rights held; the screen does not know ownership.
8. Repeat from 2 until no window is over. The 600 ft window stays a reported second look.

## Bars

| Bar | Test | Pass |
|---|---|---|
| G1 | David / Goliath (BOX DSU 11341): BS2_C and WCXY rows flagged whole | both whole |
| G2 | David / Goliath: sticks flagged in BS2_S, BS3_C, BS3_S, WCA_1 | 0 |
| G3 | Seven deal runs: rows the reviewer KEPT as BOX rows that the rule flags | <= 10 % |
| G4 | Same runs: rows the reviewer turned off, share flagged | reported |
| G5 | Flagged inventory laterals per basin | 1 % to 8 % |
| G6 | No judged DSU left with a window over its cap | 0 |
| G7 | Only inventory sticks; U-turns whole; no producer | 0 violations |
| G8 | Re-run identical | identical |
| G9 | DSUs losing all inventory sticks | 0 |
| G10 | David / Goliath: the WCXY flag names BS3_S as its alternate; every flag whose target has a second stick row in the window names an alternate | both true |
| G11 | 12 cards, drawn with seed 20261208 from flagged DSUs that host no unit of the seven deal runs: 8 Delaware, 4 Midland, at least 3 with an alternate. Michael scores each flag set agree / disagree (agreeing with the alternate counts as agree) | >= 10 of 12 agree; scored by Michael, not by this run |
| G12 | Outlier exposure of the plain maximum: share of flagged rows whose cap DSU sits more than 2.0 laterals per section above the second-highest DSU, and the flag set if those caps were read at the second-highest | reported |

Reported without a bar: flagged sticks and oil EUR by basin and bench (record runs 36 / 38), windows not judged,
the 600 ft second look, the ten largest flag sets, the difference from the `flow_unit_1` flag list.
