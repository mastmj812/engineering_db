# BOX D&C capex: first pass from public data

Built 2026-12-15T13:15-06:00 by `python -m scripts.box_capex_study`. Offline study, read-only. Nothing is stored in the warehouse or shown in an app.
This is a cost ASSUMPTION for review. No AFE of ours is in it yet.

## The equation (per well, 2026 cost level)

| Term | Delaware | Midland | Source |
|---|---|---|---|
| Drilling, fixed | $0.67 MM | $0.57 MM | public lateral-length sensitivities (weak; see below) |
| Drilling, per ft of target TVD | $233/ft | $200/ft | NM pooling AFEs, within-operator |
| Drilling, per ft of drilled lateral | $69/ft | $60/ft | level from operator $/ft; D share from AFEs |
| Completion, per ft of completed lateral | $383/ft | $329/ft | level from operator $/ft; C share from AFEs |
| Drilling, U-turn adder per well | $0.30 MM | $0.30 MM | PLACEHOLDER (your call, 2026-12-01); no U-turn cost data |
| Facilities | $1.00 MM flat | $1.00 MM flat | flat assumption (your call, 2026-12-01) |

`D = fixed + a x TVD + b x drilled lateral`; `C = c x completed lateral`; `D&C = D + C`; `DC&F = D&C + 1.00`.
The Midland column is the Delaware column times 0.857 (one basin factor on all of D&C); the U-turn adder is not scaled.
A U-turn pays for its turn arc as drilled footage (not completed footage) plus the adder.


Reference wells the public level is tied to:
- Delaware: 10,900 ft lateral at 10,439 ft TVD (inventory median) = $738/ft D&C, the median of the latest verified figure from each of Permian Resources, EOG, APA and Matador.
- Midland: 12,000 ft lateral at 8,639 ft TVD (inventory median) = $580/ft, the median of Diamondback, APA, Ovintiv and HighPeak.

## Result on the inventory sticks

P10 / P50 / P90 here are the 10th / 50th / 90th percentile (P10 low), not SPE.

| Basin | Sticks | D&C $MM | D&C $/completed ft | DC&F $/completed ft | Flagged |
|---|---|---|---|---|---|
| delaware | 45,648 | 6.40 / 7.44 / 8.88 | 690 / 788 / 912 | 773 / 890 / 1,043 | 42% |
| midland | 32,957 | 5.11 / 6.12 / 8.10 | 543 / 626 / 728 | 610 / 727 / 859 | 44% |

| Basin | Bench | Sticks | Median TVD ft | Median D&C $MM | D&C $/ft | DC&F $/ft |
|---|---|---|---|---|---|---|
| delaware | AVA_0 | 476 | 9,106 | 6.96 | 813 | 951 |
| delaware | AVA_1 | 1,057 | 9,315 | 7.25 | 745 | 846 |
| delaware | AVA_2 | 1,134 | 9,698 | 7.34 | 753 | 854 |
| delaware | BS1_S | 5,173 | 9,531 | 7.21 | 757 | 858 |
| delaware | BS2_C | 2,657 | 10,131 | 7.40 | 768 | 869 |
| delaware | BS2_S | 3,897 | 9,983 | 7.18 | 774 | 876 |
| delaware | BS3_C | 6,664 | 10,445 | 7.47 | 781 | 883 |
| delaware | BS3_S | 4,620 | 10,473 | 7.41 | 789 | 890 |
| delaware | WCA_1 | 3,456 | 10,576 | 7.45 | 796 | 897 |
| delaware | WCA_2 | 3,176 | 10,659 | 7.48 | 801 | 902 |
| delaware | WCB_1 | 4,590 | 11,187 | 7.65 | 810 | 911 |
| delaware | WCB_2 | 5,131 | 11,775 | 7.72 | 820 | 921 |
| delaware | WCC | 2,647 | 10,847 | 7.58 | 787 | 888 |
| delaware | WCXY | 970 | 11,167 | 7.62 | 804 | 905 |
| midland | DEAN | 2,394 | 9,035 | 6.20 | 630 | 731 |
| midland | JM | 3,293 | 8,398 | 6.06 | 618 | 719 |
| midland | LSSH | 5,456 | 8,303 | 6.06 | 614 | 716 |
| midland | MS | 4,088 | 8,050 | 5.99 | 610 | 712 |
| midland | WCA_1 | 5,138 | 8,331 | 6.02 | 623 | 725 |
| midland | WCB_1 | 4,459 | 8,679 | 6.09 | 634 | 738 |
| midland | WCB_2 | 1,972 | 8,690 | 6.08 | 629 | 730 |
| midland | WCC | 977 | 9,344 | 6.26 | 636 | 737 |
| midland | WCD | 5,180 | 10,238 | 6.45 | 654 | 755 |

All medians.
## Benchmark against Novi Intelligence (comparison only)

Novi ships its own cost per well (`curated.intel_locations.dc_cost`, `dcet_cost`): total D&C and D, C, equip + tie-in. No drilling vs
completion split and no stated method. Nothing in the equation is fitted to it. The comparison is on Novi's own planned sticks
(PUD + RES, current vintage per basin): Novi's D&C against this equation evaluated at Novi's lateral and TVD.

| Basin | Novi planned sticks | Median lateral ft | Median TVD ft | Novi D&C $/ft | This model $/ft | Model vs Novi (median per stick) | Novi equip + tie-in $MM |
|---|---|---|---|---|---|---|---|
| delaware | 170,098 | 10,360 | 9,923 | 904 | 806 | -10.2% | 1.35 |
| midland | 81,916 | 10,360 | 8,556 | 710 | 620 | -13.1% | 1.58 |

Novi's D&C read back as a straight line in lateral and TVD (a description of their numbers, not an input), beside this model:

| Basin | Novi fixed | Novi per ft lateral | Novi per ft TVD | R2 | Model fixed | Model per ft lateral | Model per ft TVD |
|---|---|---|---|---|---|---|---|
| delaware | $0.45 MM | $573 | $231 | 0.94 | $0.67 MM | $453 | $233 |
| midland | $0.85 MM | $472 | $170 | 0.92 | $0.57 MM | $388 | $200 |

The shape agrees (same TVD slope in the Delaware, similar fixed cost); Novi's level is higher. Novi's equip + tie-in is above the
$1.00 MM flat facilities and grows with lateral.

### On the BOX sticks

The Novi line above evaluated at each BOX inventory stick's completed lateral and TVD ("Novi-implied": a read-back of their numbers,
not their figure for that location; it carries no proppant term). D&C $/completed ft, medians.
Columns `novi_implied_dc_mm` (D&C) and `novi_implied_dcf_mm` (D, C, equip + tie-in) in the CSV.

| Basin | BOX sticks | This model | Novi-implied | Model vs Novi-implied (median per stick) |
|---|---|---|---|---|
| delaware | 45,648 | 788 | 880 | -10.9% |
| midland | 32,957 | 626 | 710 | -11.9% |

| Basin | Bench | BOX sticks | This model | Novi-implied | Model vs Novi-implied |
|---|---|---|---|---|---|
| delaware | AVA_0 | 476 | 813 | 877 | -7% |
| delaware | AVA_1 | 1,057 | 745 | 843 | -12% |
| delaware | AVA_2 | 1,134 | 753 | 850 | -11% |
| delaware | BS1_S | 5,173 | 757 | 851 | -11% |
| delaware | BS2_C | 2,657 | 768 | 865 | -11% |
| delaware | BS2_S | 3,897 | 774 | 865 | -10% |
| delaware | BS3_C | 6,664 | 781 | 875 | -11% |
| delaware | BS3_S | 4,620 | 789 | 882 | -11% |
| delaware | WCA_1 | 3,456 | 796 | 888 | -10% |
| delaware | WCA_2 | 3,176 | 801 | 894 | -10% |
| delaware | WCB_1 | 4,590 | 810 | 906 | -11% |
| delaware | WCB_2 | 5,131 | 820 | 916 | -11% |
| delaware | WCC | 2,647 | 787 | 884 | -11% |
| delaware | WCXY | 970 | 804 | 901 | -11% |
| midland | DEAN | 2,394 | 630 | 713 | -12% |
| midland | JM | 3,293 | 618 | 703 | -12% |
| midland | LSSH | 5,456 | 614 | 700 | -12% |
| midland | MS | 4,088 | 610 | 697 | -12% |
| midland | WCA_1 | 5,138 | 623 | 707 | -12% |
| midland | WCB_1 | 4,459 | 634 | 718 | -12% |
| midland | WCB_2 | 1,972 | 629 | 712 | -12% |
| midland | WCC | 977 | 636 | 718 | -11% |
| midland | WCD | 5,180 | 654 | 733 | -11% |

### On Novi's own sticks

| Basin | Bench | Novi planned sticks | Median TVD ft | Novi D&C $/ft | This model $/ft | Model vs Novi |
|---|---|---|---|---|---|---|
| delaware | AVA_0 | 4,957 | 8,616 | 794 | 730 | -8% |
| delaware | AVA_1 | 6,805 | 9,080 | 861 | 744 | -14% |
| delaware | AVA_2 | 11,281 | 8,944 | 834 | 740 | -11% |
| delaware | BS1_S | 9,205 | 9,217 | 862 | 748 | -13% |
| delaware | BS2_C | 13,798 | 9,341 | 875 | 758 | -13% |
| delaware | BS2_S | 18,013 | 9,516 | 861 | 764 | -11% |
| delaware | BS3_C | 16,130 | 9,918 | 897 | 775 | -14% |
| delaware | BS3_S | 16,086 | 10,219 | 877 | 787 | -10% |
| delaware | WCA_1 | 3,760 | 9,260 | 861 | 755 | -12% |
| delaware | WCA_2 | 2,825 | 9,204 | 855 | 737 | -14% |
| delaware | WCB_1 | 10,120 | 10,558 | 920 | 805 | -12% |
| delaware | WCB_2 | 6,556 | 10,728 | 916 | 802 | -13% |
| delaware | WCC | 17,371 | 12,394 | 943 | 834 | -11% |
| delaware | WCD | 2,627 | 12,787 | 959 | 834 | -13% |
| delaware | WCXY | 14,683 | 9,911 | 931 | 825 | -11% |
| delaware | WDFD | 15,881 | 14,396 | 1,022 | 915 | -10% |
| midland | BRNT | 5,553 | 11,254 | 763 | 664 | -13% |
| midland | DEAN | 3,745 | 9,052 | 712 | 621 | -13% |
| midland | JM | 8,951 | 8,152 | 700 | 605 | -14% |
| midland | LSSH | 14,211 | 7,953 | 695 | 606 | -13% |
| midland | MS | 1,754 | 6,146 | 634 | 540 | -15% |
| midland | US | 2,788 | 7,927 | 678 | 597 | -12% |
| midland | WCA_1 | 11,480 | 7,642 | 698 | 609 | -13% |
| midland | WCB_1 | 11,744 | 8,350 | 698 | 614 | -12% |
| midland | WCB_2 | 2,833 | 8,570 | 713 | 622 | -13% |
| midland | WCC | 9,974 | 9,172 | 727 | 634 | -13% |
| midland | WCD | 8,883 | 10,023 | 742 | 640 | -14% |

Medians; benches with at least 300 Novi sticks. Novi sticks are not BOX sticks, so this is not on the maps or in the per-stick CSV.

## What the data supports, and what it does not

**Depth in drilling: supported.** Drilling cost rises $233 per ft of TVD inside one operator's AFE set
(34 AFEs; operator's own slope: Devon $251, MRC (Matador) $149, PBEX $155, Tumbler $230).

**Depth in completion: small.** The same test on completion gives $54 per ft of TVD, nearly all of it from one
operator (about 5 % of completion cost from Avalon to Wolfcamp B). It is left out. Your assumption holds to first order.

**Basin: needed.** TVD alone explains about $35/ft of the Delaware-Midland gap. Operators that report both
basins show $155 to $330/ft. The model carries the rest as one Midland factor of 0.857.

**Bench (formation_blueox): not testable yet.** No public source gives cost by bench. Two AFE sets show a step in drilling cost
at one depth (a casing-design change), which a TVD line smooths over. Our own AFEs would settle it.

**Lateral length: the weakest part.** No operator's AFE set here varies lateral, so the split between fixed and per-ft cost rests on
four public statements that imply fixed D&C of $1.3 to $3.9 MM. The model uses $3.0 MM at 10,000 ft TVD. The effect of that choice
on Delaware D&C $/ft:

| fixed cost case | 7,500 ft | 10,000 ft | 15,000 ft | 20,000 ft |
|---|---|---|---|---|
| low ($1.3 MM at 10,000 ft TVD) | 796 | 749 | 702 | 679 |
| central ($3.0 MM at 10,000 ft TVD) | 867 | 763 | 660 | 608 |
| high ($3.9 MM at 10,000 ft TVD) | 904 | 771 | 637 | 570 |

**Drilling vs completion split.** Drilling is 48% of D&C in the AFEs with a clean split (by operator: {'EOG': 0.445, 'MRC (Matador)': 0.521, 'Marathon': 0.529, 'PBEX': 0.396, 'Tumbler': 0.51}).

**Facilities.** $1.00 MM flat, against the AFEs that list facilities separately ($MM per well):

| Operator | Facilities | Tubing / lift / flowback | Both |
|---|---|---|---|
| COG (ConocoPhillips) | 1.75 | 0.68 | 2.43 |
| EOG | 0.58 | 0.49 | 1.06 |
| MRC (Matador) | 0.99 | 1.02 | 2.01 |
| Marathon | 1.68 | 0.26 | 1.93 |
| PBEX | 1.35 | in other columns | 1.35 |
| Permian Resources | 1.89 | 0.78 | 2.67 |
| Tumbler | 1.61 | 1.11 | 2.73 |

Facilities on an AFE are a share of a pad battery, so they fall with wells per pad. Still worth a look before the flat number is used.

## Checks

AFE D&C against the Delaware equation at each AFE's own lateral and TVD (pooling AFEs are estimates, dated mid-2024 to 2026):

| Operator | AFEs | Lateral ft | TVD ft | AFE D&C $/ft | AFE vs model |
|---|---|---|---|---|---|
| EOG | 8 | 10,000 | 9,575-9,775 | 732 | -2% |
| MRC (Matador) | 3 | 10,000 | 10,850-11,720 | 987 | +26% |
| Marathon | 1 | 10,000 | 8,830-8,830 | 1,079 | +49% |
| PBEX | 2 | 15,400 | 8,080-9,050 | 651 | +4% |
| Tumbler | 7 | 12,500 | 9,505-13,110 | 840 | +16% |

- Long laterals: the model gives DC&F $826/ft at 11,000 ft and $648/ft at 21,000 ft (Delaware, median TVD), a drop of 22%.
  Devon's 2027 outlook (analyst reading, all-in) is $765 falling to $630 for four-mile wells, a drop of 18 %.
- Midland deep zone: the model's drilling cost for a 12,000 ft Wolfcamp D lateral at 10,200 ft TVD is $277/ft of lateral.
  Diamondback's 2026 drilling-only budget for Wolfcamp D is $350 to $360/ft. The model is low for deep Midland zones.

## Limits

- All AFEs are Delaware Basin, New Mexico. The Midland rests on four operator $/ft figures and one factor.
- The level is the average of large, efficient operators. A smaller program would run higher.
- U-turns (15% of sticks; median turn arc 1,885 ft on 8,012 ft completed) are dashed on the maps.
  The $0.3 MM adder is a placeholder. Median U-turn D&C $/completed ft by adder:

  | Basin | U-turn sticks | $0 (arc only) | $0.3 MM (used) | $1.0 MM |
  |---|---|---|---|---|
  | delaware | 8,088 | 853 | 891 | 979 |
  | midland | 3,566 | 692 | 730 | 817 |

  The one public increment found is $0.16 MM (DJ Basin).
- 43% of sticks carry at least one flag (U-turn, or lateral / TVD outside the AFE range (5 % tolerance) 9,500-16,170 ft and 7,676-13,766 ft).
- Operator figures differ in what they include (D&C, DC&E, undefined "well cost") and in the denominator (lateral vs completed lateral).
- Several AFE reads came from scanned PDFs; rows with a doubtful read are in the input table but out of the fit (`use_d` / `use_c` = 0).

## Operator figures

| Operator | Basin | Period | $/ft | Lateral ft | Scope | Read on | Sets the level |
|---|---|---|---|---|---|---|---|
| Permian Resources | delaware | Q1 2026 | 685 | 11,000 | D&C | page | yes |
| Permian Resources | delaware | Q4 2025 | 700 | 10,500 | D&C | page | no |
| Permian Resources | delaware | Q1 2025 | 750 | 10,000 | D&C | page | no |
| EOG | delaware | Q4 2025 | 725 |  | well cost (undefined) | page | yes |
| APA | delaware | 2025 average | 750 |  | D&C | page | yes |
| Matador | delaware | Q3 2026 | 804 |  | D&C per completed lateral ft | page | yes |
| Matador | delaware | FY2024 | 910 |  | D&C per completed lateral ft | page | no |
| Civitas | delaware | Q2 2025 | 880 | 10,500 | DC&F | page | no |
| Diamondback | delaware | FY2025 guide | 885 | 11,500 | well cost (undefined) | page | no |
| Devon | delaware | 2027 outlook | 765 |  | DC&F + flowback | page | no |
| Coterra | delaware | FY2025 plan | 960 | 10,400 | unclear (secondary source) | page | no |
| Diamondback | midland | FY2025 guide (Nov 2025) | 565 | 11,500 | well cost (undefined) | page | yes |
| APA | midland | 2025 average | 595 |  | D&C | page | yes |
| Ovintiv | midland | 2026 plan | 600 |  | D&C | page | yes |
| HighPeak | midland | 2026 guide | 550 | 12,500 | average cost per foot (undefined) | page | yes |
| Civitas | midland | Q2 2025 | 685 | 10,500 | DC&F | page | no |
| Diamondback | midland | Q4 2025 call | 515 |  | undefined; all zones except Wolfcamp D | search summary only | no |
| Diamondback | midland | 2026 (Barnett / Woodford) | 1,000 | 15,000 | total well cost (ambiguous) | page | no |

Sources (URLs) are in `inputs/operator_costs.csv`. AFE rows and OCD case numbers are in `inputs/nm_ocd_afes.csv`;
packets are at `https://ocdimage.emnrd.nm.gov/Imaging/FileStore/santafe/cf/...` under the case number.

## Files

Written beside this report by a run; git-ignored.

- `sticks_capex.csv`: one row per inventory stick.
- `box_capex_first_pass.html`: one page to send. Map of the sticks with a basin switcher, plus the report. Everything on the map is DC&F,
  each source with its own facilities, as total $MM or $ per completed ft, or as a % difference between sources. One scale per unit,
  shared by the sources and both basins. No external library or tiles: it opens anywhere.
