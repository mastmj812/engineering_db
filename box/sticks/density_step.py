"""The density step of a BOX record set: which bench rows give way where a DSU plans more than has been drilled. Pure, no database.

Runs between the forecasts of a candidate stick set and the record set: the record holds only the rows that survive, and nothing
downstream carries a density flag. Windows, caps, tolerance and the WCXY order are flow_unit_3's (box/sticks/flow_units); what is new is
WHICH row of an over-dense window goes. Settled by Michael 2026-12-16, blind cards 10 of 12:

  1. whole bench rows; thinning a row is a later version;
  2. Delaware WCXY gives way to BS3_S / WCA_1 in the window, as before;
  3. the target with the fewest wells within 5 miles gives way; inside a pair of substitutes (Delaware WCB_1 / WCB_2 / WCC, Midland
     WCB_2 / WCC) the lower oil EUR per ft goes when they are more than 5 % apart, else the one with fewer wells;
  4. unless the row about to go has at least 30 % better oil EUR per ft than another row of the window, on at least 10 wells of its
     own: then the lowest oil EUR per ft goes;
  5. put-back: a row a later drop made unnecessary comes back, best oil EUR per ft first.

No economics and no validated / provisional tier. Only sticks that carry a forecast take part: a row the precedent check refused
cannot push out one that would be forecast (Michael, refresh of December 2026).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from box.sticks import flow_units as fu

VERSION = "density_step_1"
CFG = fu.RULES["flow_unit_3"]
EUR_TIE = 0.05
BETTER, MIN_WELLS = 0.30, 10


@dataclass
class Dsu:
    """One DSU cross-section: a row per lateral, producers and forecast sticks together."""

    basin: str
    pad_id: int
    code: np.ndarray
    x: np.ndarray                                   # offset across the section, ft
    z: np.ndarray                                   # landing TVD, ft
    stick: np.ndarray                               # True = a candidate stick's leg, False = a producer
    cap_of: Callable[[frozenset], float | None]     # drilled laterals per section for a set of benches
    eur: Mapping[str, float]                        # oil EUR per ft of each candidate row
    wells: Mapping[str, int]                        # drilled wells within 5 miles, per bench
    targets: Mapping[str, frozenset] = field(default_factory=dict)


def lowest_eur(rows: Sequence[str], eur: Mapping[str, float], wells: Mapping[str, int], tie: float = 0.0) -> str:
    """Lowest oil EUR per ft; rows within `tie` of the lowest are settled by fewest wells."""
    lo = min(eur[r] for r in rows)
    near = [r for r in rows if (eur[r] - lo) <= tie * eur[r]]
    return min(near, key=lambda r: (wells.get(r, 0), eur[r], r))


def gives_way(rows: Sequence[str], d: Dsu) -> tuple[str, str]:
    """(bench, why) for one over-dense window holding the candidate rows `rows`."""
    tgt = lambda c: d.targets.get(c, frozenset([c]))
    t = min({tgt(r) for r in rows}, key=lambda t: (sum(d.wells.get(c, 0) for c in t), sorted(t)))
    pair = sorted(t & set(rows))
    a = lowest_eur(pair, d.eur, d.wells, EUR_TIE)
    why = "substitute_eur" if len(pair) > 1 else "least_drilled"
    if d.wells.get(a, 0) >= MIN_WELLS:
        worse = [r for r in rows if r != a and d.eur[a] >= (1 + BETTER) * d.eur[r]]
        if worse:
            return min(worse, key=lambda r: (d.eur[r], r)), "much_lower_eur"
    return a, why


def _worst(d: Dsu, gone: Sequence[str]) -> dict[str, Any] | None:
    w, _ = fu.worst_window(d.code, d.x, d.z, d.stick, ~(d.stick & np.isin(d.code, list(gone))), d.cap_of, fu.RULE_WINDOW_FT)
    return w if w is not None and w["excess"] >= CFG["tol"] else None


def step(d: Dsu) -> list[dict[str, Any]]:
    """The rows that give way, in order, each with the window that decided it; `put_back` marks the ones that return."""
    missing = sorted({c for c in d.code[d.stick] if not np.isfinite(d.eur.get(c, np.nan))})
    if missing:
        raise ValueError(f"DSU {d.pad_id}: candidate rows without an oil EUR: {missing}")
    out: list[dict[str, Any]] = []
    ylds = CFG["yields"].get(d.basin, {})
    while (w := _worst(d, [o["bench"] for o in out])) is not None:
        rows, present = sorted(set(d.code[w["mask"] & d.stick])), set(d.code[w["mask"]])
        forced = sorted(c for c in rows if present & set(ylds.get(c, ())))
        bench, why = (forced[0], "yields") if forced else gives_way(rows, d)
        out.append({"basin": d.basin, "pad_id": d.pad_id, "bench": bench, "why": why, "window": "+".join(sorted(present)), "top_tvd_ft": w["top_ft"], "laterals": w["laterals"],
                    "per_section": w["wps"], "cap_per_section": w["cap_wps"], "laterals_over": w["excess"], "oil_eur_ft": float(d.eur[bench]), "wells_5mi": int(d.wells.get(bench, 0)), "put_back": False})
    gone = [o["bench"] for o in out]
    for c in sorted(gone, key=lambda c: (-d.eur[c], c)):
        trial = [q for q in gone if q != c]
        if _worst(d, trial) is None:
            gone = trial
    for o in out:
        o["put_back"] = o["bench"] not in gone
    return out


def dropped(log: Sequence[Mapping[str, Any]]) -> set[str]:
    return {o["bench"] for o in log if not o["put_back"]}
