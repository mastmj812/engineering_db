# BOX D&C capex: first pass from public data

Built 2026-12-02T14:13-06:00 by `python -m scripts.box_capex_study`. Offline study, read-only. Nothing is stored in the warehouse or shown in an app.
This is a cost ASSUMPTION for review. No AFE of ours is in it yet.

## The equation (per well, 2026 cost level)

| Term | Delaware | Midland | Source |
|---|---|---|---|
| Drilling, fixed | $0.67 MM | $0.57 MM | public lateral-length sensitivities (weak; see below) |
| Drilling, per ft of target TVD | $233/ft | $200/ft | NM pooling AFEs, within-operator |
| Drilling, per ft of drilled lateral | $69/ft | $60/ft | level from operator $/ft; D share from AFEs |
| Completion, per ft of completed lateral | $383/ft | $329/ft | level from operator $/ft; C share from AFEs |
| Drilling, U-turn adder per well | $0.30 MM | $0.30 MM | PLACEHOLDER (your call, 2026-12-01); no U-turn cost data |
| Facilities | $1.00 MM flat | $1.00 MM flat | Steven's flat figure (confirmed with him 2026-12-02) |

`D = fixed + a x TVD + b x drilled lateral`; `C = c x completed lateral`; `D&C = D + C`; `DC&F = D&C + 1.00`.
The Midland column is the Delaware column times 0.857 (one basin factor on all of D&C); the U-turn adder is not scaled.
A U-turn pays for its turn arc as drilled footage (not completed footage) plus the adder.


Reference wells the public level is tied to:
- Delaware: 10,900 ft lateral at 10,440 ft TVD (inventory median) = $738/ft D&C, the median of the latest verified figure from each of Permian Resources, EOG, APA and Matador.
- Midland: 12,000 ft lateral at 8,639 ft TVD (inventory median) = $580/ft, the median of Diamondback, APA, Ovintiv and HighPeak.

## Result on the inventory sticks

P10 / P50 / P90 here are the 10th / 50th / 90th percentile (P10 low), not SPE.

| Basin | Sticks | D&C $MM | D&C $/completed ft | DC&F $/completed ft | Flagged |
|---|---|---|---|---|---|
| delaware | 45,716 | 6.40 / 7.44 / 8.88 | 690 / 788 / 912 | 773 / 890 / 1,043 | 42% |
| midland | 32,973 | 5.11 / 6.12 / 8.10 | 543 / 626 / 728 | 610 / 727 / 859 | 44% |

| Basin | Bench | Sticks | Median TVD ft | Median D&C $MM | D&C $/ft | DC&F $/ft | Steven D&C $/ft | D&C vs Steven D&C | Steven capex $/ft | DC&F vs Steven capex |
|---|---|---|---|---|---|---|---|---|---|---|
| delaware | AVA_0 | 477 | 9,106 | 6.95 | 813 | 951 | 750 | +8% | 887 | +7% |
| delaware | AVA_1 | 1,059 | 9,315 | 7.25 | 745 | 846 | 711 | +5% | 812 | +4% |
| delaware | AVA_2 | 1,134 | 9,698 | 7.33 | 753 | 854 | 711 | +6% | 812 | +5% |
| delaware | BS1_S | 5,177 | 9,532 | 7.21 | 757 | 858 | 682 | +11% | 783 | +10% |
| delaware | BS2_C | 2,669 | 10,135 | 7.40 | 768 | 869 | 682 | +13% | 783 | +11% |
| delaware | BS2_S | 3,908 | 9,985 | 7.18 | 774 | 876 | 681 | +14% | 782 | +12% |
| delaware | BS3_C | 6,663 | 10,445 | 7.47 | 781 | 883 | 692 | +13% | 793 | +11% |
| delaware | BS3_S | 4,625 | 10,473 | 7.41 | 789 | 890 | 692 | +14% | 793 | +12% |
| delaware | WCA_1 | 3,466 | 10,579 | 7.45 | 796 | 897 | 761 | +5% | 862 | +4% |
| delaware | WCA_2 | 3,183 | 10,658 | 7.48 | 801 | 902 | 761 | +5% | 862 | +5% |
| delaware | WCB_1 | 4,598 | 11,188 | 7.65 | 810 | 911 | 782 | +4% | 883 | +3% |
| delaware | WCB_2 | 5,138 | 11,790 | 7.72 | 820 | 921 | 782 | +5% | 883 | +4% |
| delaware | WCC | 2,647 | 10,847 | 7.58 | 787 | 888 | 708 | +11% | 809 | +10% |
| delaware | WCXY | 972 | 11,167 | 7.62 | 803 | 904 | 717 | +12% | 818 | +11% |
| midland | DEAN | 2,399 | 9,039 | 6.20 | 630 | 731 | 571 | +10% | 672 | +9% |
| midland | JM | 3,293 | 8,398 | 6.06 | 618 | 719 | 544 | +14% | 645 | +11% |
| midland | LSSH | 5,458 | 8,303 | 6.06 | 614 | 716 | 551 | +11% | 652 | +10% |
| midland | MS | 4,089 | 8,051 | 5.99 | 610 | 712 | 539 | +13% | 640 | +11% |
| midland | WCA_1 | 5,142 | 8,329 | 6.02 | 623 | 725 | 567 | +10% | 668 | +8% |
| midland | WCB_1 | 4,460 | 8,679 | 6.09 | 634 | 738 | 576 | +10% | 677 | +9% |
| midland | WCB_2 | 1,973 | 8,690 | 6.08 | 629 | 730 | 587 | +7% | 688 | +6% |
| midland | WCC | 978 | 9,344 | 6.26 | 636 | 737 | 618 | +3% | 719 | +2% |
| midland | WCD | 5,181 | 10,238 | 6.45 | 654 | 755 | 680 | -4% | 782 | -3% |

All medians, over the sticks Steven has priced. Steven capex = his `capex_mm` on the default deck; Steven D&C = that less his flat $1.0 MM of facilities.

## Benchmark against Steven's capex

| Basin | Priced sticks | Steven D&C median $/ft | This model D&C median $/ft | D&C vs Steven D&C (median per stick) | DC&F vs Steven capex | Correlation of $MM |
|---|---|---|---|---|---|---|
| delaware | 40,627 | 761 | 790 | +7.0% | +6.1% | 0.96 |
| midland | 24,696 | 576 | 625 | +6.5% | +5.5% | 0.96 |

Steven's capex is D&C plus a flat $1.0 MM of facilities (confirmed with Steven, 2026-12-02). Both columns are like for like:
D&C against his capex less $1.0 MM, DC&F against his capex. The two differ slightly only because the denominators differ.
His number moves with bench name and lateral; this one moves with TVD and lateral. The bench table shows where they part.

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

### All three on the BOX sticks

The Novi line above evaluated at each BOX inventory stick's completed lateral and TVD ("Novi-implied": a read-back of their numbers,
not their figure for that location; it carries no proppant term). Same sticks as the Steven benchmark. D&C $/completed ft, medians; Steven's is his capex less his $1.0 MM of facilities.
Column `novi_implied_dc_mm` in the CSV.

| Basin | BOX sticks | This model | Steven D&C | Novi-implied | Model vs Novi-implied (median per stick) | Steven D&C vs Novi-implied |
|---|---|---|---|---|---|---|
| delaware | 45,716 | 788 | 761 | 881 | -10.9% | -15.2% |
| midland | 32,973 | 626 | 576 | 710 | -11.9% | -16.5% |

| Basin | Bench | BOX sticks | This model | Steven D&C | Novi-implied | Model vs Novi-implied | Steven D&C vs Novi-implied |
|---|---|---|---|---|---|---|---|
| delaware | AVA_0 | 477 | 813 | 750 | 879 | -8% | -15% |
| delaware | AVA_1 | 1,059 | 745 | 711 | 843 | -12% | -16% |
| delaware | AVA_2 | 1,134 | 753 | 711 | 850 | -11% | -16% |
| delaware | BS1_S | 5,177 | 757 | 682 | 851 | -11% | -20% |
| delaware | BS2_C | 2,669 | 768 | 682 | 865 | -11% | -21% |
| delaware | BS2_S | 3,908 | 774 | 681 | 865 | -11% | -21% |
| delaware | BS3_C | 6,663 | 781 | 692 | 875 | -11% | -21% |
| delaware | BS3_S | 4,625 | 789 | 692 | 882 | -11% | -22% |
| delaware | WCA_1 | 3,466 | 796 | 761 | 888 | -10% | -14% |
| delaware | WCA_2 | 3,183 | 801 | 761 | 894 | -10% | -15% |
| delaware | WCB_1 | 4,598 | 810 | 782 | 906 | -11% | -14% |
| delaware | WCB_2 | 5,138 | 820 | 782 | 916 | -11% | -15% |
| delaware | WCC | 2,647 | 787 | 708 | 884 | -11% | -20% |
| delaware | WCXY | 972 | 803 | 717 | 900 | -11% | -20% |
| midland | DEAN | 2,399 | 630 | 571 | 713 | -12% | -20% |
| midland | JM | 3,293 | 618 | 544 | 703 | -12% | -23% |
| midland | LSSH | 5,458 | 614 | 551 | 700 | -12% | -21% |
| midland | MS | 4,089 | 610 | 539 | 697 | -12% | -23% |
| midland | WCA_1 | 5,142 | 623 | 567 | 707 | -12% | -20% |
| midland | WCB_1 | 4,460 | 634 | 576 | 718 | -12% | -20% |
| midland | WCB_2 | 1,973 | 629 | 587 | 712 | -12% | -18% |
| midland | WCC | 978 | 636 | 618 | 718 | -11% | -14% |
| midland | WCD | 5,181 | 654 | 680 | 733 | -11% | -7% |

Steven's column covers only the sticks he has priced.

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
| delaware | WCA_1 | 3,740 | 9,254 | 860 | 753 | -12% |
| delaware | WCA_2 | 2,845 | 9,211 | 855 | 738 | -14% |
| delaware | WCB_1 | 10,278 | 10,566 | 921 | 807 | -12% |
| delaware | WCB_2 | 6,398 | 10,724 | 916 | 800 | -13% |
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
| midland | WCB_1 | 11,789 | 8,357 | 698 | 614 | -12% |
| midland | WCB_2 | 2,788 | 8,552 | 710 | 621 | -12% |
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

  | Basin | U-turn sticks | $0 (arc only) | $0.3 MM (used) | $1.0 MM | Steven D&C |
  |---|---|---|---|---|---|
  | delaware | 8,091 | 853 | 891 | 979 | 791 |
  | midland | 3,566 | 692 | 730 | 817 | 645 |

  Steven prices a U-turn at 1.15 x his single-well capex $/ft on every bench. The one public increment found is $0.16 MM (DJ Basin).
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

- `sticks_capex.csv`: one row per inventory stick.
- `box_capex_first_pass.html`: one page to send. Map of the sticks with a basin switcher. Everything on the map is DC&F: pick this
  model, Steven or Novi-implied (benchmark only; their D&C line plus the same flat facilities), as total $MM or $ per completed ft, or
  the model's difference from Steven or from Novi-implied in % (sticks Steven has not priced are dark grey). One scale per unit,
  shared by the three sources and both basins. Plus this report. No external library or tiles: it opens anywhere.
