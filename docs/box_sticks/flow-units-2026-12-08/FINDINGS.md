# BOX sticks, flow units step 1: adjacent-bench density, drilled vs BOX

Read-only. Nothing stored, no stick or forecast changed. Pull 2026-12-08: 61,104 producing horizontals, 16,585 Novi
2026Q3 DSU polygons (9,358 hold a lateral), record BOX stick sets 24 (Delaware) + 25 (Midland) = 79,275 sticks, of
which 78,667 count as inventory (90,324 laterals; a U-turn is two). Every record stick appears once.

Reproduce: `python -m scripts.box_sticks_flow_units --out docs/box_sticks/flow-units-2026-12-08 --cache runs/flow_units/cache
--proposal <main checkout>/runs/summit-tumblerop-delaware-2026-12-03/proposal.json --unit 12997 --box-pad 11341`

## How density is measured (`box/sticks/flow_units.py`)

- Every lateral is projected onto its DSU's cross-section. Density = laterals per 5,280 ft of DEVELOPED width
  (span of the slots plus one slot gap), so a half-developed DSU still reads what its operator drilled.
  Needs 3 slots and half a section of developed width. 1.0 % of laterals lie more than 30 deg off their DSU's
  bearing and are left out.
- "Drilled" = producers to date, planned-survey wells excluded. "BOX" = inventory sticks plus all producers already
  in the DSU (what the ground carries once the inventory is drilled).
- Local precedent for a DSU = combined density drilled in DSUs within 5 mi (10 mi, then basin, when fewer than 5):
  the highest, and the P90.
- Not counted: permits, DUCs, wells with first production but no line geometry.

## 1. Diagnosis confirmed

The generator spaces each bench from same-bench well gaps only (sigma 3 mi), places a bench wherever its extent
covers the DSU, and never tests one bench's sticks against another's. Each bench is defensible alone. The stack is
not checked.

## 2. Which benches depend on each other

Ratio = P90 of the combined density drilled, over the sum of each bench's own P90. 1.0 = full credit to both;
0.5 = one flow unit. "Both" = DSUs where both benches show a density.

| Basin | Pair | TVD apart ft | A P90 | B P90 | Combined P90 | Ratio | DSUs A / B / both | BOX combined P50 / P90 | BOX DSUs |
|---|---|---|---|---|---|---|---|---|---|
| Delaware | BS2_C + BS2_S | 445 | 6.0 | 9.3 | 10.7 | 0.70 | 47 / 249 / 31 | 9.9 / 14.0 | 377 |
| Delaware | BS3_C + BS3_S | 508 | 6.3 | 5.7 | 7.1 | 0.59 | 149 / 208 / 15 | 8.2 / 10.0 | 1,079 |
| Delaware | BS3_S + WCXY | 164 | 5.8 | 7.2 | 8.1 | 0.63 | 65 / 148 / 18 | 7.9 / 10.2 | 218 |
| Delaware | BS3_S + WCA_1 | 223 | 5.3 | 6.7 | 7.8 | 0.64 | 226 / 487 / 61 | 8.2 / 10.3 | 760 |
| Delaware | WCXY + WCA_1 | 126 | 7.4 | 6.9 | 9.4 | 0.66 | 193 / 288 / 88 | 8.4 / 11.8 | 261 |
| Delaware | WCA_1 + WCA_2 | 132 | 6.8 | 6.9 | 9.5 | 0.69 | 508 / 420 / 178 | 9.7 / 12.8 | 363 |
| Delaware | WCA_2 + WCB_1 | 186 | 6.6 | 6.0 | 8.0 | 0.63 | 400 / 168 / 63 | 8.8 / 11.0 | 667 |
| Delaware | WCB_1 + WCB_2 | 284 | 6.0 | 5.8 | 7.5 | 0.64 | 165 / 93 / 18 | 8.6 / 10.8 | 969 |
| Delaware | WCB_2 + WCC | 188 | 6.3 | 7.8 | 8.7 | 0.62 | 45 / 75 / 13 | 8.8 / 11.6 | 419 |
| Delaware | BS1_S + BS2_S | 795 | 5.9 | 8.0 | 10.6 | 0.76 | 119 / 457 / 84 | 8.9 / 12.2 | 858 |
| Midland | LSSH + WCA_1 | 415 | 9.3 | 8.2 | 14.6 | 0.83 | 655 / 806 / 409 | 10.9 / 14.4 | 967 |
| Midland | WCA_1 + WCB_1 | 255 | 8.0 | 7.7 | 12.8 | 0.82 | 801 / 795 / 436 | 9.7 / 13.0 | 1,116 |
| Midland | MS + JM | 336 | 6.1 | 6.5 | 10.0 | 0.79 | 202 / 233 / 102 | 8.8 / 11.6 | 721 |
| Midland | JM + LSSH | 348 | 6.5 | 9.4 | 12.5 | 0.78 | 246 / 540 / 181 | 10.7 / 13.5 | 716 |
| Midland | LSSH + DEAN | 227 | 9.1 | 6.1 | 11.4 | 0.75 | 360 / 106 / 70 | 9.2 / 12.2 | 710 |
| Midland | DEAN + WCA_1 | 184 | 6.1 | 8.2 | 10.5 | 0.74 | 102 / 381 / 63 | 8.8 / 11.6 | 612 |
| Midland | WCB_1 + WCB_2 | 250 | 7.1 | 6.5 | 9.6 | 0.71 | 470 / 309 / 145 | 9.2 / 11.8 | 515 |
| Midland | WCB_2 + WCC | 274 | 6.4 | 5.9 | 6.9 | 0.57 | 124 / 46 / 8 | 8.8 / 11.1 | 178 |

Full table: `pair_summary.csv` (every pair one or two steps apart); by county: `pair_by_county.csv`.

Readings:

- **No Delaware pair earns full credit.** Every ratio is 0.59 to 0.76. Where operators did drill both benches in one
  DSU, the combined density is 8 to 10 laterals per section for almost every pair, i.e. each bench at roughly half
  its stand-alone density (a 4 + 4 wine rack, not 6 + 6).
- **Operators rarely drill both.** Share of developed DSUs carrying both: BS3_C + BS3_S 4 %, WCB_1 + WCB_2 8 %,
  BS3_S + WCXY 9 %, BS2_C + BS2_S 12 %, WCXY + WCA_1 22 %. BOX carries both in 218 to 1,079 DSUs per pair.
- **Midland is different in the core stack.** MS / JM / LSSH / WCA_1 / WCB_1 run 0.78 to 0.83 and both benches are
  drilled together in about 38 % of developed DSUs (LSSH + WCA_1 409 DSUs, WCA_1 + WCB_1 436). The dependent Midland
  pairs are WCB_1 + WCB_2 (0.71), DEAN with its neighbours (0.67 to 0.75) and WCB_2 + WCC (0.57).
- **The ratio is not a pure interference measure.** It also falls when one bench is simply drilled first; "to date"
  includes DSUs whose second bench is still to come. It is a precedent measure, which is what the screen needs.
- **A bench-pair rule alone misfires.** Pairs 800 to 1,100 ft apart (BS2_S + BS3_S, BS2_C + BS3_C) also read 0.70
  because few DSUs hold both yet. A pair cap needs a vertical limit, or the TVD-window measure below should carry
  the rule.

## 3. Without bench names: the densest TVD window

Laterals per section inside the densest window of each DSU.

| Basin | Window ft | Drilled P50 / P90 | BOX P50 / P90 | BOX DSUs measured | Over local max: DSUs / laterals | Over local P90: DSUs / laterals |
|---|---|---|---|---|---|---|
| Delaware | 150 | 5.1 / 7.8 | 6.0 / 9.7 | 3,061 | 392 / 688 | 921 / 1,821 |
| Delaware | 300 | 5.9 / 9.5 | 8.4 / 12.2 | 3,238 | 414 / 882 | 1,244 / 2,732 |
| Delaware | 450 | 6.5 / 10.8 | 9.5 / 14.3 | 3,409 | 520 / 1,133 | 1,468 / 3,724 |
| Delaware | 600 | 6.9 / 11.5 | 10.9 / 16.4 | 3,536 | 726 / 1,686 | 1,800 / 5,376 |
| Midland | 150 | 5.9 / 8.0 | 6.7 / 9.6 | 2,251 | 265 / 536 | 539 / 1,121 |
| Midland | 300 | 6.8 / 11.1 | 8.8 / 12.6 | 2,399 | 303 / 693 | 735 / 1,698 |
| Midland | 450 | 8.0 / 13.5 | 11.1 / 15.2 | 2,565 | 366 / 939 | 837 / 2,190 |
| Midland | 600 | 9.2 / 15.0 | 12.9 / 17.6 | 2,676 | 397 / 1,088 | 1,012 / 3,012 |

- Inside one bench-thick window (150 ft) BOX is close to drilled (Delaware P50 6.0 vs 5.1): the per-bench density is
  about right, as Michael observed.
- The gap opens with window height: at 300 ft the BOX median DSU carries 8.4 laterals per section against 5.9
  drilled in the Delaware (+43 %), 8.8 against 6.8 in the Midland (+29 %). That is the stacking.
- Size of a flag set at 300 ft, both basins: 717 DSUs / about 1,575 laterals over the local MAXIMUM (1.7 % of
  inventory laterals); 1,979 DSUs / about 4,430 laterals over the local P90 (4.9 %). At 600 ft: 3.1 % and 9.3 %.
- It is in both basins. The Midland excess is smaller in share.

## 4. David / Goliath (`12997 TUMBLER`, BOX DSU 11341, Lea)

Unit 5,282 ft wide. narvi holds the 2026-12-03 reviewer plan and no later hand edit, so that plan is the "edited
plan". Laterals in the table include the 3 producers already in the unit. `unit_gunbarrels.png` draws BOX full, the
reviewer plan and the four most developed DSUs within 5 mi on one scale.

| Measure | BOX full (45 sticks) | Reviewer plan (29) | Local precedent, 5 mi: max / P90 (DSUs) |
|---|---|---|---|
| BS2_C + BS2_S, 178 ft apart | 12.7 | 6.3 (BS2_S alone) | 9.6 / 8.5 (11) |
| WCXY + WCA_1, 161 ft apart | 13.6 | 7.8 (WCA_1 alone) | 9.7 / 9.2 (11) |
| BS3_S + WCA_1, 236 ft apart | 11.4 | 11.4 | 10.6 / 8.9 (17) |
| WCA_1 + WCB_1, 301 ft apart | 12.5 | 11.6 | 13.8 / 9.5 (18) |
| WCB_1 + WCB_2, 214 ft apart | 8.5 | 4.3 (WCB_1 alone) | 7.4 / 5.8 (7) |
| Densest 300 ft window | 17.6 (BS3_S + WCXY + WCA_1) | 11.4 (BS3_S + WCA_1) | 13.9 / 10.2 (30) |
| Densest 600 ft window | 21.8 | 15.5 | 19.9 / 13.7 (31) |

- Michael's two examples are the two largest overruns: BS2_C + BS2_S is 2.9 to 4.0 laterals over precedent,
  WCXY + WCA_1 3.7 to 4.2, and the 300 ft window around BS3_S / WCXY / WCA_1 3.6 to 7.1.
- His plan lands inside the local maximum on every measure except BS3_S + WCA_1 (11.4 vs 10.6), and sits above the
  local P90 on the BS3_S / WCA_1 / WCB_1 stack. A P90 cap would take about one more lateral out of his plan; a
  maximum cap would take none.
- Seller (31 wells): one row of 4 in the BS2 interval, 4 in the Third Bone sand, 6 "WCA", 5 "WCB". Sparser than
  the reviewer plan in WCA_1 (6 vs 7) and the same shape.
- Spurious under a pair-only rule: BS1_S + BS2_C (403 ft apart) and BS2_C + BS3_C (1,026 ft apart) read as over
  only because few nearby DSUs hold both.

## 5. What this does not show

- Drilled "to date" understates final density where a DSU is mid-development. The local maximum is robust to that;
  the P90 less so.
- The local maximum can rest on one dense pad or one mis-tagged / mis-depthed well (a 150 ft window reads 14 per
  section within 5 mi of David / Goliath). Not yet examined well by well.
- Stick depths are bench landings; a carried landing depth that is off moves a bench in or out of a window.
- Pairs overlap, so pair excesses must not be summed across pairs. The window counts are the size estimate.
- No forecast was read. Oil volume on the flagged sticks is a step 2 number.

## 6. Decisions for Michael at this gate

1. **Rule basis.** Recommend the tag-blind TVD window as the rule (300 ft first, 600 ft as a second look), with
   bench pairs as the explanation shown to the reviewer. A pair-only rule misfires on benches far apart.
2. **Cap statistic.** Local maximum (lenient: 1.7 % of inventory laterals at 300 ft, would not touch the reviewer
   plan) or local P90 (4.9 %, takes one more lateral at David / Goliath). Recommend the maximum after an outlier
   check, e.g. the second-highest DSU.
3. **Which sticks give way.** Recommend whole rows by weakest local precedent (fewest drilled wells of that bench
   within 5 mi), as in the David / Goliath edit where BS2_C and WCXY went whole. That changes no remaining stick's
   spacing, so no forecast re-run. Thinning both benches re-spaces rows and is the deferred case.
4. **Midland core stack** (MS / JM / LSSH / WCA_1 / WCB_1): the same window rule applies and flags less there. No
   separate rule proposed.
