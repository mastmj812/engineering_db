# Formation-tag QA/QC: neighbour consistency of today's tags (2026-12-09)

Read-only. No tag changed, nothing written to the warehouse. Built by
`python -m scripts.tag_neighbor_screen --out docs/formation_tag_review/2026-12-09` on the live warehouse of 2026-12-09.

## What was measured

- **Wells:** 61,136 producing horizontals, Delaware + Midland, on the tag every app reads today
  (`wells_enriched.formation_blueox`).
- **Depth:** lateral-median survey TVD where the well has a survey (52,872 of the judged wells), else header TVD.
- **Set aside, never judged and never used as evidence (4,599):** 3,379 planned surveys, 672 shallower than 4,000 ft,
  507 round-100 header depths with no survey, 21 with no depth, 20 live depth exclusions. **Judged: 56,537**
  (Delaware 27,818, Midland 28,719).
- **Neighbours:** laterals within 1.5 mi, same basin. A local band = 3 or more seasoned wells of one bench with
  IQR of 150 ft or less, the subject left out. OTHER / unmapped wells never form a band.
- **Consensus flag** (the September detector, constants unchanged): the well sits within 120 ft of another bench's
  band, its own band is at least 2x farther or absent, and the runner-up band is at least 1.5x farther.
- **Testable** means the detector could say agree or flag. 34 % of judged wells are not testable at 1.5 mi (no
  coherent band within 120 ft, or two bands too close to separate). They are reported, not counted as agreement.

## 1. Is it working?

| | Delaware | Midland |
|---|---|---|
| Judged wells | 27,818 | 28,719 |
| Testable | 15,597 | 21,950 |
| Tag agrees with neighbours | 12,965 (83.1 %) | 20,666 (94.2 %) |
| **Flagged** | **2,632 (16.9 %)** | **1,284 (5.8 %)** |
| Flag rate at 1.0 mi / 2.0 mi | 11.9 % / 21.6 % | 4.3 % / 8.4 % |

The same measure as the 2026-11-05 baseline (band test, 1 mi, well closer to an adjacent bench's median by more than
25 ft), before and after the rule cutover of 2026-11-16:

| | 2026-11-05 | 2026-12-09 |
|---|---|---|
| Delaware band disagreement | 9.8 % (2,364 of 24,118) | 9.2 % (2,184 of 23,796) |
| Midland band disagreement | 5.5 % (1,447 of 26,522) | 4.2 % (1,137 of 26,790) |
| Delaware close pairs inverted, adjacent / 2+ benches apart | 3.69 % / 0.78 % | 3.37 % / 0.74 % |
| Midland close pairs inverted, adjacent / 2+ benches apart | 0.87 % / 0.09 % | 0.69 % / 0.06 % |

Reading: the cutover and the human calls since moved Midland by about a quarter (5.5 to 4.2 %) and Delaware by little
(9.8 to 9.2 %). Midland is in good shape. Delaware is not, and the gain there came from specific classes (BS3_C 8.3 to
3.7 %, WCB_2 12.0 to 10.8 %), not from the Wolfcamp A and B benches, which did not move (WCA_1 13.4 to 13.0 %,
WCA_2 14.5 to 14.4 %, WCB_1 12.5 to 12.4 %, WCXY 13.1 to 14.0 %).

## 2. Where is it not working?

**By tag source** (flagged share of testable wells):

| Source | Delaware | Midland |
|---|---|---|
| Enverus string | 21.4 % (2,171 of 10,158) | 6.5 % (834 of 12,862) |
| Novi string | 7.4 % (374 of 5,035) | 4.7 % (389 of 8,264) |
| Rule, step 1 | 27.7 % (44 of 159) | 6.2 % (31 of 497) |
| Human call | 19.5 % (43 of 220) | 9.2 % (30 of 327) |

- Delaware tags that come from the Enverus interval are three times as likely to be out of step as Novi-sourced ones.
  Same finding as November; unchanged.
- Delaware rule-step-1 rows flag at 27.7 %. Small sample (159 testable), but it is the highest of any source and worth
  a look before more classes are accepted.
- 73 of 804 judged human calls are flagged. The screen disagrees with a person on 9 % of calls, which is the size of
  its own error bar on any single well. Classes below should be read with that in mind.

**By bench, worst first** (benches with 150 or more judged wells):

| Bench | Judged | Testable | Flagged |
|---|---|---|---|
| Delaware AVA_1 | 507 | 244 | 93 (38.1 %) |
| Delaware WCC | 994 | 395 | 124 (31.4 %) |
| Delaware WCXY | 1,856 | 1,221 | 326 (26.7 %) |
| Delaware WCD | 155 | 61 | 15 (24.6 %) |
| Delaware WCA_2 | 4,243 | 2,811 | 633 (22.5 %) |
| Delaware WCA_1 | 5,275 | 3,671 | 708 (19.3 %) |
| Delaware WCB_1 | 1,881 | 1,265 | 237 (18.7 %) |
| Delaware WCB_2 | 1,117 | 685 | 121 (17.7 %) |
| Midland WCC | 605 | 384 | 60 (15.6 %) |
| Midland DEAN | 1,008 | 825 | 102 (12.4 %) |

Everything else is under 7 %. Full tables: `consensus_by_bench.csv`, `consensus_by_county.csv`,
`consensus_by_bench_source.csv`.

**Flag classes** (3,916 flags; `flag_classes.csv`, per-well list in `flags.csv`, map in `map.png`):

| Group | Delaware | Midland | Largest classes |
|---|---|---|---|
| Thin Wolfcamp A split (WCXY / WCA_1 / WCA_2) | 1,210 | n/a | WCA_2->WCA_1 379, WCA_1->WCA_2 324, WCA_1->WCXY 255, WCXY->WCA_1 168 |
| Cross-bench | 1,085 | 997 | DE: WCA_2->WCB_1 177, BS3_S->WCA_1 130, WCB_1->WCA_2 120, WCXY->BS3_S 114, WCA_1->BS3_S 104. MID: WCA_1->WCB_1 217, WCA_1->DEAN 131, WCB_1->WCA_1 117, LSSH->DEAN 99, LSSH->JM 92 |
| Sub-bench | 221 | 268 | MID WCB_1->WCB_2 214; DE WCB_1->WCB_2 67, WCB_2->WCB_1 50, AVA_1->AVA_0 45, AVA_1->AVA_2 45 |
| Delaware WCC <-> WCB_2 | 96 | n/a | WCC->WCB_2 54, WCB_2->WCC 42 |
| OTHER at a tagged depth | 20 | 19 | DE OTHER->AVA_0 11; MID OTHER->WCD 10 |

1,885 of the 3,916 flags give the same answer at 1 and 2 mi (the pre-check). The rest move with the radius.

Caution on the big groups. Thin Wolfcamp A splits and Delaware WCA <-> WCB moves are the classes where depth did not
reach your bar in November (about 12 % agreement on Delaware WCA <-> WCB cards). A flag there says the names are
mixed at one depth locally; it does not say which name is right.

## 3. OTHER wells with tagged neighbours at the same depth

1,232 judged wells carry OTHER or no tag (Delaware 1,005, Midland 227).

| Distance to the nearest bench band | Delaware | Midland |
|---|---|---|
| Within 120 ft (flagged) | 20 | 19 |
| 120 to 300 ft | 12 | 7 |
| 300 to 600 ft | 50 | 16 |
| More than 600 ft | 383 | 111 |
| No bench band within 1.5 mi | 540 | 74 |

- **39 wells sit in a tagged band.** The two real classes: Lea **LEONARD -> AVA_0** (8 wells, 9 to 32 witnesses each,
  margins 260 to 740 ft) and Glasscock **CLINE -> WCD** (8 wells). The rest are singles (PENNSYLVANIAN -> MISS in
  Borden / Lynn / Martin, WOLFCAMP C AND ABOVE -> WCB_1 or DEAN, one each of ABO, BRUSHY CANYON, VAL VERDE ALL,
  DELAWARE VERTICAL, FUSSELMAN).
- **The other 1,193 look like real OTHER.** The large strings are shallow or shelf formations with no bench at their
  depth: DELAWARE 286, PADDOCK 249, BLINEBRY 107, SAN ANDRES 77, plus Devonian and deeper.
- So the pattern you saw is real but small: about 3 % of OTHER wells. The LEONARD -> AVA_0 class is already an
  accepted rule class, yet these 8 are still OTHER. Why the rule does not reach them is the first thing to check
  (not investigated here).

**Review queue:** `review_queue.csv`, 29 items that pass the pre-check, each with its nearest neighbours (median 20
wells) for one gun-barrel. 10 more are in `review_queue_held_back.csv` with the reason (the answer changes at 2 mi, or
a 1-mi read contradicts it). Every OTHER well with its nearest band is in `no_bench_wells.csv`.

## 4. Delaware WCC at WCB_2 depth

994 judged Delaware WCC wells. `delaware_wcc_block.csv` has every one, with WCB_2 wells as the yardstick.

**Depth below the local Wolfcamp A median** (WCXY / WCA_1 / WCA_2 pooled, 1.5 mi):

| | P10 | P25 | P50 | P75 | P90 |
|---|---|---|---|---|---|
| WCB_2 wells | 353 | 449 | 529 | 645 | 745 ft |
| WCC wells | 568 | 719 | 827 | 931 | 1,014 ft |

- **158 of 966 WCC wells (16 %) sit 400 to 700 ft below local WCA**, the WCB_2 band of record (2026-09-10). 144 of the
  158 take their tag from the Enverus interval. Counties: Eddy 56, Culberson 35, Lea 31, Reeves 31, Loving 3, Ward 2.
- **222 WCC wells lie outside the Delaware WCC record extent**, a median 11 mi from it: Reeves 61, Lea 54, Culberson
  38, Loving 26, Ward 20, Eddy 16, Pecos 4, Winkler 3. 49 of them are also in the 158.
- **Why neighbours alone do not settle it.** Of the 158: 80 have no coherent WCB_2 or WCC band within 1.5 mi, 37 sit
  in a local WCC band that agrees with them (a group of WCC tags at WCB_2 depth vouching for each other, the case a
  neighbour test cannot see), 23 are flagged -> WCB_2, 11 have only a WCB_2 band that is not decisive.
- Across all 994: 271 agree with a local WCC band, 54 flag -> WCB_2, **52 flag -> WCD** (median margin 752 ft; a
  second class worth a look), 10 flag -> WCB_1, 455 have no local WCB_2 or WCC band.
- **Grid, second opinion only** (wells with a B1 pick within 1 mi): WCB_2 wells land a median 103 ft below the WCB_2
  naming top (B1 + 214 ft; P25 to P75 44 to 215). WCC wells land a median 410 ft below it (297 to 505), P10 158. The
  grids have no surface that separates WCB_2 from WCC, so this is a depth scale, not a verdict.

Your suspicion holds up in the numbers. The size is 158 wells by depth, 222 by distance from the extent, 49 by both.

## 5. How it can be improved (for discussion, nothing built)

1. **WCC vs WCB_2 needs a depth-below-WCA test, not a neighbour test.** The rule has no witnesses for this pair and
   the 600-ft gross-miss bar never fires on it. A WCC tag 400 to 700 ft below local WCA with no local WCC band is a
   candidate class (112 wells here) to card.
2. **OTHER -> bench: find out why the accepted OTHER -> AVA_0 class skips the 8 Lea LEONARD wells**, and card
   CLINE -> WCD in Glasscock as a class (you called 18 Apache Glasscock OTHER -> WCD wells on 2026-11-11).
3. **Delaware Enverus-sourced Wolfcamp tags are the bulk of the problem** (2,171 of 2,632 Delaware flags). No rule
   step addresses them beyond the frozen vendor-pair winners.
4. **Track the number.** The band test and consensus rate are cheap (about 3 minutes); writing them into the nightly
   run row would answer "is it getting better" without a study.

## Limits

- A neighbour test cannot see a tag error that is locally coherent. Section 4 shows one (37 wells).
- 34 % of judged wells are untestable at 1.5 mi, more in the Delaware (44 %) than the Midland (24 %).
- Witness tags are today's tags, errors included. A flag is a reason to look, not a correction.
- The pre-check is a radius-stability check on plain local medians. It is not independent evidence.
- `map.png` is a static picture (the plan said an HTML map; a PNG was enough to show the pattern).

## 6. Verdicts on the first queue (Michael, 2026-12-10)

Marked in `review_queue.csv` (kept verbatim). 29 items, every one judged: **27 agree, 2 bench calls, 0 keep OTHER.**

| Class | Agree / carded | Flagged in total | Note |
|---|---|---|---|
| Delaware OTHER -> AVA_0 (Lea LEONARD) | 8 / 8 | 11 | already an accepted rule class; 3 Lea DELAWARE-string wells held back, uncarded |
| Midland OTHER -> WCD (Glasscock CLINE 8, FUSSELMAN 1) | 9 / 9 | 10 | 1 held back (SQUIRE 9008H) |
| Midland OTHER -> MISS (PENNSYLVANIAN) | 4 / 4 | 4 | |
| Midland OTHER -> DEAN (WOLFCAMP C AND ABOVE) | 2 / 2 | 2 | |
| Midland OTHER -> WCB_1 (WOLFCAMP C AND ABOVE) | 2 / 2 | 3 | 1 held back |
| Delaware OTHER -> BS2_S (ABO) | 1 / 1 | 1 | |
| Delaware OTHER -> BS3_C (VAL VERDE ALL) | 1 / 1 | 2 | 1 held back |
| Delaware OTHER -> WCD | 0 / 1 | 1 | item 18 WETHERBEE UNIT 42 423H: called **WCC** |
| Delaware OTHER -> WCC | 0 / 1 | 1 | item 29 WARWINK UNIVERSITY "18-37" -A- 3H: called **WCB_2** |

- On the gate of record (5 of 5, or 7 of 10) two classes pass as classes: Delaware OTHER -> AVA_0 and Midland
  OTHER -> WCD. The others are too small to be classes; their wells stand as single calls.
- The detector agreed with the reviewer on 27 of 29 (93 %), and on both misses the well does belong in a bench; only
  the bench differed. No OTHER well in the queue was judged to be correctly OTHER.
- **Open, item 29.** The WCC band the screen matched it to is two wells at the same 12,650 ft, WARWINK UNIVERSITY
  "18-34" -A- 2H and 3H, which carry human calls of WCC from 2026-11-08 (v5.2 cards 111 and 112). A WCB_2 call on the
  "18-37" 3H at the same depth conflicts with those two unless they change too. Not resolved here.
- Nothing is applied. The 29 calls are not in the seeds; loading them is a separate go.
- The 10 held-back wells were not reviewed.
