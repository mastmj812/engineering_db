"""Read-only warehouse access for the deal-intake runner (Supabase oilgas).

Every connection is READ ONLY (psycopg `read_only`) with a per-transaction
statement_timeout — the pipeline never writes to the warehouse. Geometry
crosses the boundary as WKT in EPSG:4326. Every spatial predicate uses the
`wellstick_geom::geography` expression text that sql/26's GiST indexes serve.

Locations are BOX sticks (box.location_stick of the record set, through the BOX
reconciliation): Gate 2, the adopted locations and the spacing chain read them.
Novi Intelligence is comparison only (Michael, 2026-11-24): the representative
Novi sticks and their decline parameters are still read for the dossier's
Novi-vs-type-curve comparison, and nothing else. No economics: the Novi
NPV/PV/price columns of curated.intel_locations are never selected.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from shapely import wkt as shp_wkt
from shapely.geometry.base import BaseGeometry

from dealintake.select_wells import bench_code
from etl.db import get_connection

STATEMENT_TIMEOUT = "300s"
M_PER_MI = 1609.344

_HZ = "COALESCE(w.novi_slant_calculated, w.enverus_trajectory) ILIKE '%%horizontal%%'"


@contextmanager
def connect() -> Iterator[Any]:
    conn = get_connection()
    try:
        conn.read_only = True
        with conn.transaction():
            conn.execute(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'")
            yield conn
    finally:
        conn.close()


def _rows(conn, sql: str, params: dict | tuple | None = None) -> list[dict[str, Any]]:
    cur = conn.execute(sql, params)
    cols = [d.name for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def snapshot(conn) -> dict[str, Any]:
    """Gate 0 vintages: production load, intel vintage, WellSpacing snapshot."""
    prod = conn.execute(
        "SELECT max(run_finished_at) FROM meta.etl_log "
        "WHERE status = 'success' AND table_name NOT LIKE 'curated.%%'"
    ).fetchone()[0]
    intel = conn.execute("SELECT curated.intel_vintage_date()").fetchone()[0]
    ws = conn.execute("SELECT max(wellspacing_vintage) FROM curated.wells_enriched").fetchone()[0]
    codev = conn.execute(
        "SELECT max(run_finished_at) FROM meta.etl_log "
        "WHERE status = 'success' AND table_name = 'curated.codev_context'"
    ).fetchone()[0]
    return {
        "production_vintage": prod,
        "intel_vintage_date": intel,
        "wellspacing_vintage": ws,
        "codev_context_refreshed": codev,
    }


def box_sticks(conn, unit: BaseGeometry, buffer_ft: float = 1320.0) -> list[dict[str, Any]]:
    """Adoptable BOX sticks touching the unit grown by `buffer_ft` — enough to
    see sticks that CROSS the boundary (Gate 2). The record stick set(s), and
    only sticks that count as inventory in curated.box_location_status (open /
    pending / permitted; a stick with no status row yet is kept) — the same
    filter narvi adopts by, so a kept bench saves what the dossier counted.

    `geom` is the stick's producing legs (a MultiLineString: one leg, or two for
    a U-turn); `ll_ft` is the completed lateral (both legs of a U-turn);
    `spacing_ft` is the stick's own planned leg-to-leg spacing and
    `spacing_band` the distance band of the wells it was set from.
    `flow_*` = the flow-unit screen of the record screens (box.stick_screen_record,
    sql/81): NULL on a stick that is not flagged. Flagged sticks are still inventory;
    what the flag does at gate 2 is dealintake.flow_screen's."""
    rows = _rows(conn, """
        SELECT s.location_id AS stick_id, s.set_id, s.well_name, s.well_type, s.n_legs,
               s.formation_blueox, s.basin, s.target_tvd_ft AS tvd, s.completed_lateral_ft AS ll_ft,
               s.spacing_ft, s.spacing_band, COALESCE(st.status, 'open') AS recon_status,
               fs.choice AS flow_choice, fs.alternate_benches AS flow_alternates, fs.laterals_over AS flow_laterals_over,
               fs.reason AS flow_reason, fs.rule AS flow_rule,
               extensions.ST_AsText(s.legs_geom) AS wkt
        FROM box.location_stick s
        JOIN box.location_set ls ON ls.set_id = s.set_id AND ls.is_record
        LEFT JOIN curated.box_location_status st ON st.set_id = s.set_id AND st.location_id = s.location_id
        LEFT JOIN box.stick_screen_record fs ON fs.set_id = s.set_id AND fs.location_id = s.location_id
        WHERE (st.location_id IS NULL OR st.counts_as_inventory)
          AND extensions.ST_DWithin(s.legs_geom::extensions.geography,
                                    extensions.ST_GeomFromText(%(u)s, 4326)::extensions.geography,
                                    %(buf)s)
        ORDER BY s.location_id
    """, {"u": unit.wkt, "buf": buffer_ft / 3.280839895})
    for r in rows:
        r["geom"] = shp_wkt.loads(r.pop("wkt"))
    return rows


def pdp_in_unit(conn, unit: BaseGeometry, min_overlap: float = 0.30) -> list[dict[str, Any]]:
    """Producing horizontals IN the unit by the >=30% co-extent rule (share of
    the stick's geodesic length inside the unit), with their TVD-corrected bench.
    Drives `deal_has_pdp_in_adjacent_bench` (codev tier-order flip)."""
    rows = _rows(conn, f"""
        SELECT w.api10, COALESCE(we.formation_blueox, '(unmapped)') AS bench,
               w.first_production_date, w.tvd_ft,
               extensions.ST_Length(extensions.ST_Intersection(w.wellstick_geom, u.g)::extensions.geography)
                 / NULLIF(extensions.ST_Length(w.wellstick_geom::extensions.geography), 0) AS inside_frac
        FROM curated.wells w
        CROSS JOIN (SELECT extensions.ST_GeomFromText(%(u)s, 4326) AS g) u
        JOIN curated.wells_enriched we ON we.api10 = w.api10
        WHERE extensions.ST_Intersects(w.wellstick_geom, u.g)    -- geometry GiST
          AND {_HZ}
          AND w.first_production_date IS NOT NULL
    """, {"u": unit.wkt})
    return [r for r in rows if (r["inside_frac"] or 0) >= min_overlap]


def _standoff_sql(standoff: dict[str, Any] | None) -> tuple[str, str]:
    """(select columns, lateral join) measuring a candidate's TVD standoff below
    the reference benches (config v16 pool_standoff + benches.yaml `pools:`):
    the median TVD of the reference benches' producing horizontals within each
    ref radius of the candidate's stick, round-100 permit TVDs excluded (rule 10).
    Empty strings when no rule is set."""
    if not standoff:
        return "", ""
    radii = [float(r) for r in standoff["ref_radius_mi"]]
    cols = "".join(
        f""", ref.n{i} AS standoff_ref_n_{i}, ref.med{i} AS standoff_ref_tvd_{i}""" for i in range(len(radii)))
    aggs = ",\n".join(
        f"""count(*) FILTER (WHERE x.d <= {r * M_PER_MI:.1f}) AS n{i},
            percentile_cont(0.5) WITHIN GROUP (ORDER BY x.tvd) FILTER (WHERE x.d <= {r * M_PER_MI:.1f}) AS med{i}"""
        for i, r in enumerate(radii))
    join = f"""
        LEFT JOIN LATERAL (
            SELECT {aggs}
            FROM (SELECT w2.tvd_ft AS tvd,
                         extensions.ST_Distance(w2.wellstick_geom::extensions.geography,
                                                w.wellstick_geom::extensions.geography) AS d
                  FROM curated.wells w2
                  JOIN curated.wells_enriched we2 ON we2.api10 = w2.api10
                  WHERE we2.formation_blueox = ANY(%(ref_benches)s)
                    AND extensions.ST_DWithin(w2.wellstick_geom::extensions.geography,
                                              w.wellstick_geom::extensions.geography, {max(radii) * M_PER_MI:.1f})
                    AND {_HZ.replace('w.', 'w2.')}
                    AND w2.first_production_date IS NOT NULL
                    AND w2.tvd_ft IS NOT NULL AND w2.tvd_ft::int %% 100 <> 0) x
        ) ref ON true"""
    return cols, join


def resolve_standoff(r: dict[str, Any], standoff: dict[str, Any]) -> None:
    """Pick the first ref radius reaching ref_min_wells; set standoff_ref_tvd_ft,
    standoff_ref_n, standoff_ref_radius_mi and standoff_ft (candidate TVD minus
    the reference median, + = below) — None when no radius has enough wells."""
    radii = [float(x) for x in standoff["ref_radius_mi"]]
    r.update(standoff_ref_tvd_ft=None, standoff_ref_n=None, standoff_ref_radius_mi=None, standoff_ft=None)
    for i, rad in enumerate(radii):
        n, med = r.pop(f"standoff_ref_n_{i}", None), r.pop(f"standoff_ref_tvd_{i}", None)
        if r["standoff_ref_tvd_ft"] is None and n is not None and n >= int(standoff["ref_min_wells"]) and med is not None:
            r.update(standoff_ref_tvd_ft=float(med), standoff_ref_n=int(n), standoff_ref_radius_mi=rad)
    if r["standoff_ref_tvd_ft"] is not None and r.get("tvd_ft") is not None:
        r["standoff_ft"] = float(r["tvd_ft"]) - r["standoff_ref_tvd_ft"]


def candidates(
    conn,
    unit: BaseGeometry,
    bench: str,
    radius_mi: float,
    *,
    tags: Sequence[str] | None = None,
    standoff: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """TC candidates for one bench: producing horizontals in the TVD-corrected
    bench within `radius_mi` of the unit (stick-to-unit geography), joined to
    curated.codev_context (neighbor arrays) and curated.dev_scenario (sql/50:
    the house vertical-parent rule — 660-ft midpoint offset gate, 1,000-ft
    band, shielding — already applied; scenario_class + gated parent bench
    lists). Raw — filtering/tiering is select_wells' job.
    `tags` (reviewer `pools:` rule, config v16): the formation_blueox tags drawn
    into this bench's pool (default: the bench itself). `standoff`: {below:
    [benches], ref_radius_mi, ref_min_wells} — adds standoff_ft per candidate
    (resolve_standoff); the threshold is applied in select_wells."""
    tags = list(tags or [bench])
    s_cols, s_join = _standoff_sql(standoff)
    rows = _rows(conn, f"""
        SELECT w.api10, we.well_name, we.current_operator AS operator, we.formation_blueox AS bench{s_cols},
               we.basin_blueox AS basin, w.first_production_date, w.last_reported_month,
               w.lateral_length_ft, w.tvd_ft, we.lateral_closer_xy_ft,
               we.stack_closer_z_ft, we.parent_days_online, we.is_child,
               we.proppant_lbs_per_ft, w.eur_30yr_oil_bbl, w.eur_50yr_oil_bbl, w.cum_12m_oil_bbl,
               (date_part('year', age(w.last_reported_month, w.first_production_date)) * 12
                + date_part('month', age(w.last_reported_month, w.first_production_date)) + 1)::int
                                                                        AS months_produced,
               extensions.ST_Distance(w.wellstick_geom::extensions.geography,
                                      u.g::extensions.geography) * 3.280839895 AS dist_ft,
               extensions.ST_X(extensions.ST_LineInterpolatePoint(
                   extensions.ST_LineMerge(w.wellstick_geom), 0.5))    AS lon,
               extensions.ST_Y(extensions.ST_LineInterpolatePoint(
                   extensions.ST_LineMerge(w.wellstick_geom), 0.5))    AS lat,
               cc.scorable AS codev_scorable, cc.codev_benches, cc.parent_benches,
               cc.child_benches, cc.bench_context,
               ds.scenario_class, ds.parent_benches_below, ds.parent_benches_above,
               ds.nearest_codev_below_dtvd_ft::float8 AS nearest_codev_below_dtvd_ft,
               ds.nearest_codev_above_dtvd_ft::float8 AS nearest_codev_above_dtvd_ft,
               ds.has_same_bench_parent
        FROM curated.wells w
        CROSS JOIN (SELECT extensions.ST_GeomFromText(%(u)s, 4326) AS g) u
        JOIN curated.wells_enriched we ON we.api10 = w.api10
        LEFT JOIN curated.codev_context cc ON cc.api10 = w.api10
        LEFT JOIN curated.dev_scenario  ds ON ds.api10 = w.api10{s_join}
        WHERE extensions.ST_DWithin(w.wellstick_geom::extensions.geography,
                                    u.g::extensions.geography, %(r)s)
          AND {_HZ}
          AND w.first_production_date IS NOT NULL
          AND we.formation_blueox = ANY(%(tags)s)
    """, {"u": unit.wkt, "r": radius_mi * M_PER_MI, "tags": tags,
          "ref_benches": list((standoff or {}).get("below") or [])})
    for r in rows:
        if standoff:
            resolve_standoff(r, standoff)
        r["codev_scorable"] = bool(r["codev_scorable"])
        ll = r["lateral_length_ft"]
        # Screen value only (Novi 30-yr EUR per 1,000 ft) for tier medians and
        # the split test; the TC itself comes from anduin's own fits.
        r["eur_per_1000ft"] = (r["eur_30yr_oil_bbl"] / ll * 1000.0) if r["eur_30yr_oil_bbl"] and ll else None
        r["cum12_oil_per_1000ft"] = (r["cum_12m_oil_bbl"] / ll * 1000.0) if r["cum_12m_oil_bbl"] and ll else None
    return rows


def pdp_support(conn, stick: BaseGeometry, bench: str, tvd_ft: float) -> dict[str, Any]:
    """sql/48 score family for a generated stick (live, not quarterly)."""
    rows = _rows(conn, "SELECT * FROM curated.pdp_support_for_geom(%s::geometry, %s, %s)",
                 (f"SRID=4326;{stick.wkt}", bench, tvd_ft))
    return rows[0] if rows else {}


def local_benches(conn, unit: BaseGeometry, radius_mi: float = 3.0) -> list[dict[str, Any]]:
    """Benches with producing horizontals within `radius_mi` of the unit —
    the formation list handed to narvi's zones endpoint for bench proposal."""
    return _rows(conn, f"""
        SELECT we.formation_blueox AS bench, count(*) AS n_wells
        FROM curated.wells w
        CROSS JOIN (SELECT extensions.ST_GeomFromText(%(u)s, 4326) AS g) u
        JOIN curated.wells_enriched we ON we.api10 = w.api10
        WHERE extensions.ST_DWithin(w.wellstick_geom::extensions.geography,
                                    u.g::extensions.geography, %(r)s)
          AND {_HZ}
          AND w.first_production_date IS NOT NULL
          AND we.formation_blueox IS NOT NULL
        GROUP BY 1 ORDER BY 2 DESC
    """, {"u": unit.wkt, "r": radius_mi * M_PER_MI})


def pdp_closer_xy(conn, unit: BaseGeometry, radius_mi: float, first_prod_after: str) -> dict[str, list[float | None]]:
    """{bench: [lateral_closer_xy_ft, ...]} of producing horizontals within
    `radius_mi` that came online on/after `first_prod_after` — the last-resort
    spacing source for a generated bench (config v15). Raw values: NULL and the
    2,800-ft no-neighbour sentinel are filtered by the caller (spacing.resolve)."""
    rows = _rows(conn, f"""
        SELECT we.formation_blueox AS bench, we.lateral_closer_xy_ft AS xy
        FROM curated.wells w
        CROSS JOIN (SELECT extensions.ST_GeomFromText(%(u)s, 4326) AS g) u
        JOIN curated.wells_enriched we ON we.api10 = w.api10
        WHERE extensions.ST_DWithin(w.wellstick_geom::extensions.geography,
                                    u.g::extensions.geography, %(r)s)
          AND {_HZ}
          AND w.first_production_date >= %(fp)s
          AND we.formation_blueox IS NOT NULL
    """, {"u": unit.wkt, "r": radius_mi * M_PER_MI, "fp": first_prod_after})
    out: dict[str, list[float | None]] = {}
    for r in rows:
        out.setdefault(bench_code(r["bench"]), []).append(None if r["xy"] is None else float(r["xy"]))
    return out


def wellsticks(conn, api10s: list[str]) -> dict[str, str]:
    """api10 -> lateral WKT for the dossier maps (display only)."""
    if not api10s:
        return {}
    rows = _rows(conn, """
        SELECT w.api10, extensions.ST_AsText(w.wellstick_geom) AS wkt
        FROM curated.wells w
        WHERE w.api10 = ANY(%(a)s) AND w.wellstick_geom IS NOT NULL
    """, {"a": list(api10s)})
    return {r["api10"]: r["wkt"] for r in rows}


def pdp_laterals_near(conn, unit: BaseGeometry, radius_mi: float = 1.5) -> list[dict[str, Any]]:
    """Producing horizontals within `radius_mi` of the unit WITH geometry — the
    offset-PDP layer of the review page (display only; selection is Gate 5)."""
    rows = _rows(conn, f"""
        SELECT w.api10, COALESCE(we.formation_blueox, '(unmapped)') AS bench, w.tvd_ft,
               w.first_production_date, extensions.ST_AsText(w.wellstick_geom) AS wkt
        FROM curated.wells w
        CROSS JOIN (SELECT extensions.ST_GeomFromText(%(u)s, 4326) AS g) u
        JOIN curated.wells_enriched we ON we.api10 = w.api10
        WHERE extensions.ST_DWithin(w.wellstick_geom::extensions.geography,
                                    u.g::extensions.geography, %(r)s)
          AND {_HZ}
          AND w.first_production_date IS NOT NULL
    """, {"u": unit.wkt, "r": radius_mi * M_PER_MI})
    return rows


def pad_iou(conn, unit: BaseGeometry) -> dict[str, Any] | None:
    """ADVISORY Gate 2 signal: best IoU of the unit vs a Novi pad
    (curated.intel_pad_geom, sql/67: Novi's own DSU polygon where the sticks
    sit inside it, else a derived stick hull; both basins). None = no pad."""
    rows = _rows(conn, """
        WITH u AS (SELECT extensions.ST_GeomFromText(%(u)s, 4326) AS g)
        SELECT p.basin, p.pad_name,
               extensions.ST_Area(extensions.ST_Intersection(p.geom, u.g)::extensions.geography)
                 / NULLIF(extensions.ST_Area(extensions.ST_Union(p.geom, u.g)::extensions.geography), 0) AS iou
        FROM curated.intel_pad_geom p, u
        WHERE extensions.ST_Intersects(p.geom, u.g)
        ORDER BY 3 DESC NULLS LAST LIMIT 1
    """, {"u": unit.wkt})
    return rows[0] if rows else None


def representative_sticks(
    conn, leg: BaseGeometry, bench: str, lateral_ft: float, lateral_tol: float
) -> list[int]:
    """sql/35 — the single source of truth for which Novi sticks benchmark a
    GENERATED location (same bench, 1 mi, per-basin lateral tolerance)."""
    return [r["stick_id"] for r in _rows(
        conn,
        "SELECT stick_id FROM curated.intel_representative_sticks(%s::geometry, %s, %s, 1609, %s)",
        (f"SRID=4326;{leg.wkt}", bench, lateral_ft, lateral_tol),
    )]


def novi_params(conn, stick_ids: list[int]) -> list[dict[str, Any]]:
    """Per stick x stream x segment (1 and 2): Novi Arps (d_nom NOMINAL /yr, b,
    q_start, day_start/day_stop) plus the stick's EUR and lateral from
    curated.intel_locations and its bench from curated.intel_formation_blueox
    (the comparison's own relations; curated.novi_stick_locations is being
    retired, BOX sticks phase 8). No price/NPV columns.

    Novi's model is multi-segment (verified 2026-09-18): segment 1 = days
    0-540 with Di pinned at 3.65/yr (0.01/day — a cap) on ~98% of gas and ~52%
    of oil/water sticks, b 1.2; segment 2 = day 540 to ~5,000-6,000, Di
    ~0.5-0.6/yr; segment 3 = terminal. Segment 1 spans the first year, so its
    1-yr effective decline IS Novi's first-year decline and compares directly
    with anduin's; segment 2 is shown beside it."""
    if not stick_ids:
        return []
    return _rows(conn, """
        SELECT a.stick_id, a.production_stream AS stream, a.segment, a.b, a.d_nom,
               a.d_eff_secant, a.q_start, a.day_start, a.day_stop,
               il.ll_ft, il.oil_eur, il.gas_eur, fb.formation_blueox AS bench
        FROM curated.intel_arps a
        JOIN curated.intel_locations il ON il.stick_id = a.stick_id
        JOIN curated.intel_formation_blueox fb ON fb.stick_id = a.stick_id
        WHERE a.stick_id = ANY(%(ids)s) AND a.segment IN (1, 2)
    """, {"ids": list(stick_ids)})
