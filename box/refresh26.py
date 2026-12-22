"""BOX refresh of December 2026: what a stick's forecast is made of, and the calibration that closes it. Pure, no database.

    forecast = cohort x lateral x proximity x calibration            (Michael, 2026-12-19 and 2026-12-22)

  cohort       the P50 curve of the stick's analog wells, per 1,000 ft, uptime-free (box/production.fit_location, unchanged)
  lateral      completed lateral / 1,000 x the Cui translation where the selection rules translate (box/analog.lateral_multiplier)
  proximity    F_rule of the D150 curve of the basin, WITHOUT its level. Oil = F_rule; gas = F_rule ^ 0.5 in the Delaware, none in
               the Midland (measured 2026-12-21, approved 2026-12-22)
  calibration  one factor per basin, bench and stream: recent wells' actual / (cohort x lateral x F(k) x proximity). It replaces the
               walk-forward haircut, the D150 level, the planned Midland 0.94 and the validated / provisional tier. Oil = column `C`
               of the table (12-month ratio x same-well drift to 24 x to 36), gas = column `C24` (held at 24 months); no cap, no
               threshold. One flat multiplier on every month: past the last measured horizon the CUMULATIVE factor is held, so the
               rate factor is the same number and the forecast never steps.

The calibration is measured against forecasts that carry the fold's calendar factor F(k), so it is a pair with F(k): what a third
party can check is the product ("recent wells delivered X % of the uptime-free analog curve"). BOX still delivers uptime-free
volumes (D63); F(k) is published with the run, never applied here.

The calibration lives in its OWN block of the method pack (`calibration_block`), apart from the method block. For the Midland
that matters: the 2028 prospective test (box/prospective21, frozen 2026-11-03) checks the record run's method against the method
step 23 shipped. `diff_vs_21d` lists exactly where a record built here departs from it; tests pin that list.
"""

from __future__ import annotations

import csv
import hashlib
import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from box import basin as bsn
from box import prox_cont as pc
from box import record23 as rc
from box import step21 as st21

NAME = "refresh_2026_12"
ROOT = Path(__file__).resolve().parents[1]
DOCS = Path("docs") / "box" / "refresh-2026-12"
CAL_FILE = DOCS / "calibration_2026-12-21.csv"  # the table approved 2026-12-22 (runs/refresh_2026-12/calibration_2026-12-21)
CAL_SHA256 = "cf0bd22bec861fdfc43ede85e9c1eaab30f9f22f4b617c3c29bba7d6a5e0c312"
CAL_COLUMN = {"oil": "C", "gas": "C24"}  # approved 2026-12-22: oil as measured through 36 months, gas held at 24
GAS_PROX_EXPONENT = {bsn.DELAWARE: 0.5, bsn.MIDLAND: 0.0}  # F_gas = F_oil ^ g; 0 = no gas proximity
POOL_DIRS = {bsn.DELAWARE: "docs/box/pool-live-2026-12-19", bsn.MIDLAND: "docs/box/pool-live-midland-2026-12-19"}
STREAMS = ("oil", "gas")
TERMS = ("cohort", "lateral", "proximity", "calibration")
HAIRCUT_NONE = ("none (refresh 2026-12: no walk-forward haircut; one calibration per bench is applied after proximity. "
                "Months here = the uptime-free analog P50 x lateral)")
TIER = "calibrated"  # the validated / provisional tier is retired with the haircut it described
FLAG = "BOX refresh 2026-12: forecast = analog cohort x lateral x proximity x bench calibration (each term stored with the stick)"


def sha256_text(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def calibration(path: Path | None = None, check: bool = True) -> dict[tuple[str, str, str], dict[str, Any]]:
    """(basin, bench, stream) -> the factor of record and what it was measured on. `path` None = the committed table, whose
    digest is checked; another path (a re-measure) is read as given."""
    p = ROOT / CAL_FILE if path is None else Path(path)
    if path is None and check and sha256_text(p) != CAL_SHA256:
        raise ValueError(f"{CAL_FILE}: the calibration table is not the one approved 2026-12-22 (sha256 differs)")
    out: dict[tuple[str, str, str], dict[str, Any]] = {}
    with open(p, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            s = r["stream"]
            f = float(r[CAL_COLUMN[s]])
            if not (math.isfinite(f) and 0.3 < f < 2.0):
                raise ValueError(f"calibration {r['basin']} {r['bench']} {s}: {f!r} is not a usable factor")
            out[(r["basin"], r["bench"], s)] = {
                "factor": f, "column": CAL_COLUMN[s], "wells_12": int(r["n12"]), "wells_24": int(r["n24"]), "wells_36": int(r["n36"]),
                "ratio_12": float(r["cal12"]), "ratio_12_p5_p95": [float(r["lo12"]), float(r["hi12"])],
                "drift_12_24": float(r["drift_12_24"]), "drift_24_36": float(r["drift_24_36"]),
                "held_from_month": int(r["last_horizon"]) if s == "oil" else 24,
                "fold_calendar_factor_12": float(r["Fk12"]), "fold_calendar_factor_24": float(r["Fk24"])}
    return out


def factor(cal: Mapping[tuple[str, str, str], Mapping[str, Any]], basin: str, bench: str, stream: str) -> float:
    """The bench's factor; a bench without one is refused (never a silent 1.0)."""
    try:
        return float(cal[(basin, bench, stream)]["factor"])
    except KeyError:
        raise ValueError(f"no {stream} calibration for {basin} {bench}") from None


def proximity(basin: str, f_rule: float) -> dict[str, float]:
    """The proximity term per stream from the stick's D150 F_rule (no level)."""
    f = float(f_rule)
    if not 0.0 < f <= 1.0 + 1e-12:
        raise ValueError(f"F_rule {f!r} outside (0, 1]")
    return {"oil": f, "gas": f ** GAS_PROX_EXPONENT[basin]}


def apply(months_raw: Any, prox: float, cal: float) -> np.ndarray:
    """Monthly volumes after proximity and calibration: one flat multiplier (module docstring)."""
    return np.asarray(months_raw, float) * (float(prox) * float(cal))


def terms(eur_raw: float, lateral_mult: float, lateral_ft: float, prox: float, cal: float) -> dict[str, float]:
    """The four terms of one stream of one stick, and their product. cohort = EUR per 1,000 ft of the analog P50;
    lateral = the multiplier (lateral / 1,000 x translation), `translation` shown apart."""
    cohort = float(eur_raw) / float(lateral_mult)
    return {"cohort_per_kft": cohort, "lateral": float(lateral_mult), "translation": float(lateral_mult) / (float(lateral_ft) / 1000.0),
            "proximity": float(prox), "calibration": float(cal), "eur": cohort * float(lateral_mult) * float(prox) * float(cal)}


def calibration_block(basin: str, cal: Mapping[tuple[str, str, str], Mapping[str, Any]] | None = None, source: str | None = None) -> dict[str, Any]:
    """The calibration's own block of the method pack (forecast_run.disclosure["calibration_26"] at a store)."""
    cal = calibration() if cal is None else cal
    rows = {b: {s: dict(cal[(basin, b, s)]) for s in STREAMS} for (bb, b, s0) in sorted(cal) if bb == basin and s0 == "oil"}
    return {
        "name": NAME, "basin": basin, "decided": "Michael 2026-12-19 (one calibration per bench) and 2026-12-22 (\"Approve all three\")",
        "replaces": ["walk-forward haircut (D58 / D62 / D92 / D102)", "D150 level", "Midland 0.94 level factor (planned, never shipped)",
                     "validated / provisional tier (D105 / D151)"],
        "rule": {"oil": "12-month ratio of sums on the 2022-2024 cutoffs x same-well drift 12 -> 24 x 24 -> 36 (the last only with >= 30 wells)",
                 "gas": "the same, held at 24 months", "ratio": "actual / (cohort x lateral x fold F(k) x proximity), tuning wells",
                 "cap": None, "threshold": None, "application": "one flat multiplier on every month (cumulative factor held)"},
        "pair": "measured against forecasts carrying the fold's calendar factor F(k): quote the factor with F(k), never alone",
        "gas_proximity_exponent": GAS_PROX_EXPONENT[basin],
        "table": source or CAL_FILE.as_posix(), "table_sha256": CAL_SHA256 if source is None else None, "factors": rows}


def method_block(basin: str) -> dict[str, Any]:
    """The method block of a run built here (no calibration in it: that is `calibration_block`)."""
    m, rule = rc.d150(basin)
    g = GAS_PROX_EXPONENT[basin]
    return {
        "name": NAME, "basin": basin,
        "base": ({"definition": "box/step21.DEFINITION revision 8", "digest": st21.DIGEST, "selection": st21.SELECTION,
                  "translate_range_ft": [st21.RULES.translate_range[0], "inf"]} if basin == bsn.MIDLAND else
                 {"definition": "D121 r2 selection (box/production16)", "selection": "box_v2s_r2"})
                | {"df_terminal": bsn.df_terminal(basin), "volumes": "uptime_free (D63)",
                   "analog_lists": POOL_DIRS[basin], "analog_lists_note": "live bench tags (box/pool_live), passed as an argument; box/step21.POOL_DIR is unchanged"},
        "proximity": {"decision": "D150 curve, level not applied", "module": "box/prox_cont.py", "digest": pc.DIGEST,
                      "curve": {"rule": rule, "f_min": m.curve.f_min, "d50_ft": m.curve.d50, "k": m.curve.k, "a_below": m.a_below, "a_above": m.a_above,
                                "level": 1.0, "level_d150_not_applied": m.level},
                      "streams": ["oil", "gas"] if g else ["oil"], "gas_exponent": g,
                      "refusals": "precedent / package / pattern / spacing refusals stand only for a stick with a producer near it "
                                  f"(own level <= {rc.NEAR_OWN_FT[0]:.0f} ft vertically and <= {rc.NEAR_OWN_FT[1]:.0f} ft sideways, or the zone "
                                  f"<= {rc.NEAR_ZONE_FT[0]:.0f} ft and <= {rc.NEAR_ZONE_FT[1]:.0f} ft); a stick refused for farther producers only is forecast"},
        "haircut": "none",
        "tiers": "none (retired with the haircut)",
        "local_precedent": "flag only (box/precedent_flag): never changes a forecast or an outcome",
        "streams_shipped": {"oil": "cohort x lateral x F_rule x bench calibration",
                            "gas": "cohort x lateral x F_rule ^ 0.5 x bench calibration" if g else "cohort x lateral x bench calibration",
                            "water": "D107 ratio on the raw cohort x lateral oil (D108), unchanged"},
    }


def as_step23_block() -> dict[str, Any]:
    """The Midland method of this refresh written in the shape box/record23.check_method reads, so the comparison with the frozen
    2028 test is made by the test's own checker."""
    m, rule = rc.d150(bsn.MIDLAND)
    c = rc.gate_24a()
    g = rc.midland_groups()
    b = method_block(bsn.MIDLAND)
    return {"basin": bsn.MIDLAND,
            "base": {"digest": st21.DIGEST, "frozen_sha": rc.gate_21b()["frozen_sha"]},
            "proximity": {"digest": pc.DIGEST, "frozen_sha": c["frozen_sha"], "streams": b["proximity"]["streams"],
                          "curve": {"rule": rule, "f_min": m.curve.f_min, "d50_ft": m.curve.d50, "k": m.curve.k, "a_below": m.a_below,
                                    "a_above": m.a_above, "level": 1.0}},
            "haircut": {"others": "none"},
            "tiers": {k: TIER for k in g}, "extents": {k: v["extent_id"] for k, v in g.items()},
            "streams_shipped": b["streams_shipped"]}


def diff_vs_21d() -> list[str]:
    """Where a Midland record built here departs from the method the 2028 prospective test is frozen on (empty = none)."""
    return rc.check_method(as_step23_block())
