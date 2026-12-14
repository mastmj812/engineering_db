# Delaware WCD review queue (2026-12-14)

Michael, 2026-12-14: WCD should mean the Pennsylvanian shale just below the Wolfcamp (the Midland Wolfcamp D / Cline).
In the Delaware most WCD tags do not sit there. This queue puts every judged Delaware WCD-tagged producer in front of
him, plus the deep Pennsylvanian-string wells that are tagged OTHER today. Nothing here changes a tag.

`review_queue_delaware_wcd.csv` (173 wells; loaded in anduin as batch `delaware-wcd-2026-12-14`):

| Class | Wells | Proposal |
|---|---|---|
| WCD -> WCC | 54 | 30 sit within 150 ft of a local WCC band; 24 by depth below local WCA |
| WCD stays WCD | 51 | 1,000 ft or more below local WCA, or more than 150 ft below the deepest local band |
| WCD -> WCB_2 | 18 | 11 local band, 7 by depth below WCA |
| WCD -> WCB_1 | 9 | 1 local band, 8 by depth below WCA |
| WCD -> WCA_1 / WCA_2 | 5 | local band |
| WCD, no proposal | 22 | no local band within 150 ft and no usable WCA reference, or shallower than the WCB_1 cut |
| OTHER (Pennsylvanian string) -> WCD | 14 | 13 at 1,000 ft or more below local WCA; plus SANDRA JEAN 23 FEDERAL COM #805H, his reference well |

How a proposal is made (a starting point for the reviewer, not a rule):

1. Local band: benches with 3 or more judged witness wells within 2 mi (WCD and OTHER wells never form a band). If the
   nearest band median is within 150 ft of the well, that bench is proposed.
2. Otherwise, deep: 1,000 ft or more below the local Wolfcamp A median (3 mi, 3 or more wells) keeps WCD.
3. Otherwise, depth below local Wolfcamp A against basin medians (WCB_1 271 ft, WCB_2 526 ft, WCC 846 ft; cut-offs at
   136 / 399 / 686 ft). Below 136 ft no bench is proposed.

Not in the queue: 27 Delaware WCD-tagged wells set aside by the usual rules (planned survey, or a round-100 header depth
with no survey). `build_delaware_wcd_queue.py.txt` is the one-off script that wrote the file, kept for the record.

## Delaware WCC / WCB_2, round two (same day)

`review_queue_delaware_wcc_wcb2_round2.csv` (66 wells; loaded in anduin as batch `wcc-wcb2-round2-2026-12-14`): every
Delaware WCC / WCB_2 flag of a live run after the day's loads that has no human call yet. Michael asked for the wells
held back on 2026-12-11; 220 tag moves since then changed the flags, so the batch is today's list, split by class:

| Class | Wells |
|---|---|
| WCC -> WCB_2, passes the pre-check | 27 |
| WCC -> WCB_2, held back | 24 |
| WCB_2 -> WCC, held back | 11 |
| WCB_2 -> WCC, passes the pre-check | 4 |

Of the 42 held back on 2026-12-11, 26 are among the 35 held back here, 4 now pass, 3 have since been called and 9 are
no longer flagged. Left out: 16 flagged wells that already carry a human call (11 of them Michael's own REJECT on a
WCB_2 -> WCC proposal from 2026-12-11, which the screen keeps raising).

## Delaware WCC -> WCB_2, round three (same day, spot check of the accepted class)

`review_queue_delaware_wcc_wcb2_round3.csv` (17 wells; loaded in anduin as batch `wcc-wcb2-round3-2026-12-14`): the
uncalled Delaware WCC -> WCB_2 flags of a live run after the two class-accepted sets (29 + 22 wells, not carded) were
loaded. 10 pass the pre-check (Eddy 6, Reeves 3, Culberson 1), 7 are held back (Eddy 3, Reeves 3, Culberson 1).

Michael chose to card these instead of seeding them by class: the uncarded class rows now act as WCB_2 witnesses, so
this is the first pass whose evidence partly rests on wells nobody looked at. 12 of the 17 have at least one uncarded
class row among the neighbours shown on the card (29 in all, of 40 neighbours per card). WCB_2 -> WCC flags are no
longer queued (rejected class).

## Delaware WCC -> WCB_2, round four (same day)

`review_queue_delaware_wcc_wcb2_round4.csv` (10 wells; loaded in anduin as batch `wcc-wcb2-round4-2026-12-14`): the
uncalled Delaware WCC -> WCB_2 flags of a live run after round three's 17 calls were loaded. 6 pass the pre-check
(Culberson 3, Reeves 2, Eddy 1), 4 are held back (Eddy 2, Reeves 2). Same pads as round three (HH SO, BATTLESHIP 80,
ROULETTE, CHUTE BUSTER).

Carded, not seeded by class: 7 of the 10 sit 95 to 118 ft from the local WCB_2 band median, against the 120 ft limit,
so these are the edge of the band. 6 of the 10 have at least one uncarded class row among the neighbours on the card.
Wells raised per screen pass in this class: 54, 51, 29, 22, 17, 10.

## Delaware WCC -> WCB_2, round five (same day)

`review_queue_delaware_wcc_wcb2_round5.csv` (3 wells; loaded in anduin as batch `wcc-wcb2-round5-2026-12-14`): the
uncalled Delaware WCC -> WCB_2 flags of a live run after round four's 10 calls were loaded. WAR ADMIRAL 18 FEE 1H
(Culberson) and JACK FEDERAL #001H (Eddy) pass the pre-check; BIG KAHUNA 8H (Reeves) is held back. All three carry
Enverus `WOLFCAMP C` with Novi's generic `WOLFCAMP B`.

Wells raised per screen pass in this class: 54, 51, 29, 22, 17, 10, 3.

## Where the overridden WCC tags came from (asked 2026-12-14)

Of the 209 Delaware wells moved off WCC by a human call through round four (204 to WCB_2): 179 carry Enverus
`WOLFCAMP C` only, 23 Novi `WOLFCAMP C` only, 4 both, 3 neither. On 167 of them Novi says the generic `WOLFCAMP B`,
which sql/16 treats as coarse and defers to Enverus. Novi's `WOLFCAMP C` is small (261 Delaware wells of all types
against 2,347 for Enverus) and Enverus agrees with it on only 41.

The Enverus tag is not wrong as a whole: 711 unreviewed Enverus-C wells with a local WCA depth sit a median 844 ft
below it (middle half 745 to 944 ft), against 536 ft (450 to 675 ft) for WCB_2-tagged wells. The overrides are the
shallow tail of that population.

## OTHER at a tagged depth, round two, plus the last WCC -> WCB_2 well (same day)

`review_queue_other_round2.csv` (6 wells; loaded in anduin as batch `other-round2-2026-12-14`), from a live run after
round five's calls were loaded:

- items 1-5: the wells tagged OTHER that sit in a local bench band and pass the pre-check (3 Delaware, 2 Midland).
  Two carry Novi `PENNSYLVANIAN`, one Novi `CLINE` (Midland, proposed WCD), one `WOLFCAMP`, one
  `WOLFCAMP C AND ABOVE`. The 10 held back by the pre-check are not in the batch.
- item 6: ALPHA STATE 7H (Reeves), the one uncalled Delaware WCC -> WCB_2 flag left, held back, 110 ft from the band.

Delaware WCC -> WCB_2 wells raised per screen pass: 54, 51, 29, 22, 17, 10, 3, 1.

## Delaware WCC -> WCB_2, round six (same day)

`review_queue_delaware_wcc_wcb2_round6.csv` (2 wells; loaded in anduin as batch `wcc-wcb2-round6-2026-12-14`): the
uncalled Delaware WCC -> WCB_2 flags of a live run after the `other-round2` calls were loaded. EL JEFE 4H passes the
pre-check (3 witnesses); ALPHA STATE 4H is held back (9 witnesses). Both Reeves, both 80 ft from the WCB_2 band median.
