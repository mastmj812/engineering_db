# Delaware WCD review (2026-12-14)

Card set for `scripts/tag_rule_seeds`. Michael, 2026-12-14: WCD means the Pennsylvanian shale just below the Wolfcamp
(the Midland Wolfcamp D / Cline). Operators' "D" names and the Enverus `WOLFCAMP D` string in the Delaware mostly sit
at Wolfcamp B / C depth instead. He reviewed every judged Delaware WCD-tagged producer plus 14 deep Pennsylvanian-string
wells tagged OTHER (`docs/formation_tag_review/2026-12-14/`, 173 wells).

`cards_sample.csv` is the export of anduin's Tag review batch `delaware-wcd-2026-12-14`, unedited.
`clarifications.csv` records two answers he gave in chat the same day on 31 REJECT verdicts whose target was unclear.
`depth_exclusions.csv` carries the two SUSPECT TVD wells.

| Outcome | Wells |
|---|---|
| WCD -> WCC | 71 (53 on the card, 18 by clarification) |
| WCD -> WCB_2 | 27 |
| WCD -> WCB_1 | 10 |
| WCD -> WCA_1 / WCA_2 | 4 |
| OTHER -> WCD | 14 (SANDRA JEAN 23 FEDERAL COM #805H among them) |
| stays WCD, now a human call | 32 |
| SUSPECT TVD (depth exclusion, no call) | 2 |
| no call, left unpinned | 13 |

The clarifications:

- 18 cards proposed "stays WCD" and were rejected. A REJECT keeps today's tag, which was WCD, so the file alone would
  have pinned them WCD. He meant "not WCD" and called WCC for all 18. They sit 1,012 to 1,435 ft below local
  Wolfcamp A, just past the 1,000-ft cut-off used for the proposal; none carries a Pennsylvanian vendor string.
- 13 cards had no proposal and were rejected. They are left unpinned: no override row, the well keeps the vendor tag.

After this set 46 judged Delaware producers carry WCD as a human call (32 kept + 14 from OTHER). The 13 unpinned wells
and the 27 set-aside wells (planned survey, or a round-100 header depth with no survey) still read WCD from the vendors.

Each well was reviewed on its own gun-barrel, so each verdict is a human call. No class decision and no crosswalk
change is recorded here; the Delaware `WOLFCAMP D` string still maps to WCD for wells nobody has reviewed.
