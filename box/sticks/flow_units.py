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

# Rule versions. flow_unit_1 failed its bars (STEP2.md); flow_unit_2 = BARS2.md: plain local maximum, 2 laterals over,
# substitute benches pooled into one target with an either/or flag.
RULES: dict[str, dict] = {
    "flow_unit_1": {"tol": 1.0, "rank": 2, "targets": False},
    "flow_unit_2": {"tol": 2.0, "rank": 1, "targets": True},
}
# flow_unit_3 (BARS3.md): the drilled precedent is read over 350 ft (the plan window stays 300 ft); Delaware WCXY
# gives way when BS3_S or WCA_1 is in the window; BS3_S / WCXY is no longer pooled; alternates only inside the window.
RULES["flow_unit_3"] = {
    "tol": 2.0, "rank": 1, "targets": True, "precedent_ft": 350.0,
    "substitutes": {"delaware": (("WCB_1", "WCB_2"), ("WCB_2", "WCC")), "midland": (("WCB_2", "WCC"),)},
    "yields": {"delaware": {"WCXY": ("BS3_S", "WCA_1")}},
    "alternates": {"delaware": {"WCXY": ("BS3_S",)}},
}
SUBSTITUTE_MAX_DZ_FT = 300.0     # median TVD gap of the pair
SUBSTITUTE_MIN_DSU = 30          # each bench must show a density in this many drilled DSUs
SUBSTITUTE_MAX_BOTH = 1.0 / 3.0  # DSUs developing both, over the smaller of the two counts
# The criterion applied to docs/box_sticks/flow-units-2026-12-08/pair_summary.csv (a test re-derives it).
SUBSTITUTES: dict[str, tuple[tuple[str, str], ...]] = {
    "delaware": (("BS3_S", "WCXY"), ("WCB_1", "WCB_2"), ("WCB_2", "WCC")),
    "midland": (("WCB_2", "WCC"),),
}
# Meets the criterion too, but was missed when BARS2.md listed the targets, so it is NOT in the scored rule. It would
# chain BS3_S + WCXY + WCA_1 into one target (STEP2B.md section 4). Michael's call.
SUBSTITUTE_HELD: dict[str, tuple[tuple[str, str], ...]] = {"delaware": (("BS3_S", "WCA_1"),)}


def substitute_pairs(rows) -> dict[str, tuple[tuple[str, str], ...]]:
    """Substitute pairs from step 1 pair-table rows (dicts: basin, a, b, dsu_a, dsu_b, dsu_both, dz_p50_ft)."""
    out: dict[str, list[tuple[str, str]]] = {}
    for r in rows:
        dz, na, nb, both = float(r["dz_p50_ft"]), int(r["dsu_a"]), int(r["dsu_b"]), int(r["dsu_both"])
        if np.isfinite(dz) and abs(dz) <= SUBSTITUTE_MAX_DZ_FT and min(na, nb) >= SUBSTITUTE_MIN_DSU and both <= SUBSTITUTE_MAX_BOTH * min(na, nb):
            out.setdefault(r["basin"], []).append((r["a"], r["b"]))
    return {b: tuple(sorted(v)) for b, v in out.items()}


def targets(pairs) -> dict[str, frozenset]:
    """bench -> its target (the chain of substitute pairs it belongs to). Benches in no pair are absent (own target)."""
    groups: list[set[str]] = []
    for a, b in pairs:
        hit = [g for g in groups if a in g or b in g]
        new = {a, b}.union(*hit) if hit else {a, b}
        groups = [g for g in groups if g not in hit] + [new]
    return {c: frozenset(g) for g in groups for c in g}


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
               height_ft: float = RULE_WINDOW_FT, tol: float = RULE_TOL_LATERALS, target_of: dict[str, frozenset] | None = None,
               yields: dict[str, tuple[str, ...]] | None = None, alternates: dict[str, tuple[str, ...]] | None = None) -> tuple[list[dict], int, dict | None]:
    """The rule on one DSU's pool (inventory stick laterals + producers, all with a depth). Returns (one dict per bench
    row flagged, in order, windows never judged, the worst window left). Whole rows give way: the target (a bench, or
    with target_of a set of substitute benches) with the fewest drilled wells nearby (weakness, summed over the
    target), ties to fewer stick laterals in the window, then deeper. Inside a target with several stick rows in the
    window the row with the least vertical standoff from the other targets' laterals goes (fewer laterals, then deeper,
    when there are none); the other rows are named as alternates. yields = bench -> benches it gives way to: when a
    stick row of that bench shares the window with any lateral of those benches it goes first, before any well count;
    alternates = bench -> stick rows of the window that may be named as its either/or."""
    code, x, z, stick = np.asarray(code), np.asarray(x, float), np.asarray(z, float), np.asarray(stick, bool)
    tgt = (lambda c: target_of.get(c, frozenset([c]))) if target_of else (lambda c: frozenset([c]))
    active = np.ones(len(code), bool)
    out: list[dict] = []
    while True:
        win, unjudged = worst_window(code, x, z, stick, active, cap_of, height_ft)
        if win is None or win["excess"] < tol:
            return out, unjudged, win
        m = win["mask"]
        rows_in = set(code[m & stick])

        def n_sticks(cs) -> int:
            return int((m & stick & np.isin(code, list(cs))).sum())  # noqa: B023

        def depth(cs) -> float:
            return float(np.median(z[m & np.isin(code, list(cs))]))  # noqa: B023

        t = min({tgt(c) for c in rows_in}, key=lambda t: (sum(weakness.get(c, 0) for c in t), n_sticks(t & rows_in), -depth(t), sorted(t)))
        rows_t = sorted(t & rows_in)
        others = z[m & ~np.isin(code, list(t))]

        def standoff(c: str) -> float:
            zc = float(np.median(z[m & stick & (code == c)]))  # noqa: B023
            return float(np.abs(others - zc).min()) if len(others) else float("inf")  # noqa: B023

        gone = min(rows_t, key=lambda c: (standoff(c), n_sticks([c]), -depth([c])))
        alt_rows = [a for a in rows_t if a != gone]
        in_win = set(code[m])
        forced = sorted(c for c in rows_in if c in (yields or {}) and in_win & set(yields[c]))
        if forced:
            gone = forced[0]
            alt_rows = [a for a in (alternates or {}).get(gone, ()) if a in rows_in]
        alts = []
        for a in alt_rows:
            m2 = m & ~(stick & (code == a))
            w2 = developed_width_ft(x[m2])
            cap2 = cap_of(frozenset(code[m2])) if np.isfinite(w2) else None
            clears = len(set(code[m2 & stick])) < 2 or cap2 is None or excess_laterals(int(m2.sum()), w2, cap2) < tol
            alts.append((a, bool(clears)))
        out.append({"bench": gone, "top_ft": win["top_ft"], "benches": "+".join(sorted(set(code[m]))), "laterals": win["laterals"], "wps": win["wps"],
                    "cap_wps": win["cap_wps"], "excess": win["excess"], "drilled_nearby": int(sum(weakness.get(c, 0) for c in tgt(gone))),
                    "alternate": "+".join(a for a, _ in alts), "alternate_clears": all(c for _, c in alts) if alts else None,
                    "yields_to": "+".join(sorted(in_win & set(yields[gone]))) if forced else ""})
        active &= ~(stick & (code == gone))
