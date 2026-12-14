# Delaware WCC -> WCB_2, accepted as a class (2026-12-14)

Michael accepted the neighbour screen's Delaware WCC -> WCB_2 flag as a class on 2026-12-14, after carding it well by
well in two rounds: the screen was right on 83 of 85 (60 of 61 that pass the radius pre-check, 23 of 24 held back). In
the same decision the opposite flag, Delaware WCB_2 -> WCC, is rejected (right on 7 of 35) and is no longer queued
(`box/tag_neighbor_screen.REJECTED_GROUP`).

This folder holds the 29 wells the screen raised in that class on a live run after the day's three seed loads, none of
which carries a human call. **They were not carded.** Every verdict is ACCEPT by the class decision, and
`verdict_source` says so on each row. `evidence.csv` has the depth, the local WCB_2 band and the witness count per well.

| Section | Wells | Counties |
|---|---|---|
| passes the pre-check | 13 | Culberson 5, Eddy 6, Reeves 2 |
| held back by the pre-check | 16 | Culberson 6, Eddy 8, Lea 1, Loving 1 |

Median distance to the local WCB_2 band median: 76 ft (limit 120 ft); median 7 witnesses.

## What this is not

The nightly rule does not apply this class. It has no step that proposes WCC -> WCB_2 in the Delaware: Step 1 leaves
these wells `unresolved` and Step 3 reads `gm_no_control` (889 WCC wells on the 2026-12-14 run). The class is applied
here the way the 2026-10-28 class-accepted rows were: as rows in `seeds/formation_tag_overrides.csv`, through a
reviewed PR and a seed load.

Each load shifts the local bands, so a later screen run can raise more wells in the class (54, then 51, then these
29). Repeat the run after the load until it raises none.
