# Step 21d, amendment 1 (2026-12-23)

Decided by Michael on 2026-12-23 ("amend 21d now"). Committed before the Midland record moves to the refresh run and before any
2026 Midland outcome is scored. The frozen definition (`box/prospective21.DEFINITION`, digest `187811fd…`) is not edited; the
amendment is `box/prospective21.AMENDMENT_1`, with its own pinned digest.

## Why

The 21d test scores "the method step 23 ships for the Midland" on wells first producing in 2026. Before any read, its scorer
compares the Midland record run's stored method with the frozen method block; a mismatch is, by the definition's own words, an
amendment committed before the read.

The refresh of December 2026 changes what the Midland record ships (`box/refresh26.py`): forecast = analog cohort x lateral x
proximity x one calibration per bench. Against the 21d method block it departs on exactly these points
(`box/refresh26.diff_vs_21d()`): the proximity level (1.0 in place of 1.0674), no WCA_1 oil haircut, no validated / provisional
tier, and the streams shipped (gas now carries the bench calibration). The base definition (step 21 revision 8) and the D150
curve's geometry are unchanged.

So from the day the refresh run is the Midland record, the record-run check as written would fail. Left alone, the scorer would
stop in 2028 and force this decision then.

## What changes

1. **The record-run check reads run 38, not "the record run".** Run 38 is the last Midland record that ships the step-23 method
   (record from 2026-11-24). Its stored method block was copied verbatim, while it was still the record, to
   `run38_method_23.json` (digest pinned in the module). It passes `box/record23.check_method` with no mismatch. The WCA_1 haircut
   "as delivered by the record run" is the table in that copy. Run 38's rows may be pruned once it is superseded; the copy stays.
2. **The tier consequence is void.** The refresh retires the tier, so no group is promoted or demoted on this test's result.
   PASS / FAIL / NOT_JUDGED are still computed per group and horizon on the dates of record and reported as evidence on the parts
   the refresh keeps: the cohort selection, the lateral translation and the proximity curve's geometry.

## What does not change

The cutoff (2025-12-01), the cohort, membership at scoring time, the method that is scored (step 21 revision 8 with the D150
Midland curve at its level, and the WCA_1 haircut), the grain, the cells, the consistency interval and its reference packages, the
accuracy rule, the graduation rule, and the schedule (cum-12 judged once at production through 2028-01-01, cum-24 through
2029-01-01). The test never read the record run's volumes: it scores a fold of the step-21 harness.

## What this test is not

It is not a test of the refresh method. The bench calibration is re-measured by the same rule at the next refresh, on the wells
then recent, and shown old against new. That is a re-measurement, not a pass / fail.

## What had been seen when this was written

No forecast has been compared with a 2026 Midland well. The refresh build reads production through 2026-09, so wells first
producing in 2026 enter it as analogs and in the calendar factor F(k), and some were drawn on review cards as analogs. Its
calibration was measured on the 2022-2024 cutoffs, whose scored wells first produced before 2026. The amendment changes no element
that knowledge of a 2026 outcome could tune.
