-- 83_box_refresh26.sql
-- BOX refresh of December 2026 (box/refresh26.py): what the live schema could not hold of a record built as
--     forecast = analog cohort x lateral x proximity x one calibration per bench
-- on a record stick set that holds only the candidates surviving the density step (box/sticks/density_step.py).
-- Idempotent. Adds columns, two tables and relaxes three CHECKs; rewrites no stored row and changes no stored value.
-- Runs 36 / 38 and sets 24 / 25 satisfy every new constraint as they are (calibration defaults to 1).
--
-- 1. box.pud_forecast_stream.calibration: the bench calibration of the stream (1 on every earlier run and on water).
--    eur = eur_raw x eur_haircut x prox_factor x calibration. A refresh run stores eur_haircut = 1 (no walk-forward haircut).
-- 2. prox_factor may differ from 1 on GAS (Delaware gas = F_rule ^ 0.5, measured 2026-12-21). Water stays 1.
-- 3. box.pud_proximity: the stick's local-precedent flag (a flag only) and whether a farther-parent refusal was lifted.
-- 4. box.forecast_run.disclosure: a refresh run carries `calibration_26` in place of the retired hindcast_bias / radius_ranges.
-- 5. box.location_set_density + box.location_set_dropped: the density step's log and the candidates it dropped. A dropped
--    candidate is NOT a stick of the set and never becomes a box.location; nothing downstream carries a density flag.

ALTER TABLE box.pud_forecast_stream ADD COLUMN IF NOT EXISTS calibration double precision NOT NULL DEFAULT 1;   -- metadata-only on PG 11+
ALTER TABLE box.pud_forecast_stream DROP CONSTRAINT IF EXISTS box_pud_forecast_stream_calibration_ck;
ALTER TABLE box.pud_forecast_stream ADD CONSTRAINT box_pud_forecast_stream_calibration_ck CHECK (
    calibration > 0.3 AND calibration < 2.0 AND (stream <> 'water' OR calibration = 1));
ALTER TABLE box.pud_forecast_stream DROP CONSTRAINT IF EXISTS box_pud_forecast_stream_eur_ck;
ALTER TABLE box.pud_forecast_stream ADD CONSTRAINT box_pud_forecast_stream_eur_ck CHECK (
    abs(eur - eur_raw * eur_haircut * prox_factor * calibration) <= 1e-6 * eur);
ALTER TABLE box.pud_forecast_stream DROP CONSTRAINT IF EXISTS box_pud_forecast_stream_prox_factor_ck;
ALTER TABLE box.pud_forecast_stream ADD CONSTRAINT box_pud_forecast_stream_prox_factor_ck CHECK (
    prox_factor > 0 AND prox_factor <= 1.5 AND (stream <> 'water' OR prox_factor = 1));

ALTER TABLE box.pud_proximity ADD COLUMN IF NOT EXISTS far_parents_only boolean;
ALTER TABLE box.pud_proximity ADD COLUMN IF NOT EXISTS precedent text;
ALTER TABLE box.pud_proximity ADD COLUMN IF NOT EXISTS precedent_wells integer;
ALTER TABLE box.pud_proximity ADD COLUMN IF NOT EXISTS zone_parents integer;
ALTER TABLE box.pud_proximity ADD COLUMN IF NOT EXISTS zone_side text;
ALTER TABLE box.pud_proximity DROP CONSTRAINT IF EXISTS box_pud_proximity_precedent_ck;
ALTER TABLE box.pud_proximity ADD CONSTRAINT box_pud_proximity_precedent_ck CHECK (
    (precedent IS NULL OR precedent IN ('not_in_zone', 'tested', 'untested_here'))
    AND (precedent_wells IS NULL OR precedent_wells >= 0) AND (zone_parents IS NULL OR zone_parents >= 0));

ALTER TABLE box.forecast_run DROP CONSTRAINT IF EXISTS box_forecast_run_disclosure_ck;
ALTER TABLE box.forecast_run ADD CONSTRAINT box_forecast_run_disclosure_ck CHECK (
    (disclosure ? 'hindcast_bias' AND disclosure ? 'radius_ranges') OR (disclosure ? 'calibration_26' AND disclosure ? 'method_26'));

CREATE TABLE IF NOT EXISTS box.location_set_density (
    set_id              bigint  NOT NULL REFERENCES box.location_set (set_id) ON DELETE CASCADE,
    pad_id              bigint  NOT NULL,
    step_no             integer NOT NULL CHECK (step_no >= 1),         -- order the rows gave way in, inside the DSU
    formation_blueox    text    NOT NULL,                              -- the bench row that gave way
    why                 text    NOT NULL CHECK (why IN ('least_drilled', 'substitute_eur', 'much_lower_eur', 'yields')),
    window_benches      text    NOT NULL,                              -- benches present in the over-dense window, '+'-joined
    top_tvd_ft          double precision NOT NULL,
    laterals            integer NOT NULL,
    per_section         double precision NOT NULL,                     -- laterals per section planned + drilled in the window
    cap_per_section     double precision NOT NULL,                     -- the drilled precedent the window was held to
    laterals_over       double precision NOT NULL,
    oil_eur_ft          double precision NOT NULL,                     -- oil EUR per ft of the row that gave way (technical, bbl / ft)
    wells_5mi           integer NOT NULL,                              -- drilled wells of that bench within 5 miles
    put_back            boolean NOT NULL,                              -- TRUE: a later drop made this one unnecessary, the row is IN the set
    sticks_dropped      integer NOT NULL CHECK (sticks_dropped >= 0),  -- candidates of the row left out of the set (0 when put back)
    PRIMARY KEY (set_id, pad_id, step_no),
    CONSTRAINT box_location_set_density_back_ck CHECK (NOT put_back OR sticks_dropped = 0)
);
CREATE INDEX IF NOT EXISTS box_location_set_density_bench_ix ON box.location_set_density (set_id, pad_id, formation_blueox);

CREATE TABLE IF NOT EXISTS box.location_set_dropped (
    set_id              bigint  NOT NULL REFERENCES box.location_set (set_id) ON DELETE CASCADE,
    pad_id              bigint  NOT NULL,
    formation_blueox    text    NOT NULL,
    slot_no             integer NOT NULL CHECK (slot_no >= 1),         -- spent: never issued to another stick of the DSU x bench
    well_name           text    NOT NULL,                              -- the candidate's name, '<pad_id>-<bench>-<slot_no>'
    prev_location_id    bigint  REFERENCES box.location (location_id), -- its location in the previous set; NULL = never a location
    n_legs              smallint NOT NULL CHECK (n_legs IN (1, 2)),
    completed_lateral_ft double precision NOT NULL CHECK (completed_lateral_ft > 0),
    target_tvd_ft       double precision NOT NULL CHECK (target_tvd_ft > 0),
    legs_geom           extensions.geometry(MultiLineString, 4326) NOT NULL,
    oil_eur             double precision NOT NULL CHECK (oil_eur > 0), -- the candidate's forecast the density step read (bbl, 50-yr technical)
    gas_eur             double precision,                              -- mcf
    detail              jsonb   NOT NULL,                              -- the generator's full record
    PRIMARY KEY (set_id, pad_id, formation_blueox, slot_no)
);
CREATE INDEX IF NOT EXISTS box_location_set_dropped_geom_gix ON box.location_set_dropped USING gist (legs_geom);

GRANT SELECT ON box.location_set_density, box.location_set_dropped TO analyst_ro;

COMMENT ON COLUMN box.pud_forecast_stream.calibration IS
    'Bench calibration of the stream (sql/83, refresh of December 2026): recent wells'' actual / (cohort x lateral x F(k) x proximity), one flat '
    'multiplier on every month; per basin, bench and stream in box.forecast_run.disclosure -> calibration_26. 1 on water and on every run before '
    'the refresh. eur = eur_raw x eur_haircut x prox_factor x calibration.';
COMMENT ON COLUMN box.pud_forecast_stream.prox_factor IS
    'Multiplier of the PDP-proximity layer. D113 runs (11-25): oil only, the table factor <= 1. D150 runs (step 23, runs 30-38): oil only, level x '
    'F_rule. Refresh runs (sql/83): F_rule with NO level on oil; on gas F_rule ^ 0.5 in the Delaware and 1 in the Midland; 1 on water. '
    'eur = eur_raw x eur_haircut x prox_factor x calibration. See sql/65, sql/71, sql/83.';
COMMENT ON COLUMN box.pud_proximity.far_parents_only IS
    'Refresh runs (sql/83): TRUE = the precedent / package / pattern / spacing gate would have refused this stick for producers farther than the '
    'near envelope only; it is forecast (Michael 2026-12-17). NULL on earlier runs.';
COMMENT ON COLUMN box.pud_proximity.precedent IS
    'Local drilled-precedent FLAG of the stick''s setup (box/precedent_flag.py; sql/83): not_in_zone / tested (wells drilled into the same setup '
    'nearby: precedent_wells) / untested_here. A flag only: it never changes a forecast or an outcome. zone_parents / zone_side = the setup read.';
COMMENT ON TABLE box.location_set_density IS
    'The density step of a record stick set (box/sticks/density_step.py, sql/83; rules settled 2026-12-16): one row per bench row that gave way in '
    'an over-dense window of a DSU, in order, with the window that decided it. put_back = a later drop made it unnecessary and the row is in the '
    'set. Windows, caps and tolerance are flow_unit_3''s. Oil EUR per ft and offset wells decide; no economics, no tier.';
COMMENT ON TABLE box.location_set_dropped IS
    'Candidates the generator placed and the density step dropped (sql/83). NOT sticks of the set: no box.location_stick row, no new box.location, '
    'no forecast in the record run, and nothing downstream reads this table as inventory. Kept so a DSU regenerates exactly (stored sticks + these) '
    'and a reviewer can see what gave way. prev_location_id = the location it was in the previous record set (that location stops).';
