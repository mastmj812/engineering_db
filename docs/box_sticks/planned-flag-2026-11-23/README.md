# Planned-survey flag on producing New Mexico wells: review cards

Written 2026-11-23 from read-only queries. Nothing in the warehouse was changed. Builder:
`python -m scripts.box_sticks_planned_flag_cards --out docs/box_sticks/planned-flag-2026-11-23/cards`.

## Why

Shadow night 2 (2026-11-22) failed bar S4 after Novi re-issued New Mexico directional surveys. 59 Delaware sticks are now
`producing` on a well that carries the planned-survey flag (58 wells: Lea 36, Eddy 22). Every one of those wells has a first
production date. The question was whether the flag is wrong on them.

## What the data shows

Two copies of Novi v4 exist in the warehouse: `raw_novi` (live, re-issued rows loaded 2026-11-22) and `raw_novi_v4` (the
side-by-side copy: well headers loaded 2026-11-20 13:09 UTC, surveys 2026-11-19 20:32 UTC, before the re-issue).

| Measure (grain) | Reading |
|---|---|
| Flag, 11-20 copy to today (the 58 wells) | 54 went from not planned to planned; 4 were planned in both |
| Survey served today (the 58 wells) | 55 have more than 80 % of lateral steps on even 100 ft measured depth; the other 3 have 69 to 80 % |
| Survey in the 11-19 copy (8 of the 58 wells are held) | the 4 flagged not planned have 0 to 1 % of steps on even 100 ft; the 4 flagged planned have 95 to 97 % |
| Survey median today against Enverus TVD (58 wells) | 25 within 50 ft; 14 more than 200 ft apart |
| Flag flip across New Mexico (wells in both copies) | 2,614 wells went from not planned to planned, 896 of them producing horizontals (Lea 515, Eddy 379); 86 went the other way; Texas 0 |

Reading: on the four wells where the earlier survey can still be seen, the survey Novi serves today is a different survey,
written like a pre-drill plan, in place of one that reads as drilled. The flag describes today's survey correctly. What
changed is the survey, not only the flag.

Not shown here: whether the same replacement happened on the other 50 wells (their earlier surveys are not held), and whether
the cause is in Novi's share or in how the v4 loader reads it (`etl/novi_v4/queries.py` takes the flag from
`PLANNED_AS_DRILLED_SURVEY` and the stations from `DIRECTIONAL_SURVEY_STATION`, with no choice between surveys).

## Cards

`cards/index.html`. Ten wells: the eight held in the 11-19 copy (before and after), then the two whose survey today is
furthest from the Enverus TVD. This is not a random sample of the 58. All 58 wells are in `cards/wells_all.csv`.

On each card: black = the survey served today; blue = the survey in the 11-19 copy; green = Enverus TVD; yellow = the stick
the well takes out, with 150 ft either side.

Verdict words: **REAL** = the black survey is as-drilled (the flag is wrong). **PLAN** = the black survey is a plan (the flag
is right). **?** = cannot tell.

| Card | Well | Flag 11-20 copy -> today | Survey median, 11-19 copy -> today (ft) | Enverus TVD (ft) | Stick | Verdict |
|---|---|---|---|---|---|---|
| 01 | 3001545589 | not planned -> planned | 10,346 -> 10,416 | 10,374 | WCB_1 at 10,544 | PLAN; blue is the well |
| 02 | 3001546832 | planned -> planned | 9,492 -> 9,492 | 9,550 | BS2_S at 9,581 | PLAN |
| 03 | 3001548567 | planned -> planned | 8,984 -> 8,984 | 8,994 | AVA_2 at 8,994 | PLAN |
| 04 | 3001555099 | not planned -> planned | 10,355 -> 10,933 | 10,941 | BS3_C at 10,875 | PLAN; blue is the well (NMOCD) |
| 05 | 3001555200 | planned -> planned | 7,826 -> 7,826 | 7,850 | BS2_S at 7,930 | PLAN |
| 06 | 3001555311 | not planned -> planned | 8,668 -> 8,671 | 8,691 | BS3_C at 8,746 | PLAN; blue is real but is the sibling's survey |
| 07 | 3002549572 | not planned -> planned | 10,957 -> 12,021 | 10,934 | BS3_C at 12,028 | PLAN; blue is the well |
| 08 | 3002549870 | planned -> planned | 10,739 -> 11,620 | 11,620 | BS3_C at 11,743 | PLAN |
| 09 | 3002549313 | not planned -> planned | not held -> 10,072 | 4,993 | AVA_2 at 10,044 | PLAN |
| 10 | 3002549844 | not planned -> planned | not held -> 13,084 | 10,460 | BS2_C at 10,478 | PLAN |

## Verdicts (Michael, 2026-11-23): the black survey is a plan on all ten

The flag is right on every card. The ten wells fall into five cases:

| Case | Cards | What the 11-20 build did | Notes |
|---|---|---|---|
| As-drilled survey replaced by a plan | 01, 04, 07 | regression | 04: Michael found the completion packet on the NMOCD site (filed 2025-11-18) with a directional survey landing near 10,300 ft, which is the blue line. 07: the bench tag moved BS2_C -> BS3_C with the swap (anduin, synced before the re-issue, still has BS2_C); the real well sits on the DSU's BS2_C landing, about 1,070 ft above the BS3_C stick it takes out |
| Wrong-well survey removed, back to the plan | 06 | correction | the 11-19 survey of 3001555311 (558H) is the survey of its pad sibling 3001555310 (556H) station for station, attached 2026-09-20; today's plan puts 558H in its own slot about 1,345 ft east, along the stick |
| Plan replaced by a different plan | 08 | unknown | 881 ft deeper; the bench tag moved BS2_S -> BS3_C |
| No survey before, plan added | 09, 10 | new data | "not planned" in the 11-20 copy meant no survey (the loader writes FALSE when a well has none). 09: tag moved BS1_S -> AVA_2. 10: the plan lands at 13,084 ft on a well tagged BS2_C with an Enverus TVD of 10,460 ft |
| Same plan before and after | 02, 03, 05 | none | the long-standing planned-survey gap; 05's tag still moved BS3_S -> BS2_S |

Enverus TVD is not an independent witness: on cards 03, 04, 05 and 08 it equals the plan depth.

The 896 producing New Mexico horizontals whose flag went from not planned to planned split by what the 11-19/20 copy held:
a survey flagged not planned 113; a header TVD but no survey in the copy 223; neither 560. So the first case is at most 113
producing wells, and card 06 shows some of those are corrections.

## Trace: Novi's share, not the loader (2026-11-23, read-only)

Queried `NOVI_DATA_ACCESS.NOVI_WELLS` directly for four card wells (3002549572, 3001555099, 3002549844, 3001545589).

| Check | Reading |
|---|---|
| Wellbores per well in the share | one each (`US:API10:<api>:0`, source file `US_Horizontals`): no second wellbore to choose from |
| Surveys per wellbore | one: station sequences run 1..n with no repeats |
| Station rows in the share against `raw_novi` | same count, same deepest TVD and MD on all four (for example 3002549572: 257 stations, 12,021 ft) |
| Flag and total depth in the share's `WELLBORE` view | `PLANNED` on all four, TVD at total depth equal to the plan-like survey |
| Stamps | every station row, the trajectory and the wellbore row carry `UPDATED_AT` 2026-11-20 (Novi's build); station `CREATED_AT` is older, so the rows were rewritten in place |
| Size of that build (New Mexico) | 1,504,957 station rows on 7,171 wellbores updated 2026-11-20 |
| Other survey source in the share | none: `WELLBORE_TRAJECTORY` is the same line as a geometry, same stamp |

The loader copies what the share serves. The share itself now serves a plan-like survey and the `PLANNED` flag for these wells.
In Lea and Eddy the share flags 13,890 of 26,283 surveyed horizontals as planned (53 %).

## Ripple into bench tags (2026-11-23, read-only)

The nightly tag rule gives a planned-survey well no depth evidence. anduin's well headers were last synced 2026-11-21 05:00
UTC, before the re-issue was loaded, so anduin against the warehouse today measures what moved since:

| Measure (anduin wells, 70,567) | Reading |
|---|---|
| Bench tag differs from the warehouse | 234 wells (New Mexico 204, Texas 30); 140 have first production |
| Of those, planned-survey today | 179; 170 of them were not planned in the 11-20 copy |
| Human tag calls (844 override wells) | 844 of 844 already match: the 19 calls of 2026-11-20 are in anduin |

The anduin header sync was NOT run on 2026-11-23: it would have copied these 234 moves into anduin.
