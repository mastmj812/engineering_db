-- =============================================================================
-- sql/81: BOX sticks flow-unit screen: the stored flag
-- =============================================================================
-- PURPOSE   Store the result of the flow-unit (adjacent-bench) density screen on a BOX stick set
--           (box/sticks/flow_units.py; docs/box_sticks/flow-units-2026-12-08, design STEP3_DESIGN.md):
--             * box.stick_screen          one scoring run per basin: the set screened, the rule and its parameters;
--             * box.stick_screen_window   one row per flagged 300 ft window of a DSU: its arithmetic, the bench row
--                                         that gives way, the alternate row where there is one;
--             * box.stick_screen_stick    one row per flagged stick;
--             * box.stick_screen_record   view: the flagged sticks of the record screens, one row per stick with
--                                         its window. What an app reads.
--           A stick that is not in box.stick_screen_stick is not flagged. The flag is a SCREEN on whole sticks: it
--           moves, re-spaces and deletes nothing. No existing object is changed by this file: not box.location_stick,
--           not a forecast or econ row, not curated.box_location_status, not curated.erebor_locations (sql/22),
--           not curated.box_scout_locations (sql/69). Flagged sticks still count as inventory.
-- DEPENDS   sql/73 (box.location_set, box.location_stick).
-- OWNER     app-owned (schema box): written only by scripts.box_stick_screen_store, on an explicit go. ETL and the
--           nightly never touch it. A screen is deleted with its stick set (ON DELETE CASCADE).
-- REFRESH   none (plain tables). The screen is a batch on one pull; consumers apply it only to sticks that still
--           count as inventory (curated.box_location_status).
-- RUN       python -m scripts.apply_box_stick_screen [--dry-run]     (explicit authorization required)
-- CHECK     the three tables and the view exist and are empty on first apply; one record screen per basin at most.
-- Idempotent: CREATE ... IF NOT EXISTS, CREATE OR REPLACE VIEW.
-- =============================================================================

CREATE TABLE IF NOT EXISTS box.stick_screen (
    screen_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    set_id      bigint      NOT NULL REFERENCES box.location_set (set_id) ON DELETE CASCADE,
    basin       text        NOT NULL CHECK (basin IN ('delaware', 'midland')),
    rule        text        NOT NULL,                       -- box.sticks.flow_units.RULES key, e.g. 'flow_unit_3'
    rule_cfg    jsonb       NOT NULL,                       -- the rule's parameters as scored
    code_sha    text        NOT NULL,
    pulled_at   timestamptz NOT NULL,                       -- when the sticks, their status and the wells were read
    created_at  timestamptz NOT NULL DEFAULT now(),
    counts      jsonb       NOT NULL DEFAULT '{}'::jsonb,   -- at the pull: inventory_sticks, flagged_sticks, dsus_flagged, windows
    is_record   boolean     NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX IF NOT EXISTS box_stick_screen_record_basin_uq ON box.stick_screen (basin) WHERE is_record;
CREATE INDEX IF NOT EXISTS box_stick_screen_set_ix ON box.stick_screen (set_id);

CREATE TABLE IF NOT EXISTS box.stick_screen_window (
    screen_id        bigint   NOT NULL REFERENCES box.stick_screen (screen_id) ON DELETE CASCADE,
    pad_id           bigint   NOT NULL,                     -- the DSU (box.location_set_dsu.pad_id)
    pass_no          smallint NOT NULL CHECK (pass_no >= 1),-- order the rule flagged windows in, inside the DSU
    benches          text[]   NOT NULL,                     -- the benches landed in the window
    top_tvd_ft       numeric(7, 1) NOT NULL,                -- top of the 300 ft window
    laterals         smallint NOT NULL CHECK (laterals >= 2),   -- inventory stick laterals + producers in the window
    per_section      numeric(6, 2) NOT NULL,                -- laterals per 5,280 ft of developed width
    cap_per_section  numeric(6, 2) NOT NULL,                -- the most drilled in those benches in a DSU nearby
    laterals_over    numeric(6, 2) NOT NULL CHECK (laterals_over > 0),
    cap_pad_id       bigint,                                -- the drilled DSU that sets the cap
    cap_dsus         smallint NOT NULL,                     -- drilled DSUs the cap was read from
    cap_radius_mi    numeric(4, 1) NOT NULL,
    flagged_bench    text     NOT NULL,                     -- the bench row that gives way (formation_blueox)
    flagged_sticks   smallint NOT NULL CHECK (flagged_sticks >= 1),
    alternate_benches text[],                               -- row(s) that could give way in its place; NULL = none
    alternate_clears boolean,                               -- flagging the alternate in its place also clears the window
    choice           text     NOT NULL CHECK (choice IN ('row', 'either', 'reviewer')),
    reason           text     NOT NULL,
    PRIMARY KEY (screen_id, pad_id, pass_no),
    CONSTRAINT stick_screen_window_bench_uq UNIQUE (screen_id, pad_id, flagged_bench),
    CONSTRAINT stick_screen_window_choice_ck CHECK ((choice = 'row') = (alternate_benches IS NULL)
        AND (alternate_benches IS NULL) = (alternate_clears IS NULL))
);

CREATE TABLE IF NOT EXISTS box.stick_screen_stick (
    screen_id    bigint   NOT NULL,
    location_id  bigint   NOT NULL,                         -- box.location_stick.location_id = the app-facing stick_id
    set_id       bigint   NOT NULL,
    pad_id       bigint   NOT NULL,
    pass_no      smallint NOT NULL,
    PRIMARY KEY (screen_id, location_id),
    FOREIGN KEY (screen_id, pad_id, pass_no) REFERENCES box.stick_screen_window (screen_id, pad_id, pass_no) ON DELETE CASCADE,
    FOREIGN KEY (set_id, location_id) REFERENCES box.location_stick (set_id, location_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS box_stick_screen_stick_location_ix ON box.stick_screen_stick (location_id);
CREATE INDEX IF NOT EXISTS box_stick_screen_stick_window_ix ON box.stick_screen_stick (screen_id, pad_id, pass_no);

CREATE OR REPLACE VIEW box.stick_screen_record AS
SELECT k.location_id, k.set_id, n.basin, k.pad_id, n.screen_id, n.rule, n.pulled_at,
       w.pass_no, w.flagged_bench, w.benches, w.laterals, w.per_section, w.cap_per_section, w.laterals_over,
       w.cap_pad_id, w.alternate_benches, w.alternate_clears, w.choice, w.reason
FROM box.stick_screen n
JOIN box.stick_screen_stick k ON k.screen_id = n.screen_id
JOIN box.stick_screen_window w ON w.screen_id = k.screen_id AND w.pad_id = k.pad_id AND w.pass_no = k.pass_no
WHERE n.is_record;

GRANT SELECT ON box.stick_screen, box.stick_screen_window, box.stick_screen_stick, box.stick_screen_record TO analyst_ro;

COMMENT ON TABLE box.stick_screen IS
    'BOX sticks flow-unit screen, one scoring run per basin (sql/81; scripts.box_stick_screen_store, explicit go). The screen asks whether a 300 ft '
    'TVD window of a DSU plans more laterals than anyone has drilled in those benches nearby; it flags whole bench rows and changes no stick, '
    'forecast, econ or inventory row. is_record = the screen apps read (one per basin).';
COMMENT ON COLUMN box.stick_screen.counts IS 'At the pull: inventory_sticks, flagged_sticks, dsus_flagged, windows.';
COMMENT ON TABLE box.stick_screen_window IS
    'One flagged window of a DSU (sql/81): its benches, the laterals planned and drilled in it per 5,280 ft of developed width, the cap read from '
    'drilled DSUs nearby, and the bench row that gives way. Densities are laterals per section of DEVELOPED width, a U-turn = 2 laterals.';
COMMENT ON COLUMN box.stick_screen_window.laterals_over IS
    'Laterals in the window above the cap. A reviewer may thin rows by this many in place of dropping the flagged row; thinning re-spaces a row '
    'and needs a forecast run.';
COMMENT ON COLUMN box.stick_screen_window.choice IS
    'row = the rule picked the row with the least drilled precedent. either = a substitute bench could give way in its place (alternate_benches). '
    'reviewer = BS3_S or WCXY: no order holds between them, the reviewer chooses from local offsets; the flag sits on flagged_bench only so that '
    'counts are defined.';
COMMENT ON TABLE box.stick_screen_stick IS
    'One flagged stick of a screen (sql/81). A stick not listed is not flagged. A U-turn stick is flagged whole. Flagged sticks still count as '
    'inventory and keep their forecast and econ rows: apply the flag only to sticks that count as inventory in curated.box_location_status.';
COMMENT ON VIEW box.stick_screen_record IS
    'The flagged sticks of the record screens (one per basin) with their window (sql/81): what erebor, narvi and deal-intake read. Join on '
    '(set_id, location_id); a stick with no row is not flagged.';
