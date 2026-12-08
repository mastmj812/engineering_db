# Flow-unit screen, step 2: the rule and its bars

Written and committed BEFORE the rule was scored (2026-12-08). Michael accepted the three step 1 recommendations
("Yes, all three"): the tag-blind 300 ft TVD window is the rule, the cap is the local maximum after an outlier
check, and whole rows of the bench with the weakest local precedent give way.

## Rule `flow_unit_1`

Per DSU, on the record BOX stick sets. Read-only: it produces a list of flagged sticks, nothing is stored.

1. **Pool** = inventory stick laterals + producers in the DSU's cross-section with a depth (as step 1).
2. **Window** = any 300 ft TVD interval starting at a pool lateral's depth. Its bench set S = the benches of the
   inventory sticks and producers inside it. Its density = pool laterals per section of developed width.
3. **Cap** for a window = the SECOND-highest density DRILLED, inside any 300 ft window, by wells tagged with a bench
   of S, among DSUs within 5 mi (the DSU itself included). Fewer than 5 such DSUs: 10 mi. Still fewer: the window is
   not judged (counted, never flagged). The step 1 change: precedent is read for the same benches, not for the
   neighbour's densest interval at any depth.
4. **Over** = the window holds at least 1.0 lateral more than its cap allows over its developed width, AND inventory
   sticks of at least two benches are inside it. One bench alone in a window is never flagged: per-bench density
   is the generator's decision of record.
5. **Give way**: in the window with the largest excess, flag EVERY inventory stick of one bench in that DSU (the whole
   row; a U-turn stick whole). The bench = the one in the window with the fewest drilled wells of its own tag within
   5 mi of the DSU centre (planned-survey wells excluded); ties go to the bench with fewer laterals in the window,
   then to the deeper bench. Repeat from 2 until no window is over.
6. The 600 ft window is reported as a second look and flags nothing.

## Bars

| Bar | Test | Pass |
|---|---|---|
| F1 | David / Goliath (BOX DSU 11341): the rule flags the BS2_C row and the WCXY row whole | both flagged whole |
| F2 | David / Goliath: sticks flagged in the benches the reviewer kept as BOX rows (BS2_S, BS3_C, BS3_S, WCA_1) | 0 |
| F3 | Reviewer calls across the deal runs on BOX sticks (Summit x5, Starlight, Snare): unit x bench rows the reviewer KEPT as adopted BOX rows that the rule flags | <= 10 % of kept rows |
| F4 | Same runs: unit x bench rows where BOX has sticks and the reviewer turned the bench off, share the rule flags | reported, no threshold (reviewer reasons include PDP proximity, rights and thin control, which this rule does not test) |
| F5 | Size: flagged inventory laterals per basin | between 1 % and 8 % |
| F6 | After the rule no judged DSU has a 300 ft window over its cap with two stick benches inside | 0 left |
| F7 | No stick flagged outside inventory; every flagged U-turn stick has both legs flagged; no producer touched | 0 violations |
| F8 | Re-run on the same pull gives the identical flag list | identical |
| F9 | DSUs that lose ALL inventory sticks | 0 |

Reported without a bar: flagged sticks and oil EUR by basin and bench from the record runs (Delaware run 36, Midland
run 38); windows not judged for lack of precedent; the 600 ft second look; the ten largest flag sets.
