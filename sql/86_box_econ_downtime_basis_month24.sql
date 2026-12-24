-- 86_box_econ_downtime_basis_month24.sql
-- Comment only; replaces the wording of sql/85 on box_econ.box_pud_econ.downtime_basis. sql/85 said "the paired F(k)" without
-- saying which one. What priced the refresh records (2026-12-24) is the paired F(k) at MONTH 24 (Fk24_pair in
-- box.forecast_run.disclosure, key calendar_factor_paired_26): one flat factor per basin, formation_blueox and stream, applied
-- to every month of the forecast. It is not a monthly F(k) curve, and it is not the month-12 value stored beside it.
-- No constraint, column or data change. Idempotent. Apply: python -m scripts.apply_box_econ_downtime_basis --go

COMMENT ON COLUMN box_econ.box_pud_econ.downtime_basis IS
    'Which downtime treatment priced the uptime-free BOX volumes. steven_downtime_factor = his own flat downtime factor. '
    'box_calendar_factor = the published BOX F(k): on a run of the December 2026 refresh (sql/83) the paired F(k) at month 24 '
    '(Fk24_pair in box.forecast_run.disclosure, key calendar_factor_paired_26), one flat factor per basin, formation_blueox and '
    'stream applied to every month (not a monthly curve), oil and gas separate, water following oil, uncapped; on an earlier run '
    'box.forecast_run.calendar_factor. Required: D63 forbids applying two treatments and the row must say which.';
