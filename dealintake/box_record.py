"""The BOX record forecast read on a deal's kept BOX sticks (REPORT-ONLY).

Michael 2026-12-05: a deal screen is functionally a small BOX forecast, so where a unit's locations ARE record BOX sticks
(gate 2 kept them, `src == "box"`), the forecast BOX already stores for those sticks is the first thing to read beside the
curve of record. Nothing here changes a curve, a cohort, a location or the handoff — it writes `B["box_record"]` for the
dossier. Read-only against `box.*` (app-owned; this module never writes there).

What is read, per stick, from the basin's record run (`box.forecast_run.is_record`):
  * coverage class — `covered` (validated bench), `covered_provisional`, or a no-forecast class
    (`not_covered_no_precedent`, `not_covered_conflict`); a kept stick with no row in the record run is `no_record_row`.
    A stick without a forecast is a stated class, never a zero.
  * oil EUR (raw 50-yr technical, rule 6), its completed lateral, the D150 proximity factor already inside that EUR
    (level x F_rule, oil only), the analog count and search radius.

Basis. BOX volumes are UPTIME-FREE (D63): the downtime factor F(k) is published on the run, not applied. The curve of
record is fitted on calendar-day rates (rule 4). So two per-1,000-ft numbers are given: as stored, and the calendar
reading = sum over months of volume x F(k), F held after its last month — the one to set beside the curve of record.

Unit values are lateral-weighted: sum of EUR / sum of completed lateral (rule 18), over the sticks WITH a forecast.
Generated sticks (no BOX id) have no record forecast and are only counted.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

SRC_BOX = "box"
FORECAST = ("covered", "covered_provisional")
NO_ROW = "no_record_row"

_SQL = """
SELECT f.location_id, f.run_id, r.basin, r.data_through, r.volumes_basis, f.bench, f.formation_blueox, f.coverage,
       f.completed_lateral_ft, f.planned_spacing_ft, f.n_analogs, f.radius_mi,
       s.eur, s.eur_raw, s.eur_per_kft, s.prox_factor, p.outcome, p.n_parents_total
FROM box.pud_forecast f
JOIN box.forecast_run r ON r.run_id = f.run_id AND r.is_record
LEFT JOIN box.pud_forecast_stream s ON s.run_id = f.run_id AND s.location_id = f.location_id AND s.stream = 'oil'
LEFT JOIN box.pud_proximity p ON p.run_id = f.run_id AND p.location_id = f.location_id
WHERE f.location_id = ANY (%(ids)s)
"""
_COLS = ("location_id", "run_id", "basin", "data_through", "volumes_basis", "bench", "formation_blueox", "coverage",
         "completed_lateral_ft", "planned_spacing_ft", "n_analogs", "radius_mi", "eur", "eur_raw", "eur_per_kft",
         "prox_factor", "outcome", "n_parents_total")

# the first F-length months only: past them F is held, so the tail needs the EUR alone
_MONTH_SQL = """
SELECT m.location_id, m.month_no, m.volume
FROM box.pud_forecast_month m
JOIN box.forecast_run r ON r.run_id = m.run_id AND r.is_record
WHERE m.stream = 'oil' AND m.location_id = ANY (%(ids)s) AND m.month_no <= %(k)s
"""

_F_SQL = "SELECT run_id, calendar_factor FROM box.forecast_run WHERE run_id = ANY (%(runs)s)"


def box_ids(locations: Sequence[Mapping[str, Any]]) -> list[int]:
    """The record-stick ids among a unit x bench's locations (gate 2 `src == "box"`; generated rows carry `gen-N`)."""
    return [int(loc["id"]) for loc in locations if loc.get("src") == SRC_BOX]


def factor_key(row: Mapping[str, Any], groups: Mapping[str, Any]) -> str | None:
    """The run's `calendar_factor.by_bench` group of a stick: the Delaware keys are the bench_scope bench (WCXY rows ride
    `WCXY_WCA1`), the Midland keys carry a `MID_` prefix."""
    bench = str(row.get("bench") or "")
    cands = (["WCXY_WCA1"] if row.get("formation_blueox") == "WCXY" else []) + [bench, f"MID_{bench}"]
    return next((k for k in cands if k in groups), None)


def calendar_eur(eur: float, first_months: Sequence[float], F: Sequence[float]) -> float:
    """Uptime-free months x F(k), F held after its last month: sum_k<=K v_k F_k + (EUR - sum_k<=K v_k) F_K.
    `first_months` = the stick's first len(F) monthly volumes (month 1 first)."""
    k = min(len(first_months), len(F))
    if k == 0:
        return float(eur)
    head = sum(float(v) * float(f) for v, f in zip(first_months[:k], F[:k], strict=True))
    return head + (float(eur) - sum(float(v) for v in first_months[:k])) * float(F[k - 1])


def fetch(conn: Any, ids: Sequence[int]) -> dict[int, dict[str, Any]]:
    """Record-run rows of `ids` (read-only): one dict per stick with the `_COLS` fields + `eur_calendar` (None when the
    stick has no forecast or the run publishes no F for its group) + `calendar_group`."""
    ids = sorted({int(i) for i in ids})
    if not ids:
        return {}
    with conn.cursor() as cur:
        cur.execute(_SQL, {"ids": ids})
        rows = {int(r[0]): dict(zip(_COLS, r, strict=True)) for r in cur.fetchall()}
        runs = sorted({int(r["run_id"]) for r in rows.values()})
        cur.execute(_F_SQL, {"runs": runs})
        groups = {int(run): ((cf or {}).get("by_bench") or {}) for run, cf in cur.fetchall()}
        fc = [i for i, r in rows.items() if r["eur"] is not None]
        k_max = max((len((g.get("oil") or {}).get("F") or []) for gs in groups.values() for g in gs.values()), default=0)
        months: dict[int, dict[int, float]] = {}
        if fc and k_max:
            cur.execute(_MONTH_SQL, {"ids": fc, "k": k_max})
            for loc, k, v in cur.fetchall():
                months.setdefault(int(loc), {})[int(k)] = float(v)
    for i, r in rows.items():
        r["eur_calendar"] = r["calendar_group"] = None
        if r["eur"] is None:
            continue
        gs = groups.get(int(r["run_id"])) or {}
        key = factor_key(r, gs)
        F = ((gs.get(key) or {}).get("oil") or {}).get("F") if key else None
        m = months.get(i) or {}
        if F and all(k in m for k in range(1, len(F) + 1)):
            r["calendar_group"] = key
            r["eur_calendar"] = calendar_eur(float(r["eur"]), [m[k] for k in range(1, len(F) + 1)], F)
    return rows


def _per_kft(eur: float, lateral_ft: float) -> float | None:
    return eur / lateral_ft * 1000.0 if lateral_ft > 0 else None


def unit_reading(locations: Sequence[Mapping[str, Any]], rows: Mapping[int, Mapping[str, Any]],
                 tc_eur_kft: float | None) -> dict[str, Any] | None:
    """One unit x bench: its kept BOX sticks against the record run. None when the unit holds no BOX stick.
    Lateral-weighted per-1,000-ft values over the sticks with a forecast; `vs_tc` compares the CALENDAR reading with
    the curve of record (None when either is missing)."""
    ids = box_ids(locations)
    if not ids:
        return None
    sticks, classes = [], {}
    for loc in locations:
        if loc.get("src") != SRC_BOX:
            continue
        r = rows.get(int(loc["id"]))
        cov = NO_ROW if r is None else str(r["coverage"])
        classes[cov] = classes.get(cov, 0) + 1
        has = r is not None and cov in FORECAST and r.get("eur") is not None
        lat = float(r["completed_lateral_ft"]) if r is not None and r.get("completed_lateral_ft") else None
        sticks.append({
            "id": int(loc["id"]), "name": loc.get("name"), "coverage": cov,
            "completed_lateral_ft": lat,
            "eur_bbl": float(r["eur"]) if has else None,
            "eur_per_1000ft": _per_kft(float(r["eur"]), lat) if has and lat else None,
            "eur_calendar_per_1000ft": (_per_kft(float(r["eur_calendar"]), lat)
                                        if has and lat and r.get("eur_calendar") is not None else None),
            "prox_factor": float(r["prox_factor"]) if has and r.get("prox_factor") is not None else None,
            "n_parents": int(r["n_parents_total"]) if r is not None and r.get("n_parents_total") is not None else None,
            "outcome": r.get("outcome") if r is not None else None,
            "n_analogs": int(r["n_analogs"]) if r is not None and r.get("n_analogs") is not None else None,
            "radius_mi": float(r["radius_mi"]) if r is not None and r.get("radius_mi") is not None else None,
        })
    fc = [s for s in sticks if s["eur_bbl"] is not None and s["completed_lateral_ft"]]
    lat_sum = sum(s["completed_lateral_ft"] for s in fc)
    eur_kft = sum(s["eur_bbl"] for s in fc) / lat_sum * 1000.0 if lat_sum else None
    cal = [s for s in fc if s["eur_calendar_per_1000ft"] is not None]
    cal_lat = sum(s["completed_lateral_ft"] for s in cal)
    # the calendar reading stands only when every forecast stick has one: a partial sum would be a different population
    cal_kft = (sum(s["eur_calendar_per_1000ft"] * s["completed_lateral_ft"] for s in cal) / cal_lat
               if cal and len(cal) == len(fc) else None)
    pf = [s["prox_factor"] for s in fc if s["prox_factor"] is not None]
    first = next((rows[i] for i in ids if i in rows), None)
    return {
        "run_id": int(first["run_id"]) if first else None,
        "data_through": str(first["data_through"]) if first else None,
        "n_locations": len(locations), "n_box": len(ids), "n_generated": len(locations) - len(ids),
        "n_forecast": len(fc), "classes": dict(sorted(classes.items())),
        "eur_per_1000ft": eur_kft, "eur_calendar_per_1000ft": cal_kft,
        "prox_factor_range": [min(pf), max(pf)] if pf else None,
        "tc_oil_eur_per_1000ft": tc_eur_kft,
        "vs_tc": (cal_kft / tc_eur_kft - 1.0) if cal_kft is not None and tc_eur_kft else None,
        "sticks": sticks,
    }


def bench_reading(conn: Any, B: Mapping[str, Any]) -> dict[str, Any] | None:
    """`B["box_record"]`: every unit of the bench that holds a kept BOX stick -> `unit_reading`. None when no unit does
    (the bench is all generated rows, or has no locations)."""
    units = B.get("units") or {}
    ids = [i for ub in units.values() for i in box_ids(ub.get("locations") or [])]
    if not ids:
        return None
    rows = fetch(conn, ids)
    tc_of = {lb: ((G.get("tc_preview") or {}).get("oil") or {}).get("eur_per_unit")
             for G in B.get("tc_groups") or [] for lb in G.get("units") or []}
    out = {}
    for lb, ub in units.items():
        r = unit_reading(ub.get("locations") or [], rows, tc_of.get(lb))
        if r is not None:
            out[lb] = r
    return {"units": out}
