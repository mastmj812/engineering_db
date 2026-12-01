"""Fault context for the dossier (config v19, `faults:`) — REPORTED, never selected on.

Michael 2026-12-01 (Snare): he overlays two Horne 2022 layers in anduin — basement faults
(Delaware Basin + Central Basin Platform) and shallow normal faults (a dissolution feature) —
and compares the wells that CROSS a trace with the wells that do not, to judge whether a
feature matters at the depth of interest. "Not in all cases." Snare WCB_2: the five cohort
wells crossing a basement trace had a median of 34,628 bbl per 1,000 ft against 65,686 for the
five that did not, and the curve blended both.

This module makes that read reproducible. Per layer, a lateral is
  crosses   it intersects a mapped trace
  near      no crossing, nearest trace within `near_ft`
  clear     everything else
Two outputs, mirroring the SWD section:
  unit_context    each planned stick's class + the unit roll-up (traces through the unit, the
                  nearest trace, and whether the nearest point is the trace's mapped END — a
                  drawn tip is an interpretation, the fault need not stop there)
  cohort_context  each cohort well's class beside its performance, and the split medians

Caveats the dossier states with it: the traces are 2-D map lines (the basement layer is drawn
at the Top Ellenburger, not at the landing depth); the split is uncontrolled (operator, vintage,
completion and location are not separated). Nothing here changes a cohort, a curve or a location.

Pure and DB-free: the layers are GeoJSON files in `dealintake/fault_layers`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pyproj
import shapely
from shapely import wkt as _wkt
from shapely.geometry import Point, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import nearest_points

LAYER_DIR = Path(__file__).resolve().parent / "fault_layers"
DEFAULTS: dict[str, Any] = {"enabled": True, "near_ft": 1000.0, "tip_ft": 50.0, "split_min_wells": 3, "split_flag_ratio": 0.8}
CLASSES = ("crosses", "near", "clear")
_FT_PER_M = 3.280839895
_TO_UTM13N = pyproj.Transformer.from_crs(4326, 32613, always_xy=True)


def to_ft(geom_lonlat: BaseGeometry) -> BaseGeometry:
    """lon/lat -> UTM 13N feet (the frame BOX and narvi measure in)."""
    return shapely.transform(geom_lonlat, lambda c: np.column_stack(_TO_UTM13N.transform(c[:, 0], c[:, 1])) * _FT_PER_M)


@dataclass
class Layer:
    key: str
    label: str
    note: str
    traces: list[dict[str, Any]]                       # properties + "geom" (UTM-13N feet)
    tree: Any = field(repr=False, default=None)

    def __post_init__(self) -> None:
        self.tree = shapely.STRtree([t["geom"] for t in self.traces]) if self.traces else None


def enabled(fcfg: dict[str, Any] | None) -> bool:
    return bool(fcfg) and bool(fcfg.get("enabled", DEFAULTS["enabled"])) and bool(fcfg.get("layers"))


def load(fcfg: dict[str, Any] | None, layer_dir: Path | None = None) -> tuple[list[Layer], list[str]]:
    """Layers listed under config `faults.layers` ([{key, label, file, note}]) -> (layers, problems).
    A missing or unreadable file is a stated problem, never a silent skip and never fatal."""
    layers: list[Layer] = []
    problems: list[str] = []
    if not enabled(fcfg):
        return layers, problems
    base = layer_dir or LAYER_DIR
    for spec in fcfg.get("layers") or []:
        path = base / str(spec["file"])
        try:
            fc = json.loads(path.read_text(encoding="utf-8"))
            geoms = [shape(f["geometry"]) for f in fc["features"]]
            props = [dict(f.get("properties") or {}) for f in fc["features"]]
        except Exception as e:  # noqa: BLE001 — any failure = that layer unavailable, by design
            problems.append(f"{spec.get('label') or spec.get('key')}: {path.name} unreadable ({type(e).__name__}: {e})")
            continue
        traces = [{**p, "geom": to_ft(g)} for p, g in zip(props, geoms, strict=True) if not g.is_empty]
        layers.append(Layer(str(spec["key"]), str(spec.get("label") or spec["key"]), str(spec.get("note") or ""), traces))
    return layers, problems


def _trace_brief(t: dict[str, Any]) -> dict[str, Any]:
    return {k: t.get(k) for k in ("name", "strike_deg", "throw", "confidence", "source", "basis")}


def read(layer: Layer, geom_ft: BaseGeometry, fcfg: dict[str, Any]) -> dict[str, Any]:
    """One geometry (UTM-13N feet) against one layer: class, the traces it crosses, the nearest
    trace with its distance, and whether the nearest point on that trace is its mapped end."""
    near_ft = float(fcfg.get("near_ft", DEFAULTS["near_ft"]))
    tip_ft = float(fcfg.get("tip_ft", DEFAULTS["tip_ft"]))
    if layer.tree is None or geom_ft is None or geom_ft.is_empty:
        return {"class": "clear", "crosses": [], "nearest": None}
    crossing = sorted({layer.traces[int(i)]["name"] or f"#{int(i)}" for i in layer.tree.query(geom_ft, predicate="intersects")})
    t = layer.traces[int(layer.tree.nearest(geom_ft))]
    dist = float(geom_ft.distance(t["geom"]))
    _, on_trace = nearest_points(geom_ft, t["geom"])
    ends = [Point(c) for part in getattr(t["geom"], "geoms", [t["geom"]]) for c in (part.coords[0], part.coords[-1])]
    # a mapped end only matters close by: beyond 3 x near_ft the tag is noise
    at_tip = 0 < dist <= 3.0 * near_ft and min(on_trace.distance(e) for e in ends) <= tip_ft
    cls = "crosses" if crossing else "near" if dist <= near_ft else "clear"
    return {"class": cls, "crosses": crossing,
            "nearest": {**_trace_brief(t), "dist_ft": round(dist), "at_mapped_end": bool(at_tip)}}


def unit_context(layers: list[Layer], unit_geom: BaseGeometry, locations: list[dict[str, Any]],
                 fcfg: dict[str, Any]) -> dict[str, Any] | None:
    """Proximity layer for one (unit x bench): every planned stick classed per fault layer, plus the
    unit roll-up. `locations` = evaluate's locations ({id, wkt lon/lat}); unit_geom lon/lat."""
    if not layers:
        return None
    unit_ft = to_ft(unit_geom)
    sticks_ft = [(loc["id"], to_ft(_wkt.loads(loc["wkt"]))) for loc in locations]
    out: dict[str, Any] = {}
    for ly in layers:
        sticks = [{"id": sid, **read(ly, g, fcfg)} for sid, g in sticks_ft]
        through = sorted({ly.traces[int(i)]["name"] for i in ly.tree.query(unit_ft, predicate="intersects")}) if ly.tree else []
        nearest = min((s["nearest"] for s in sticks if s["nearest"]), key=lambda n: n["dist_ft"], default=None)
        out[ly.key] = {
            "label": ly.label, "n_sticks": len(sticks),
            **{f"n_{c}": sum(1 for s in sticks if s["class"] == c) for c in CLASSES},
            "traces_through_unit": through, "nearest": nearest,
            "near_ft": float(fcfg.get("near_ft", DEFAULTS["near_ft"])), "sticks": sticks,
        }
    return out


def _perf(w: dict[str, Any]) -> float | None:
    for k in ("anduin_oil_eur_per_1000ft", "eur_per_1000ft"):
        v = w.get(k)
        if v is not None:
            return float(v)
    return None


def _median(vals: list[float]) -> float | None:
    s = sorted(vals)
    if not s:
        return None
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def cohort_context(layers: list[Layer], cohort: list[dict[str, Any]], sticks_wkt: dict[str, str],
                   fcfg: dict[str, Any]) -> dict[str, Any] | None:
    """Evidence layer: every cohort well's fault class beside its performance, per layer, with the
    split medians. A well with no lateral geometry is not classed (a midpoint cannot cross a line)
    and is counted as `no_geometry`."""
    if not layers:
        return None
    out: dict[str, Any] = {"perf_metric": "anduin oil EUR/1,000 ft"
                           if any(w.get("anduin_oil_eur_per_1000ft") is not None for w in cohort)
                           else "Novi EUR/1,000 ft (screen)", "layers": {}}
    geoms = {w["api10"]: to_ft(_wkt.loads(sticks_wkt[w["api10"]])) for w in cohort if sticks_wkt.get(w["api10"])}
    for ly in layers:
        rows = []
        for w in cohort:
            g = geoms.get(w["api10"])
            if g is None:
                continue
            r = read(ly, g, fcfg)
            rows.append({"api10": w["api10"], "well_name": w.get("well_name"), "bench": w.get("bench"),
                         "tvd_ft": w.get("tvd_ft"), "dist_ft": w.get("dist_ft"), "perf_per_1000ft": _perf(w), **r})
        by = {c: [r["perf_per_1000ft"] for r in rows if r["class"] == c and r["perf_per_1000ft"] is not None] for c in CLASSES}
        not_crossing = by["near"] + by["clear"]
        out["layers"][ly.key] = {
            "label": ly.label, "note": ly.note, "n": len(rows), "no_geometry": len(cohort) - len(rows),
            **{f"n_{c}": sum(1 for r in rows if r["class"] == c) for c in CLASSES},
            **{f"median_{c}": _median(by[c]) for c in CLASSES},
            "median_not_crossing": _median(not_crossing), "n_not_crossing_scored": len(not_crossing),
            "n_crosses_scored": len(by["crosses"]), "near_ft": float(fcfg.get("near_ft", DEFAULTS["near_ft"])),
            "wells": rows,
        }
    return out


def flags(group: dict[str, Any] | None, units: dict[str, dict[str, Any] | None], fcfg: dict[str, Any]) -> list[str]:
    """At most one flag per layer for the cohort (only when both sides hold `split_min_wells` and
    the crossing median is at or below `split_flag_ratio` x the rest, or above its inverse) and one
    for the planned sticks (crossing, near, or beside a mapped end). Screen language: reported."""
    out: list[str] = []
    n_min = int(fcfg.get("split_min_wells", DEFAULTS["split_min_wells"]))
    ratio = float(fcfg.get("split_flag_ratio", DEFAULTS["split_flag_ratio"]))
    for ly in ((group or {}).get("layers") or {}).values():
        a, b = ly.get("median_crosses"), ly.get("median_not_crossing")
        if a is None or b is None or not b or ly["n_crosses_scored"] < n_min or ly["n_not_crossing_scored"] < n_min:
            continue
        r = a / b
        if r <= ratio or r >= 1.0 / ratio:
            out.append(f"fault evidence ({ly['label']}): {ly['n_crosses']} of {ly['n']} cohort wells cross a mapped trace — "
                       f"median {a:,.0f} vs {b:,.0f} per 1,000 ft for the {ly['n_not_crossing_scored']} that do not "
                       f"({r:.2f}x). The curve blends both; uncontrolled (operator / vintage / location not separated) "
                       "— reviewer decides which population the sticks belong to")
    for label, u in units.items():
        for ly in (u or {}).values():
            n = ly.get("nearest")
            if ly["n_crosses"]:
                names = sorted({c for s in ly["sticks"] for c in s["crosses"]})
                out.append(f"faults ({ly['label']}): {label} — {ly['n_crosses']} of {ly['n_sticks']} planned stick(s) cross "
                           f"{', '.join(names)}")
            elif ly["n_near"] and n:
                out.append(f"faults ({ly['label']}): {label} — no stick crosses a trace; {ly['n_near']} of {ly['n_sticks']} "
                           f"within {ly['near_ft']:,.0f} ft (nearest {n['name']} {n['dist_ft']:,.0f} ft"
                           + (", at the trace's MAPPED END: the drawn tip is an interpretation, the fault may continue"
                              if n["at_mapped_end"] else "") + ")")
            elif n and n["at_mapped_end"]:
                out.append(f"faults ({ly['label']}): {label} — sticks clear, but {n['name']} ends {n['dist_ft']:,.0f} ft away "
                           "(mapped end: an interpretation)")
    return out


# ----------------------------------------------------------------------------
# Rows for the dossier (markdown + html share them)
# ----------------------------------------------------------------------------
def read_text(r: dict[str, Any]) -> str:
    """One lateral's read on one layer, in words: 'crosses NAME', 'near NAME 269 ft', 'clear (4,107 ft)'."""
    n = r.get("nearest")
    if r["class"] == "crosses":
        return "crosses " + ", ".join(r["crosses"])
    if not n:
        return "clear"
    if r["class"] == "near":
        return f"near {n['name']} {n['dist_ft']:,.0f} ft" + (" (mapped end)" if n["at_mapped_end"] else "")
    return f"clear ({n['dist_ft']:,.0f} ft" + (", mapped end" if n["at_mapped_end"] else "") + ")"


UNIT_HEADERS = ["Unit", "Layer", "Sticks crossing / near / clear", "Traces through the unit", "Nearest trace to a stick",
                "Distance ft", "Strike", "Confidence", "Basis"]


def unit_rows(units: dict[str, dict[str, Any] | None], name: dict[str, str] | None = None) -> list[list[Any]]:
    rows: list[list[Any]] = []
    for label, u in units.items():
        for ly in (u or {}).values():
            n = ly.get("nearest") or {}
            rows.append([(name or {}).get(label, label), ly["label"], f"{ly['n_crosses']} / {ly['n_near']} / {ly['n_clear']}",
                         ", ".join(ly["traces_through_unit"]) or "none",
                         (n.get("name") or "—") + (" (its mapped end)" if n.get("at_mapped_end") else ""),
                         "—" if n.get("dist_ft") is None else f"{n['dist_ft']:,.0f}",
                         f"{n['strike_deg']:.0f}°" if n.get("strike_deg") else "—",   # 0 = not given in the source
                         n.get("confidence") or "—", n.get("basis") or n.get("source") or "—"])
    return rows


def split_rows(group: dict[str, Any]) -> list[list[Any]]:
    """Layer x class: wells and the median performance — the read Michael makes by eye in anduin."""
    rows: list[list[Any]] = []
    for ly in group["layers"].values():
        for c, lab in (("crosses", "crosses a trace"), ("near", f"near (<= {ly['near_ft']:,.0f} ft, no crossing)"),
                       ("clear", "clear")):
            rows.append([ly["label"], lab, ly[f"n_{c}"], ly[f"median_{c}"]])
        rows.append([ly["label"], "all not crossing", ly["n_near"] + ly["n_clear"], ly["median_not_crossing"]])
    return rows


def well_rows(group: dict[str, Any]) -> tuple[list[str], list[list[Any]]]:
    """One row per cohort well, one column per layer. Layers where no well crosses or is near are
    left out of the columns (stated by the caller)."""
    shown = [k for k, ly in group["layers"].items() if ly["n_crosses"] or ly["n_near"]]
    if not shown:
        return [], []
    by: dict[str, dict[str, Any]] = {}
    for k in shown:
        for r in group["layers"][k]["wells"]:
            by.setdefault(r["api10"], {"base": r})[k] = r
    order = {"crosses": 0, "near": 1, "clear": 2}
    wells = sorted(by.values(), key=lambda w: (min(order[w[k]["class"]] for k in shown if k in w),
                                               w["base"].get("dist_ft") is None, w["base"].get("dist_ft") or 0.0))
    headers = ["Well", "api10", "Tag", "TVD ft", group["perf_metric"]] + [group["layers"][k]["label"] for k in shown]
    rows = [[w["base"].get("well_name"), w["base"]["api10"], w["base"].get("bench") or "—",
             None if w["base"].get("tvd_ft") is None else f"{float(w['base']['tvd_ft']):,.0f}",
             None if w["base"].get("perf_per_1000ft") is None else f"{w['base']['perf_per_1000ft']:,.0f}"]
            + [read_text(w[k]) if k in w else "—" for k in shown] for w in wells]
    return headers, rows
