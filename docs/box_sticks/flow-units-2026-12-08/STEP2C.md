# Flow-unit screen, step 2c: rule `flow_unit_3` scored against its bars

Read-only. Nothing stored. Same pull as the earlier steps (2026-12-08). Bars: `BARS3.md`, committed before scoring
(683d33f). Outputs: `flow_unit_3/`. Oil EUR = stored 50-yr technical EUR of the record runs (Delaware run 36,
Midland run 38).

Reproduce: `python -m scripts.box_sticks_flow_screen --rule flow_unit_3 --cards 12 --card-seed 20261209
--exclude-cards docs/box_sticks/flow-units-2026-12-08/flow_unit_2/cards/cards.csv --out
docs/box_sticks/flow-units-2026-12-08/flow_unit_3 --cache runs/flow_units/cache --runs <the seven deal run dirs>
--unit 12997 --box-pad 11341`.

## 1. Result

| Bar | Result | Pass |
|---|---|---|
| H1 David / Goliath flags BS2_C and WCXY whole | 6 of 6 and 6 of 6 | yes |
| H2 nothing flagged in BS2_S, BS3_C, BS3_S, WCA_1 | 0 in each | yes |
| H3 kept BOX rows flagged, seven deal runs, <= 10 % | 2 of 33 (6 %) | yes |
| H4 reviewer-off rows flagged (reported) | 10 of 106; of the 43 with a recorded reviewer call, 3 | - |
| H5 flagged laterals 1 % to 8 % per basin | Delaware 5.8 % (3,118 of 53,782), Midland 4.3 % (1,560 of 36,524) | yes |
| H6 no window left over | 0 DSUs | yes |
| H7 only inventory sticks, U-turns whole, no producer | 0 violations | yes |
| H8 re-run identical | identical | yes |
| H9 no DSU loses all inventory | 0 | yes |
| H10 alternates only inside the flagged window; David / Goliath WCXY names none | true and true (355 alternates named, 349 would also clear) | yes |
| H11 12 NEW cards, >= 10 agree or swap | cards drawn, NOT YET SCORED (Michael) | open |
| H12 outlier exposure (reported) | 83 of 1,142 flagged rows (7 %) on a cap more than 2.0 per section above the second-highest DSU; read at the second-highest the rule would flag 7,111 sticks | - |
| H13 the 12 scored cards | 10 agreed cards: identical flagged rows. Card 11: no flag. Card 7: WCXY flagged and WCA_1 kept, BUT BS3_S is flagged on the next pass | **no** |

H1 to H5 and H13 confirm changes taken from those same cards; the test is H11.

Size: 4,237 of 78,667 inventory sticks flagged (5.4 %) in 973 of 7,923 DSUs, 1,142 bench rows. Flagged oil 2,098
MMbbl of 33,827 MMbbl (6.2 %); 3,903 of the flagged sticks carry a forecast. Against `flow_unit_2` (4,808 sticks):
4,042 in both, 766 dropped, 195 new.

## 2. H13: card 7 (Delaware DSU 15020) is still not Michael's answer

His verdict: "4 WCB_2, 3 WCC. 0 WCXY, 6 WCA_1". The rule now, in order (`flow_unit_3/rescore_card07/`):

| Step | Window | Laterals | Per section | Cap | Over | Row flagged | Why |
|---|---|---|---|---|---|---|---|
| 1 | BS3_S + WCA_1 + WCXY | 17 | 17.4 | 12.7 | 4.6 | WCXY | the stated order (alternate BS3_S) |
| 2 | WCB_2 + WCC | 12 | 12.5 | 7.9 | 4.5 | WCB_2 | pooled target, least standoff (alternate WCC) |
| 3 | BS3_S + WCA_1 | 11 | 11.8 | 7.1 | 4.4 | BS3_S | 7 drilled BS3_S wells within 5 mi |
| 4 | WCA_1 + WCA_2 | 13 | 13.3 | 10.9 | 2.4 | WCA_2 | fewest drilled wells in the window |

Step 1 is now his call. Steps 3 and 4 are new: with WCA_1 kept, the BS3_S + WCA_1 and WCA_1 + WCA_2 windows are
still over their caps, and the rule keeps going. He kept BS3_S; he did not rule on WCA_2. Step 2 is the known
thinning miss. This DSU plans 49 stick laterals; the rule and the reviewer agree it is over, not on how to bring it down.

## 3. What the three changes did

- **Precedent over 350 ft:** card 11 clears, as intended. Midland share of laterals flagged 5.2 % -> 4.3 %.
- **WCXY yields:** 54 rows flagged by the stated order (31 with BS3_S in the window, 30 of them naming BS3_S as the
  either/or; 23 against WCA_1 alone). WCXY's flagged share of its own inventory rose from 11 % to 21 % (207 of 971
  sticks, 178 MMbbl): it is now the bench that pays in the BS3_S / WCXY / WCA_1 stack.
- **Either/or restated:** every named alternate is a stick row in the flagged window.

Share of each bench's inventory flagged: Midland DEAN 23 %, WCC 7 %, WCB_2 6 %, JM 6 %; Delaware WCXY 21 %, WCC 13 %,
WCB_1 11 %, WCB_2 9 %, AVA_2 9 %, BS2_C 7 %, WCA_2 7 %. Table `flow_unit_3/screen_by_bench.csv`.

Kept BOX rows flagged (H3), unchanged: EOG 304711 BS1_S (5 sticks), Oxy 155796 WCB_2 (2).

600 ft second look (reported): 10,046 laterals alone; 5,946 more after the 300 ft rule.

## 4. Cards for Michael (H11)

`flow_unit_3/cards/`, index `cards.csv` with an empty `verdict` column. Twelve flagged DSUs, seed 20261209, none of
the first twelve and none hosting a deal-run unit: 8 Delaware, 4 Midland. Same layout as the redrawn first set
(neighbourhood map, lettered comparison DSUs, API10 per bench, BOX EUR per 1,000 ft per bench). Verdict per flagged
row: `AGREE`, `SWAP <bench>`, `KEEP ALL`, or `OTHER: <what you would do>`.

Card 6 (Delaware DSU 13491) is worth a look for the WCXY order: WCXY yields there although BOX forecasts it the
strongest of the three (75.4 against 66.6 BS3_S and 54.5 WCA_1 Mbbl per 1,000 ft).

## 5. Decisions for Michael at this gate

1. Score the 12 new cards.
2. Card 7 re-drawn under this rule (`flow_unit_3/rescore_card07/cards/card_01_delaware_15020.png`): is flagging
   BS3_S after WCXY wrong, or acceptable in a DSU this dense? And WCA_2?
3. Step 3 (storing the flag) stays unstarted until H11 is scored and H13 is settled.
