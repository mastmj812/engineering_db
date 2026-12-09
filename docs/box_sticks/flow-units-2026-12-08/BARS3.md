# Flow-unit screen, step 2c: rule `flow_unit_3` and its bars

Written and committed BEFORE `flow_unit_3` was scored (2026-12-09). `flow_unit_2` met its cards bar with no margin
(10 of 12, `STEP2B.md` sections 8 and 9). Michael, 2026-12-09: "Yes, next version" with the three changes below.

**What is and is not a test here.** All three changes come from the 12 scored cards and David / Goliath, so bars H1
to H5 and H13 CONFIRM them. The test is H11: 12 new cards from DSUs not seen before.

## Rule `flow_unit_3` (changes from `flow_unit_2` in bold)

1. Pool, window (300 ft on the BOX plan), density, over-threshold (2.0 laterals, two stick benches): unchanged.
2. Cap = the highest density drilled by wells of the window's benches among DSUs within 5 mi (10 mi fallback, 5
   DSUs), **read inside any 350 ft TVD window of the drilled DSU** (was 300 ft). An operator who drilled the same
   two rows 320 ft apart has set the precedent for a plan that lands them 284 ft apart (card 11).
3. **WCXY yields.** Delaware: when the window that is over holds a WCXY stick row and any lateral (stick or producer)
   of BS3_S or WCA_1, the WCXY row gives way, before any well count (David / Goliath and card 7, Michael's reading:
   BS3_S vs WCXY is ownership, and WCXY is the row he drops against either neighbour).
4. **BS3_S / WCXY is no longer a pooled target** (pooling let the pair outrank WCA_1 on card 7). Pooled targets are
   Delaware {WCB_1, WCB_2, WCC} and Midland {WCB_2, WCC}. The missed BS3_S / WCA_1 pair stays out (card 7: WCA_1 does
   not belong in that target).
5. Give way otherwise as in `flow_unit_2`: the target with the fewest drilled wells within 5 mi; inside a pooled
   target, the row with the least vertical standoff from the other targets' laterals.
6. **Either/or, restated.** An alternate is named only when it is a stick row inside the same window: the other rows
   of a pooled target, or BS3_S for a WCXY flag. The flag says whether the swap would also clear the window.

Not in this version, by decision or deferral: thinning rows instead of dropping one (needs a forecast re-run);
choosing the stronger-performing bench inside a pooled target (Michael's method in anduin; a possible later tie-break).

## Bars

| Bar | Test | Pass |
|---|---|---|
| H1 | David / Goliath (BOX DSU 11341): BS2_C and WCXY rows flagged whole | both whole |
| H2 | David / Goliath: sticks flagged in BS2_S, BS3_C, BS3_S, WCA_1 | 0 |
| H3 | Seven deal runs: rows the reviewer KEPT as BOX rows that the rule flags | <= 10 % |
| H4 | Same runs: rows the reviewer turned off, share flagged | reported |
| H5 | Flagged inventory laterals per basin | 1 % to 8 % |
| H6 | No judged DSU left with a window over its cap | 0 |
| H7 | Only inventory sticks; U-turns whole; no producer | 0 violations |
| H8 | Re-run identical | identical |
| H9 | DSUs losing all inventory sticks | 0 |
| H10 | Every named alternate is a stick row of the flagged window; the David / Goliath WCXY flag (WCA_1 + WCXY window) names none | both true |
| H11 | 12 NEW cards, seed 20261209, from flagged DSUs that host no unit of the seven deal runs and are none of the 12 already scored: 8 Delaware, 4 Midland, at least 3 with an alternate. Michael scores AGREE / SWAP / KEEP ALL / OTHER per flagged row | >= 10 of 12 agree or swap; scored by Michael |
| H12 | Outlier exposure of the plain maximum | reported |
| H13 | The 12 scored cards: the 10 agreed cards keep exactly their flagged rows; card 11 (Midland 20919) has no flag; card 7 (Delaware 15020) flags WCXY and neither BS3_S nor WCA_1 in its upper window | all three; the WCB_2 + WCC thinning on card 7 is a known miss and not part of the bar |

Reported without a bar: flagged sticks and oil EUR by basin and bench (record runs 36 / 38), windows not judged, the
600 ft second look, the ten largest flag sets, the difference from the `flow_unit_2` flag list.
