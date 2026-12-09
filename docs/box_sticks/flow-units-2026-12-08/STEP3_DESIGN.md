# Flow-unit screen, step 3: design (store the flag, show it)

Design only (2026-12-09). Nothing built, nothing written to the warehouse. Rule stored: `flow_unit_3` as scored
(`STEP2C.md`): 4,237 of 78,667 inventory sticks, 973 DSUs, 1,142 flagged rows, 2,098 MMbbl oil (50-yr technical EUR,
record runs 36 / 38), on the 2026-12-08 pull.

## 1. What the flag is, and is not

- A **screen on whole sticks**: "this stick is in a 300 ft window that plans more laterals than anyone has drilled
  within 5 mi, and its row is the one the rule would give up." It does not move, re-space or delete a stick.
- **No forecast, econ or inventory row changes.** `box.location_stick`, `box.pud_forecast*`, `box_econ.*`,
  `curated.box_location_status` (and its `counts_as_inventory` constraint), `curated.erebor_locations` (sql/22) and
  `curated.box_scout_locations` (sql/69) are not touched. No CASCADE, no matview rebuild, no re-run, no re-price.
- The reviewer can always override: keep the row, take the alternate, or thin (thinning = next forecast run).

## 2. Storage: two app-owned tables in `box`, one new SQL file

`sql/81_box_stick_screen.sql` (81 is free on main and no PR is open today; re-check at build). Written only by an
explicit-go batch, like every other `box.*` store. Never by the nightly.

**`box.stick_screen`**: one row per scoring run.

| Column | Meaning |
|---|---|
| `screen_id` | identity |
| `set_id` | the BOX stick set screened (FK `box.location_set`, ON DELETE CASCADE) |
| `basin`, `rule`, `rule_cfg` (jsonb) | `flow_unit_3` and its parameters as scored |
| `code_sha`, `pulled_at`, `created_at` | provenance |
| `counts` (jsonb) | inventory sticks, flagged sticks, DSUs, rows, at the pull |
| `is_record` | one record screen per basin (partial unique index), the `is_record` pattern |

**`box.stick_screen_window`**: one row per flagged window (1,142 today).

| Column | Meaning |
|---|---|
| `screen_id`, `pad_id`, `pass_no` | key; pass order inside the DSU |
| `benches` (text[]), `top_tvd_ft` | the 300 ft window |
| `laterals`, `per_section`, `cap_per_section`, `laterals_over` | the arithmetic on the card |
| `cap_pad_id`, `cap_dsus`, `cap_radius_mi` | the drilled DSU that sets the cap, and how many were read |
| `flagged_bench`, `flagged_sticks` | the row that gives way |
| `alternate_bench`, `alternate_clears` | the either/or row, where one exists (355 today) |
| `choice` | `row` (rule picked on precedent), `either` (substitute benches), `reviewer` (see section 3) |
| `reason` | the caption sentence, as on the cards |

**`box.stick_screen_stick`**: one row per flagged stick (4,237 today): `screen_id`, `location_id`, `set_id`,
`pad_id`, `pass_no` (FK to its window). A stick not in this table is not flagged. U-turn sticks are whole, one row.

Numerics stored as `numeric(6,2)`, not float8 (the pooler float read-back trap). `GRANT SELECT` to `analyst_ro`, as
`box.location_stick` has. Comments in the SQL file; data dictionary regenerated.

## 3. The BS3_S / WCXY label

Where a flagged window holds both BS3_S and WCXY sticks (31 rows today), `choice = reviewer`: the flag stays on the
WCXY sticks so counts are defined, `alternate_bench = BS3_S`, and every consumer shows "BS3_S or WCXY, reviewer's
choice from local offsets" instead of naming WCXY as the answer. This is a label on stored rows, not a rule version:
the flagged sticks are the ones scored.

## 4. Freshness

The screen is a batch on one pull. Inventory changes nightly as wells come on, so:

- Consumers apply the flag only to sticks that still count as inventory (join `curated.box_location_status`).
- The store script has a `--check` mode: flagged windows whose pool changed since the pull (a producer came on, a
  stick left inventory). Reported, not acted on.
- Re-score, each an explicit go: a new record stick set (the screen CASCADE-deletes with its set), each BOX refresh,
  or on request. Not a nightly step in this version.

## 5. Build sequence (stop after each)

| Step | Repo | What | Live write |
|---|---|---|---|
| 3a | engineering_db | sql/81, `scripts/apply_box_stick_screen.py` (DDL, grants, verify), `--store` on `box_sticks_flow_screen` (fresh live pull, rehearsal in a rolled-back transaction, then store), tests, sql/31 comments, dictionary, plan-doc row | **yes, explicit go**: DDL, then the store |
| 3b | engineering_db | deal-intake (config v19): gate 2 shows the flag per bench and seeds a fully flagged bench OFF with the reason and the alternate; the reviewer turning it on is the recorded override | none |
| 3c | erebor | read through `app/box_locations.py`; Map colour / filter "flow-unit flag"; Highgrade per-DSU columns: flagged sticks and flagged EUR, values shown with and without | none |
| 3d | narvi | badge on adopted BOX sticks and in the bench menu; no change to what is adopted | none |

Store checks before commit (3a): the live pull re-scores within a stated band of the scored result (flagged sticks,
per-basin share), with the differences listed; every flagged stick is in the record set and inventory at the pull;
U-turns whole; no DSU emptied; row counts tie (sticks = sum of `flagged_sticks`); read-back on a second connection.

Git: steps 1-2 are one unpushed local branch. It is pushed and merged first (analysis only, `etl` check); 3a is then a
new branch off main. No stacked PRs.

## 6. Decisions for Michael

1. **Inventory counts.** Recommended: flagged sticks STAY in inventory counts and in Steven's priced population
   (sql/69) for now; the flag is shown beside them. Taking them out changes erebor Highgrade, the land view and
   what Steven sees priced (2,098 MMbbl), and is better decided after he has seen the flag in use.
2. **BS3_S / WCXY label** as in section 3.
3. **Thinning.** The rule cannot tell a "thin both rows" window from a "drop one row" window (3 of 24 cards). Every
   window stores `laterals_over`, so a reviewer can thin instead; no separate marker is proposed.
4. **Re-score cadence** as in section 4 (with each record set and BOX refresh, not nightly).
5. **Order of consumers:** deal-intake first (the Summit-type use that started this), then erebor, then narvi.
6. **Plan doc:** add the screen to `docs/box_sticks_plan.md` as a second step after generation; the 2026-11-15 row
   (no cross-bench test in the generator) stays.
