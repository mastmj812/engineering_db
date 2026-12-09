# Flow-unit screen, step 2b: rule `flow_unit_2` scored against its bars

Read-only. Nothing stored. Same pull as steps 1 and 2 (2026-12-08). Bars: `BARS2.md`, committed before scoring
(38459e4). Outputs: `flow_unit_2/`. Oil EUR = stored 50-yr technical EUR of the record runs (Delaware run 36,
Midland run 38).

Reproduce: `python -m scripts.box_sticks_flow_screen --rule flow_unit_2 --cards 12 --out
docs/box_sticks/flow-units-2026-12-08/flow_unit_2 --cache runs/flow_units/cache --runs <the seven deal run dirs>
--unit 12997 --box-pad 11341`.

## 1. Result

| Bar | Result | Pass |
|---|---|---|
| G1 David / Goliath flags BS2_C and WCXY whole | 6 of 6 and 6 of 6 | yes |
| G2 nothing flagged in BS2_S, BS3_C, BS3_S, WCA_1 | 0 in each | yes |
| G3 kept BOX rows flagged, seven deal runs, <= 10 % | 2 of 33 (6 %) | yes |
| G4 reviewer-off rows flagged (reported) | 10 of 106; of the 43 with a recorded reviewer call, 3 | - |
| G5 flagged laterals 1 % to 8 % per basin | Delaware 6.3 % (3,408 of 53,782), Midland 5.2 % (1,887 of 36,524) | yes |
| G6 no window left over | 0 DSUs | yes |
| G7 only inventory sticks, U-turns whole, no producer | 0 violations | yes |
| G8 re-run identical | identical | yes |
| G9 no DSU loses all inventory | 0 | yes |
| G10 David / Goliath WCXY flag names BS3_S as alternate | no alternate named | **no** |
| G11 12 cards outside the deal runs, >= 10 agree | cards drawn, NOT YET SCORED (Michael) | open |
| G12 outlier exposure (reported) | 94 of 1,292 flagged rows (7 %) sit on a cap more than 2.0 per section above the second-highest DSU; median gap 0.5 | - |

G1 to G5 confirm a choice made on the same deal runs; they are not a test (`BARS2.md`). The test is G11.

Size: 4,808 of 78,667 inventory sticks flagged (6.1 %) in 1,070 of 7,923 DSUs, 1,292 bench rows. Flagged oil 2,321
MMbbl of 33,827 MMbbl (6.9 %); 4,419 of the flagged sticks carry a forecast. Two DSUs had a window with no precedent.
Against the `flow_unit_1` list (11,098 sticks): 3,972 in both, 7,126 dropped, 836 new.

## 2. G10: why it fails, and what it shows

At David / Goliath the window that is over is **WCA_1 + WCXY** (13 laterals, 13.6 per section against a cap of 9.7,
3.7 laterals over). BS3_S sits 75 ft above the WCXY row and is not in that window. Flagging BS3_S instead would
leave the 13 laterals in place, so it is not a valid swap and the rule is right not to offer it. The bar was written
on the wrong picture: WCXY goes there because it is stacked 160 ft above a 7-well WCA_1 row, not because of BS3_S.
The second window (BS2_C + BS2_S, 12.7 against 9.6, 2.9 over) takes BS2_C on 21 drilled wells nearby.

Either/or across both basins: 361 of the 1,292 flags name an alternate row; for 356 of them flagging the alternate
instead also clears the window.

| Basin | Flagged row | Alternate | Flags |
|---|---|---|---|
| Delaware | WCB_2 | WCB_1 | 111 |
| Delaware | WCC | WCB_2 | 95 |
| Delaware | WCB_1 | WCB_2 | 69 |
| Delaware | WCB_2 | WCC | 32 |
| Delaware | WCXY | BS3_S | 17 |
| Delaware | BS3_S | WCXY | 4 |
| Delaware | three-row cases | | 6 |
| Midland | WCC | WCB_2 | 18 |
| Midland | WCB_2 | WCC | 9 |

## 3. Where the flags fall

Share of each bench's inventory sticks flagged: Midland DEAN 24 %, JM 8 %, WCB_2 8 %, WCC 7 %, WCA_1 5 %; Delaware
WCC 13 %, WCB_1 12 %, WCXY 11 %, WCB_2 10 %, BS2_C 9 %, WCA_2 9 %, AVA_2 9 %, WCA_1 8 %. Full table
`flow_unit_2/screen_by_bench.csv`.

Kept BOX rows flagged (G3): EOG 304711 BS1_S (5 sticks), Oxy 155796 WCB_2 (2). Both were kept by default, with no
recorded reviewer call.

## 4. An error in the bars: one substitute pair was missed

`BARS2.md` states a criterion and then lists the targets it gives. The list missed a pair that meets the criterion:
**BS3_S / WCA_1** (median TVD gap 223 ft, density in 226 and 487 DSUs, both in 61 = 27 % of the smaller). The rule
was scored on the list as written. With that pair added, BS3_S + WCXY + WCA_1 chain into one target:

| Targets | Sticks flagged | Against the scored list | David / Goliath | Kept rows flagged |
|---|---|---|---|---|
| as scored (BARS2 list) | 4,808 | - | BS2_C, WCXY | 2 of 33 |
| + BS3_S / WCA_1 (the criterion as written) | 4,798 | 387 out, 377 in | BS2_C, WCXY (WCXY names WCA_1 as alternate, which clears) | 2 of 33 |
| no pooling at all | 4,982 | 941 out, 1,115 in | BS2_C, WCXY | 2 of 33 |

The size barely moves; which row carries the flag moves on about 8 % of the list. Card 7 (Delaware DSU 15020) shows
the stake: a BS3_S + WCXY + WCA_1 window 6.4 laterals over. As scored, the pooled BS3_S + WCXY pair outranks WCA_1
on drilled wells and the WCA_1 row is flagged; with the missed pair added (or with no pooling) BS3_S is flagged.
Whether WCA_1 belongs in the BS3_S / WCXY target is a geological call, not a statistical one.

## 5. Second look at 600 ft, and the outlier report

600 ft window with the same rule: 10,083 laterals alone; 5,700 more after the 300 ft rule. Reported only.
Read at the second-highest DSU instead of the maximum (the G12 alternative), the rule would flag 7,775 sticks (9.9 %).

## 6. Cards for Michael (G11)

`flow_unit_2/cards/`, index `cards.csv` with an empty `verdict` column. Twelve flagged DSUs that host no unit of the
seven deal runs, seed 20261208: 8 Delaware, 4 Midland, 7 with an alternate. Left panel = the BOX DSU (circles =
inventory sticks, x = flagged, squares = producers). Other panels = the three DSUs within 10 mi with the highest
drilled density in the flagged window's benches (the first one sets the cap when it is within the cap radius);
wells of other benches are faded. The caption states the window, its density, the cap and the alternate.

## 7. Decisions for Michael at this gate

1. Score the 12 cards (agree / disagree per card; agreeing with the alternate counts as agree).
2. BS3_S / WCA_1: in the BS3_S / WCXY target or not (section 4).
3. G10 as written fails. The proposed reading: an alternate is named only when the swap would act on the same
   window. If accepted, G10 is restated, not waived.
4. Step 3 (storing the flag) stays unstarted until G11 is scored.

## 8. G11 scored (Michael, 2026-12-09)

Verdicts in `flow_unit_2/cards/cards.csv`: **10 agree, 1 disagree (card 7), 1 discuss (card 11)**. Bar >= 10 of 12:
**met, with no margin** ("discuss" is not counted as agree).

- **Card 7 (Delaware DSU 15020), disagree: "4 WCB_2, 3 WCC. 0 WCXY, 6 WCA_1".** Two separate findings.
  1. BS3_S + WCA_1 + WCXY window: the rule flagged WCA_1 (the pooled BS3_S + WCXY pair outranked it on drilled
     wells). Michael drops WCXY and keeps WCA_1 and BS3_S, the same call as David / Goliath. Neither variant in
     section 4 produces it (both flag BS3_S). Pooling BS3_S / WCXY must not let the pair outrank WCA_1.
  2. WCB_2 + WCC window: the rule flagged the WCB_2 row whole. Michael thins both rows (4 + 3) instead. Thinning
     changes `spacing_ft`, so it needs a forecast re-run: outside what a whole-row flag can express, deferred by his
     standing instruction.
- **Card 11 (Midland DSU 20919, MS flagged in JM + MS): discuss.** Open.
- Michael's working method on the either/or cards (card 2): pick the stronger-performing bench of a substitute
  target from offset production. The rule picks by depth standoff. Not changed here.

## 9. Card 11 is a false flag: the 300 ft edge when the precedent is read (2026-12-09)

Michael's question: BOX looks supported by offsets A, B, C, yet reads 8.5 per section against 4.5 to 5.3. Not a U-turn
effect (each leg counts as one lateral; BOX has 4 MS + 4 JM legs at ~1,250 ft, 8 laterals over 4,988 ft developed).

BOX lands MS at 7,980 ft and JM at 8,264 ft: 284 ft apart, so both rows fall in one 300 ft window. The offsets drilled
the same two rows 270 to 340 ft apart, so their 300 ft window catches one row plus part of the other:

| DSU | MS + JM wells | Read by the rule | All MS + JM wells, same arithmetic |
|---|---|---|---|
| BOX 20919 | 8 | 8.5 | 8.5 |
| A 20695 | 8 | 5.3 | 8.3 |
| B 20692 | 7 | 4.8 | 7.2 |
| C 20696 | 7 | 4.5 | 6.9 |

Diagnostic (not a rule): keep the 300 ft window on the BOX plan, read the drilled precedent over a taller window.

| Precedent window | Sticks flagged | Dropped from the scored list | New |
|---|---|---|---|
| 300 ft (as scored) | 4,808 | - | - |
| 350 ft | 4,202 | 643 | 37 |
| 400 ft | 3,910 | 967 | 69 |

Card 11 clears at 350 ft; the other eleven cards and both David / Goliath rows stay flagged at 350 and 400 ft.
Midland JM is the bench that moves most (71 sticks at 350 ft, 120 at 400 ft).
