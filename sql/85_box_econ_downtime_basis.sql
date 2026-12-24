-- 85_box_econ_downtime_basis.sql
-- Comment only. box_econ.box_pud_econ.downtime_basis keeps its two allowed values; this states what box_calendar_factor means
-- on a run of the December 2026 refresh (sql/83). Such a run publishes no single F(k): its calibration per bench is paired with
-- the F(k) of the folds it was measured with (box.forecast_run.disclosure, key calendar_factor_paired_26), and that table per
-- basin and formation_blueox is what Steven applies when he prices one (agreed 2026-12-24: he stamps box_calendar_factor, the
-- label for the BOX factors, and no third label is added). D63 is unchanged: one downtime treatment per row, stated.
-- No constraint, column or data change. Idempotent. Apply: python -m scripts.apply_box_econ_downtime_basis --go

COMMENT ON COLUMN box_econ.box_pud_econ.downtime_basis IS
    'Which downtime treatment priced the uptime-free BOX volumes. steven_downtime_factor = his own flat downtime factor. '
    'box_calendar_factor = the published BOX F(k): on a run of the December 2026 refresh (sql/83) the paired F(k) per basin and '
    'formation_blueox (box.forecast_run.disclosure, key calendar_factor_paired_26), oil and gas separate, water following oil, '
    'uncapped; on an earlier run box.forecast_run.calendar_factor. Required: D63 forbids applying two treatments and the row must '
    'say which.';
