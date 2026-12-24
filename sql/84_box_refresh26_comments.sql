-- 84_box_refresh26_comments.sql
-- Comments only. The BOX records of both basins are runs of the December 2026 refresh (box/refresh26.py, sql/83) since
-- 2026-12-23: forecast = analog cohort x lateral x proximity x one calibration per bench, on record stick sets that hold only
-- the candidates surviving the density step. The table comments still described the step-23 records (haircut, tier, flow
-- screen). Each comment below keeps what it said about earlier runs and adds how a refresh run reads. No data, no DDL beyond
-- COMMENT. Idempotent.

COMMENT ON TABLE box.forecast_run IS
    'BOX production runs, one record per basin (is_record; D130). code_sha / engine_sha / dealintake_config / report_version (the DSU '
    'polygon vintage for a run on BOX sticks) / data_through say what it was built from. REFRESH RUNS (December 2026 on, sql/83; '
    'disclosure carries method_26 + calibration_26): forecast = analog cohort P50 x lateral x proximity x one calibration per bench; '
    'haircut reads "none" with factors 1; disclosure -> calibration_26 = the factor per bench and stream with what it was measured on, '
    'calendar_factor_paired_26 = the F(k) of the folds it was measured with (quote the two together), store_26 = the files, stick set, '
    'density step and status the run was stored from. EARLIER RUNS (D58 / D59 / D62 / D69): haircut = D62 walk-forward factors per '
    'stream and horizon, disclosure = hindcast_bias + radius_ranges. calendar_factor = F(k) PUBLISHED, NOT APPLIED on every run (D63: '
    'volumes are uptime-free). See sql/60, sql/70, sql/83.';

COMMENT ON TABLE box.pud_forecast IS
    'One row per (run, location). A run on BOX sticks (since 2026-11-24): every non-producing stick of the record stick set it was '
    'stored on; recon_status = the stick''s status at the store (open / permitted / pending / conflict / crowded). coverage: covered = '
    'carries a forecast; covered_provisional = the same on a provisional bench (D105) - ONLY on runs before the December 2026 refresh, '
    'which retired the tier (a refresh run stores every forecast as covered); not_covered_no_precedent = searched, but its proximity '
    'configuration has no drilled precedent near it (search provenance kept, no forecast); not_covered_conflict = the stick is conflict '
    'or crowded (not drillable); not_covered_no_analogs = fewer than 3 analogs. The remaining classes (emerging, wcxy, unvalidated, '
    'outside_extent) belong to runs on Novi sticks. Not-covered rows carry no forecast and no volumes. Every forecast: coverage IN '
    '(covered, covered_provisional). See sql/60, sql/63, sql/65, sql/71, sql/79, sql/83.';

COMMENT ON TABLE box.pud_forecast_stream IS
    'Per (run, forecast location, stream): params = the analog cohort P50 curve per 1,000 ft (oil, gas; Di NOMINAL per year) or the WOR '
    'ratio (water, D107, on the raw cohort x lateral oil, D108); lateral_mult; and the EUR as the product it is: eur = eur_raw x '
    'eur_haircut x prox_factor x calibration. A refresh run (December 2026 on) stores eur_haircut = 1 and carries the bench calibration; '
    'earlier runs carry the walk-forward haircut and calibration = 1. eur_per_kft, cum12, cum24 are delivered values, uptime-free. tier '
    '= the WATER stream''s own tier (D110). See sql/60, sql/62, sql/65, sql/83.';

COMMENT ON COLUMN box.pud_forecast_stream.eur_haircut IS
    'Walk-forward EUR haircut of the stream (D62 / D92; eur_raw x eur_haircut). 1 on a refresh run (December 2026 on: no haircut; the '
    'bench calibration column carries the adjustment) and on streams that never had one (water; D97 / D122 groups).';

COMMENT ON COLUMN box.pud_forecast_stream.tier IS
    'Acceptance tier of the WATER stream (sql/62, D107-D110): validated where its group passed the D109 rule, else provisional. NULL on '
    'oil / gas rows. Runs before the December 2026 refresh: an oil / gas tier is pud_forecast.coverage (covered = validated, '
    'covered_provisional = provisional, D105). Refresh runs have no oil / gas tier: one calibration per bench (column calibration).';

COMMENT ON TABLE box.pud_forecast_month IS
    'Monthly volumes per forecast location x stream, months 1-600: exact per-month integrals (D39) of params x lateral_mult, times the '
    'stream''s multipliers (a refresh run: proximity x bench calibration, one flat factor on every month; earlier runs: the D62 haircut '
    'by month and the oil proximity factor). UPTIME-FREE (D63): apply F(k) OR a downtime factor, never both. Sum of months = eur within '
    '0.1 %. See sql/60, sql/83.';

COMMENT ON VIEW box.stick_screen_record IS
    'The flagged sticks of the record flow-unit screens with their window (sql/81). EMPTY since 2026-12-23: the record stick sets of the '
    'December 2026 refresh hold only the bench rows that survive the density step (box.location_set_density / _dropped, sql/83), so no '
    'screen is stored on them and nothing is flagged; the screens of the earlier sets are kept in box.stick_screen with is_record false. '
    'Join on (set_id, location_id); a stick with no row is not flagged.';

COMMENT ON TABLE box.location_set IS
    'BOX sticks generation runs: one row per basin per run of box.sticks. is_record = the set downstream reads (at most one per basin). '
    'inputs = what was read and its digests; cfg = every threshold; backtest = the bars as written with each verdict, failures included. '
    'A set stored with a density step (December 2026 on, sql/83): counts -> candidates = what the generator placed, counts -> sticks = '
    'the survivors stored in box.location_stick, the dropped candidates in box.location_set_dropped with the step''s log in '
    'box.location_set_density. A set is rebuilt exactly from box.location_set_dsu / _bench / _well + the DSU polygons of dsu_vintage '
    '(stored sticks + dropped candidates); read the float8 columns with SET extra_float_digits = 1 (the Supabase pooler default of 0 '
    'returns 15 digits, not the stored value).';
