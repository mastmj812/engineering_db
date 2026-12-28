"""Build curated.water_data_quality (Supabase) — sql/41.

  0. Refuse if anything depends on the matview (sql/41 drops it CASCADE), and
     keep the labels it holds now.
  1. sql/41 — the provenance matview (aggregate-only over curated.production;
     no PostGIS).
  2. Validate: row-count identity (== distinct api10 in curated.production),
     unique-key integrity, label distribution vs the 2026-08-17 analysis
     (TX 'calculated' ~0.8 of classifiable wells, NM ~0), the v2 rule (water
     tied to gas is 'calculated', basis 'gas'; no such well is left 'measured'
     or 'indeterminate'), the v3 column (wor_total_24 is NULL exactly where a
     well has no usable month, positive elsewhere, and equal to a direct
     SUM(water) / SUM(oil) over curated.production on every well), the label
     moves against the matview it replaced (a build that changes no rule moves
     none; a v1 matview may only move measured / indeterminate -> calculated),
     and a REFRESH ... CONCURRENTLY smoke with timing.
  3. sql/31 — comments (they die with the object; sql/41 carries its own, this
     keeps the two files' text the one on live).

Standalone nightly matview: refreshed via etl/db.py:_CURATED_MATVIEWS right
after curated.production; NOT part of the quarterly intel chain.

Run from repo root in the venv:
    python -m scripts.apply_water_data_quality
"""

from __future__ import annotations

import time
from pathlib import Path

from etl.db import get_connection

SQL = Path(__file__).resolve().parent.parent / "sql"


def _exec(label: str, fname: str) -> None:
    t0 = time.monotonic()
    text = (SQL / fname).read_text(encoding="utf-8")
    conn = get_connection()
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(text)
    finally:
        conn.close()
    print(f"    {label} done in {time.monotonic() - t0:.0f}s", flush=True)


DEPENDENTS = """
SELECT DISTINCT dn.nspname || '.' || d.relname
FROM pg_depend p
JOIN pg_rewrite r ON r.oid = p.objid
JOIN pg_class d ON d.oid = r.ev_class
JOIN pg_namespace dn ON dn.oid = d.relnamespace
WHERE p.refobjid = 'curated.water_data_quality'::regclass
  AND d.oid <> 'curated.water_data_quality'::regclass
"""

# v2: a well whose water is tied to gas (sql/41's own thresholds) must not be left measured / indeterminate
GAS_TIED = "water_prop_share <= 0.1 AND n_wgr_months >= 6 AND wgr_cv < 0.01"

# the only label moves v2 makes on unchanged production
ALLOWED_MOVES = {("measured", "calculated"), ("indeterminate", "calculated")}

# v3: wor_total_24 against a direct aggregate of curated.production (sql/41's own month test). One row: wells compared, wells off.
WOR_TOTAL_CHECK = """
SELECT COUNT(*), COUNT(*) FILTER (WHERE q.wor_total_24 IS DISTINCT FROM d.wor_total)
FROM curated.water_data_quality q
LEFT JOIN (
    SELECT api10, SUM(water_per_month_bbl::double precision) / NULLIF(SUM(oil_per_month_bbl::double precision), 0) AS wor_total
    FROM curated.production
    WHERE months_on_production BETWEEN 1 AND 24 AND oil_per_month_bbl > 0 AND water_per_month_bbl > 0
    GROUP BY 1
) d USING (api10)
"""


# Whether the matview being replaced already has the v2 gas rule. pg_attribute, not information_schema.columns:
# information_schema does not list a materialized view's columns, so that query always answered "no" (found on the
# v3 apply, 2026-12-28: the stricter no-move check was skipped; the moves were 0 either way).
HAS_GAS_RULE = """
SELECT COUNT(*) FROM pg_attribute
WHERE attrelid = 'curated.water_data_quality'::regclass AND attname = 'water_calc_basis' AND attnum > 0 AND NOT attisdropped
"""


def allowed_moves(had_gas_rule: bool) -> set[tuple[str, str]]:
    """Label moves a rebuild may make against the matview it replaces: none when that matview already had the v2 gas rule
    (v3 changes no label), the v2 moves when it was a v1 matview."""
    return set() if had_gas_rule else set(ALLOWED_MOVES)


def label_moves(before: dict[str, str], after: dict[str, str]) -> dict[tuple[str, str], int]:
    """(old label, new label) -> wells, for wells in both whose label changed."""
    out: dict[tuple[str, str], int] = {}
    for a, old in before.items():
        new = after.get(a)
        if new is not None and new != old:
            out[(old, new)] = out.get((old, new), 0) + 1
    return out


def main() -> None:
    t = time.monotonic()
    print("[0/3] dependents + the labels held now", flush=True)
    before: dict[str, str] = {}
    had_gas_rule = False
    conn = get_connection()
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            if cur.execute("SELECT to_regclass('curated.water_data_quality')").fetchone()[0] is not None:
                deps = [r[0] for r in cur.execute(DEPENDENTS).fetchall()]
                assert not deps, f"sql/41 drops the matview CASCADE and these depend on it: {deps}"
                before = dict(cur.execute("SELECT api10, water_source FROM curated.water_data_quality").fetchall())
                had_gas_rule = cur.execute(HAS_GAS_RULE).fetchone()[0] == 1
    finally:
        conn.close()
    print(f"  no dependents; {len(before)} labels kept for the comparison", flush=True)

    print("[1/3] build curated.water_data_quality (sql/41)", flush=True)
    _exec("water_data_quality", "41_water_data_quality.sql")

    print("[2/3] validation", flush=True)
    conn = get_connection()
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            n_mv = cur.execute(
                "SELECT COUNT(*) FROM curated.water_data_quality"
            ).fetchone()[0]
            n_src = cur.execute(
                "SELECT COUNT(DISTINCT api10) FROM curated.production"
            ).fetchone()[0]
            assert n_mv == n_src, (
                f"row-count identity broken: matview {n_mv} != "
                f"distinct production api10 {n_src}"
            )
            print(f"  rows: {n_mv} (== distinct api10 in production)", flush=True)

            dups = cur.execute(
                "SELECT COUNT(*) FROM (SELECT api10 FROM curated.water_data_quality "
                "GROUP BY 1 HAVING COUNT(*) > 1) d"
            ).fetchone()[0]
            nulls = cur.execute(
                "SELECT COUNT(*) FROM curated.water_data_quality WHERE api10 IS NULL"
            ).fetchone()[0]
            assert dups == 0 and nulls == 0, f"key integrity: {dups} dup / {nulls} null"
            print("  key integrity: 0 dup / 0 null api10", flush=True)

            print("  water_source x state (horizontals, FP >= 2019):", flush=True)
            for state, src, n in cur.execute(
                "SELECT w.state, q.water_source, COUNT(*) "
                "FROM curated.water_data_quality q "
                "JOIN curated.wells_enriched w USING (api10) "
                "WHERE w.is_horizontal AND w.first_production_date >= '2019-01-01' "
                "GROUP BY 1, 2 ORDER BY 1, 2"
            ).fetchall():
                print(f"    {state:12} {src:13} {n}", flush=True)

            # Sanity: among classifiable TX horizontals FP>=2019, 'calculated'
            # should dominate (~0.8 per the 2026-08-17 analysis); NM near zero.
            tx = dict(
                cur.execute(
                    "SELECT q.water_source, COUNT(*) "
                    "FROM curated.water_data_quality q "
                    "JOIN curated.wells_enriched w USING (api10) "
                    "WHERE w.state = 'Texas' AND w.is_horizontal "
                    "AND w.first_production_date >= '2019-01-01' "
                    "AND q.water_source IN ('calculated','measured','indeterminate') "
                    "GROUP BY 1"
                ).fetchall()
            )
            share = tx.get("calculated", 0) / max(sum(tx.values()), 1)
            assert 0.5 < share < 0.95, f"TX calculated share {share:.2f} outside sanity band"
            print(f"  TX calculated share (classifiable, hz, FP>=2019): {share:.3f}", flush=True)

            # v2: water tied to gas
            basis = dict(cur.execute("SELECT water_calc_basis, COUNT(*) FROM curated.water_data_quality WHERE water_source = 'calculated' GROUP BY 1").fetchall())
            assert set(basis) <= {"oil", "gas"}, f"calculated wells without a basis: {basis}"
            stray = cur.execute("SELECT COUNT(*) FROM curated.water_data_quality WHERE water_source <> 'calculated' AND water_calc_basis IS NOT NULL").fetchone()[0]
            left = cur.execute(f"SELECT COUNT(*) FROM curated.water_data_quality WHERE water_source IN ('measured', 'indeterminate') AND {GAS_TIED}").fetchone()[0]
            bad_gas = cur.execute(f"SELECT COUNT(*) FROM curated.water_data_quality WHERE water_calc_basis = 'gas' AND NOT ({GAS_TIED})").fetchone()[0]
            assert stray == 0 and left == 0 and bad_gas == 0, f"v2 rule: {stray} basis on a non-calculated well, {left} gas-tied wells left measured / indeterminate, {bad_gas} basis 'gas' off the rule"
            print(f"  calculated by basis: {basis}; no gas-tied well left measured / indeterminate", flush=True)
            for state, n in cur.execute(
                "SELECT w.state, COUNT(*) FROM curated.water_data_quality q JOIN curated.wells_enriched w USING (api10) "
                "WHERE q.water_calc_basis = 'gas' GROUP BY 1 ORDER BY 2 DESC"
            ).fetchall():
                print(f"    basis gas, {state}: {n}", flush=True)

            # v3: total water / total oil
            nulls_ok = cur.execute("SELECT COUNT(*) FROM curated.water_data_quality WHERE (wor_total_24 IS NULL) <> (n_wor_months = 0)").fetchone()[0]
            not_pos = cur.execute("SELECT COUNT(*) FROM curated.water_data_quality WHERE wor_total_24 <= 0").fetchone()[0]
            n_cmp, n_off = cur.execute(WOR_TOTAL_CHECK).fetchone()
            assert nulls_ok == 0 and not_pos == 0, f"wor_total_24: {nulls_ok} wells NULL / not NULL against n_wor_months, {not_pos} not positive"
            assert n_cmp == n_mv and n_off == 0, f"wor_total_24: {n_off} of {n_cmp} wells differ from SUM(water) / SUM(oil) over production"
            print(f"  wor_total_24: equals SUM(water) / SUM(oil) over production on all {n_cmp} wells; NULL only without a usable month", flush=True)
            for state, n, hi in cur.execute(
                "SELECT w.state, COUNT(*), COUNT(*) FILTER (WHERE q.wor_total_24 > 15) FROM curated.water_data_quality q "
                "JOIN curated.wells_enriched w USING (api10) WHERE w.is_horizontal AND q.n_wor_months >= 6 GROUP BY 1 ORDER BY 1"
            ).fetchall():
                print(f"    info {state:12} horizontals with >= 6 usable months: {n}, above 15 water / oil: {hi}", flush=True)

            if before:
                after = dict(cur.execute("SELECT api10, water_source FROM curated.water_data_quality").fetchall())
                moves = label_moves(before, after)
                for (old, new), n in sorted(moves.items()):
                    print(f"    {old:13} -> {new:13} {n}", flush=True)
                ok_moves = allowed_moves(had_gas_rule)
                assert set(moves) <= ok_moves, f"label moves not allowed for this rebuild ({sorted(ok_moves) or 'none: the rule did not change'}): {moves}"
                print(f"  label moves vs the matview replaced: {sum(moves.values())} wells ({'none allowed: no rule changed' if had_gas_rule else 'all into calculated'})", flush=True)

            t0 = time.monotonic()
            cur.execute(
                "REFRESH MATERIALIZED VIEW CONCURRENTLY curated.water_data_quality"
            )
            print(
                f"  REFRESH CONCURRENTLY smoke: {time.monotonic() - t0:.0f}s",
                flush=True,
            )
    finally:
        conn.close()

    print("[3/3] comments (sql/31)", flush=True)
    _exec("comments", "31_comments.sql")

    print(f"all done in {time.monotonic() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main()
