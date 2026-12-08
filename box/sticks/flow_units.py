"""Flow-unit (adjacent-bench) density: pure arithmetic, no database -- docs/box_sticks/flow-units-2026-12-08.

The BOX stick generator sets density one bench at a time. These functions measure the COMBINED density of several
benches (or of a TVD window) in one DSU cross-section, for drilled wells and for BOX sticks alike, so the two can be
compared. Unit of count = one lateral (a U-turn stick is two laterals). Distances in feet.

Density is laterals per 5,280 ft of DEVELOPED width, not of DSU width: a half-developed DSU still shows the density
its operator drilled. Developed width = lateral span of the slots plus one mean slot gap (so n evenly spaced wells at
spacing s read 5,280 / s whatever n is, and a vertical stack of two rows reads twice one row).
"""

from __future__ import annotations

import numpy as np

FT_PER_MI = 5280.0
SLOT_FT = 300.0          # laterals closer than this across the section share a slot (thresholds.yaml planned_spacing.same_slot_ft)
MIN_SLOTS = 3            # fewer slots than this is not a density
MIN_WIDTH_FT = 2640.0    # a density must be shown over at least half a section
CAMPAIGN_DAYS = 365      # co-developed = first production within 12 months of the campaign's first well (phase 2a CODEV_DAYS)
WINDOWS_FT = (150.0, 300.0, 450.0, 600.0)


def axial_mean_deg(az_deg: np.ndarray) -> float:
    """Mean of axial bearings in [0, 180): double the angle, average, halve (CLAUDE.md rule 16)."""
    a = np.radians(2.0 * np.asarray(az_deg, float))
    if not len(a):
        return float("nan")
    return float(np.degrees(np.arctan2(np.sin(a).mean(), np.cos(a).mean())) / 2.0 % 180.0)


def axial_diff_deg(a: np.ndarray, b: float) -> np.ndarray:
    d = np.abs(np.asarray(a, float) - b) % 180.0
    return np.minimum(d, 180.0 - d)


def offsets_ft(x: np.ndarray, y: np.ndarray, x0: float, y0: float, az_deg: float, ft_per_unit: float) -> np.ndarray:
    """Signed distance across the section (perpendicular to bearing az_deg) from (x0, y0). The sign is arbitrary here:
    densities use only differences."""
    t = np.radians(az_deg)
    return ((np.asarray(x, float) - x0) * np.cos(t) - (np.asarray(y, float) - y0) * np.sin(t)) * ft_per_unit


def n_slots(x_ft: np.ndarray, tol_ft: float = SLOT_FT) -> int:
    x = np.sort(np.asarray(x_ft, float))
    return 0 if not len(x) else int(1 + (np.diff(x) > tol_ft).sum())


def developed_width_ft(x_ft: np.ndarray) -> float:
    """Span of the slots plus one mean slot gap; NaN below MIN_SLOTS slots or MIN_WIDTH_FT."""
    x = np.asarray(x_ft, float)
    k = n_slots(x)
    if k < MIN_SLOTS:
        return float("nan")
    w = float(x.max() - x.min()) * k / (k - 1)
    return w if w >= MIN_WIDTH_FT else float("nan")


def wps(x_ft: np.ndarray) -> float:
    """Laterals per section of developed width; NaN when the laterals do not show a density."""
    w = developed_width_ft(x_ft)
    return float("nan") if not np.isfinite(w) else len(x_ft) * FT_PER_MI / w


def window_max(x_ft: np.ndarray, z_ft: np.ndarray, height_ft: float) -> tuple[float, float, int]:
    """Highest density inside any TVD window of the given height: (wps, window top ft, laterals). NaN wps when no
    window shows a density."""
    x, z = np.asarray(x_ft, float), np.asarray(z_ft, float)
    best = (float("nan"), float("nan"), 0)
    for top in np.unique(z):
        m = (z >= top) & (z <= top + height_ft)
        v = wps(x[m])
        if np.isfinite(v) and not (v <= best[0]):
            best = (v, float(top), int(m.sum()))
    return best


def campaigns(fp_days: np.ndarray, window_days: int = CAMPAIGN_DAYS) -> np.ndarray:
    """Campaign number per well: wells in first-production order, a new campaign opens when a well comes on more than
    window_days after the campaign's FIRST well. NaN dates get -1."""
    d = np.asarray(fp_days, float)
    lab = np.full(len(d), -1)
    order = [i for i in np.argsort(d, kind="mergesort") if np.isfinite(d[i])]
    c, start = -1, -np.inf
    for i in order:
        if d[i] - start > window_days:
            c, start = c + 1, d[i]
        lab[i] = c
    return lab


def campaign_max_wps(x_ft: np.ndarray, lab: np.ndarray) -> float:
    """Highest density any single campaign shows."""
    x, lab = np.asarray(x_ft, float), np.asarray(lab)
    v = [wps(x[lab == c]) for c in np.unique(lab[lab >= 0])]
    v = [a for a in v if np.isfinite(a)]
    return max(v) if v else float("nan")


def excess_laterals(n_pool: int, width_ft: float, cap_wps: float) -> float:
    """Laterals above what cap_wps allows over the developed width; 0 when within the cap, NaN when not comparable."""
    if not (np.isfinite(width_ft) and np.isfinite(cap_wps)):
        return float("nan")
    return max(0.0, n_pool - cap_wps * width_ft / FT_PER_MI)


def independence_ratio(combined_wps: float, a_wps: float, b_wps: float) -> float:
    """Combined density drilled over the sum of the two benches' own densities: ~1 = the benches are developed
    independently (full credit each), ~0.5 = one flow unit (either, or the same total split)."""
    s = a_wps + b_wps
    return float("nan") if not (np.isfinite(combined_wps) and np.isfinite(s) and s > 0) else combined_wps / s


# ----------------------------------------------------------------------------
# Rule flow_unit_1 (docs/box_sticks/flow-units-2026-12-08/BARS.md)
# ----------------------------------------------------------------------------

RULE = "flow_unit_1"
RULE_WINDOW_FT = 300.0
RULE_TOL_LATERALS = 1.0     # a window is over when it holds at least this many laterals more than its cap allows
RULE_MIN_PRECEDENT = 5      # DSUs with a drilled density needed before a cap is read


def second_highest(v: list[float], rank: int = 2) -> float | None:
    """The cap statistic: the local maximum after dropping the single highest DSU (rank 2; rank 1 = the plain maximum,
    for sensitivity only). None below RULE_MIN_PRECEDENT."""
    v = sorted(a for a in v if np.isfinite(a))
    return None if len(v) < RULE_MIN_PRECEDENT else float(v[-rank])


def worst_window(code: np.ndarray, x: np.ndarray, z: np.ndarray, stick: np.ndarray, active: np.ndarray, cap_of, height_ft: float = RULE_WINDOW_FT) -> tuple[dict | None, int]:
    """The window with the largest excess over its cap among windows holding inventory sticks of >= 2 benches.
    cap_of(frozenset of bench codes) -> laterals per section, or None when there is no precedent. Returns (window or
    None, windows not judged for lack of precedent)."""
    best, unjudged = None, 0
    for top in np.unique(z[active]):
        m = active & (z >= top) & (z <= top + height_ft)
        if len(set(code[m & stick])) < 2:
            continue
        w = developed_width_ft(x[m])
        if not np.isfinite(w):
            continue
        cap = cap_of(frozenset(code[m]))
        if cap is None:
            unjudged += 1
            continue
        ex = excess_laterals(int(m.sum()), w, cap)
        if best is None or ex > best["excess"]:
            best = {"top_ft": float(top), "mask": m, "laterals": int(m.sum()), "width_ft": w, "cap_wps": cap, "wps": int(m.sum()) * FT_PER_MI / w, "excess": ex}
    return best, unjudged


def screen_dsu(code: np.ndarray, x: np.ndarray, z: np.ndarray, stick: np.ndarray, cap_of, weakness: dict[str, int],
               height_ft: float = RULE_WINDOW_FT, tol: float = RULE_TOL_LATERALS) -> tuple[list[dict], int, dict | None]:
    """Rule flow_unit_1 on one DSU's pool (inventory stick laterals + producers, all with a depth). Returns (one dict per
    bench row flagged, in order, windows never judged, the worst window left). Whole rows give way: every inventory
    stick of the bench with the fewest drilled wells nearby (weakness), ties to fewer laterals in the window, then deeper."""
    code, x, z, stick = np.asarray(code), np.asarray(x, float), np.asarray(z, float), np.asarray(stick, bool)
    active = np.ones(len(code), bool)
    out: list[dict] = []
    while True:
        win, unjudged = worst_window(code, x, z, stick, active, cap_of, height_ft)
        if win is None or win["excess"] < tol:
            return out, unjudged, win
        m = win["mask"]
        cands = sorted(set(code[m & stick]), key=lambda c: (weakness.get(c, 0), int((m & stick & (code == c)).sum()), -float(np.median(z[m & (code == c)]))))
        gone = cands[0]
        out.append({"bench": gone, "top_ft": win["top_ft"], "benches": "+".join(sorted(set(code[m]))), "laterals": win["laterals"], "wps": win["wps"],
                    "cap_wps": win["cap_wps"], "excess": win["excess"], "drilled_nearby": int(weakness.get(gone, 0))})
        active &= ~(stick & (code == gone))
