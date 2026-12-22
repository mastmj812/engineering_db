"""Precedent check, version 2 (docs/box/precedent-v2/GATE1.md, approved 2026-12-17). Pure: frames and arrays in, decisions out.

Columns of a well or stick: basin, code, x, y (metres), ll (ft), dz (ft to the nearest zone parent, + = parent deeper), side (above / below /
both), fills (zone parents), own (an own-level producer within 1,400 ft), share (largest share alongside a zone parent), F (F_rule of the haircut).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from box import prox_cont as pc

ZONE_MIN_DV, ZONE_DV, ZONE_DH = 150.0, 550.0, 400.0
RADIUS_M, OFFSET_TOL, LATERAL_TOL = 10 * 1609.344, 100.0, 0.40
MIN_MONTHS, MIN_WELLS, MAX_WELLS = 6, 3, 20
STRONG_WELLS, STRONG_PADS, STRONG_CLEAN, STRONG_SPREAD = 5, 2, 0.5, 0.25
BLEND_N, FAR_APART = 5.0, 0.20
SHARE_CUT = 0.60
PAD_DAYS, PAD_M = 180, 1609.344
GAMMA = (0.0, 4.0)


def matches(r, e: pd.DataFrame) -> pd.DataFrame:
    """Rows of e (one basin and bench, months = history known at the forecast date) that are a precedent for r, nearest first."""
    d = np.hypot(e.x - r.x, e.y - r.y)
    ok = ((e.side == r.side) & (d <= RADIUS_M) & ((e.ll / r.ll - 1).abs() <= LATERAL_TOL) & ((e.dz.abs() - abs(r.dz)).abs() <= OFFSET_TOL) & (e.months >= MIN_MONTHS))
    return e[ok].assign(dist=d[ok]).sort_values(["dist", "api10"]).head(MAX_WELLS)


def less_crowded(r, e: pd.DataFrame) -> np.ndarray:
    """Wells less crowded than the stick on parent count (1 / 2+), own-level neighbor, or share alongside (under / over 60 %)."""
    return ((np.minimum(e.fills, 2) < min(r.fills, 2)) | (e.own.astype(int) < int(r.own)) | ((e.share >= SHARE_CUT).astype(int) < int(r.share >= SHARE_CUT))).to_numpy()


def corrections(r, e: pd.DataFrame) -> np.ndarray:
    """One way only: a less crowded well is cut by the ratio of the two haircuts; nothing is ever adjusted up."""
    return np.where(less_crowded(r, e), np.minimum(1.0, r.F / e.F.to_numpy(float)), 1.0)


def pads(operator: np.ndarray, day: np.ndarray, x: np.ndarray, y: np.ndarray) -> int:
    """Separate pads among the wells: same operator, first production within 180 days, within a mile, chained."""
    n = len(day)
    p = list(range(n))

    def root(i: int) -> int:
        while p[i] != i:
            i = p[i]
        return i

    for i in range(n):
        for j in range(i + 1, n):
            if operator[i] == operator[j] and abs(day[i] - day[j]) <= PAD_DAYS and np.hypot(x[i] - x[j], y[i] - y[j]) <= PAD_M:
                p[root(i)] = root(j)
    return len({root(i) for i in range(n)})


def is_strong(level: np.ndarray, clean: np.ndarray, n_pads: int) -> bool:
    """level = each precedent's 24-month oil per ft after its correction."""
    v = np.asarray(level, float)
    if len(v) < STRONG_WELLS or n_pads < STRONG_PADS or np.mean(clean) < STRONG_CLEAN:
        return False
    q1, m, q3 = np.percentile(v, [25, 50, 75])
    return bool(q3 <= (1 + STRONG_SPREAD) * m and q1 >= (1 - STRONG_SPREAD) * m)


def decide(p: float, h: float, uncrowded: float, n: int, strong: bool) -> tuple[float, str]:
    """(forecast, how) from the precedent view p, the haircut view h and the uncrowded level, all 24-month oil."""
    if n < MIN_WELLS:
        return float("nan"), "untested here"
    if abs(p - h) / uncrowded > FAR_APART:
        return min(p, h), "far apart: lower view"
    if strong:
        return p, "precedent alone"
    w = n / (n + BLEND_N)
    return w * p + (1 - w) * h, "blend"


# ---- haircut with the share alongside (section 4) --------------------------------------------------------------------


def pad_share(par: pd.DataFrame, children: list[str]) -> tuple[pc.Padded, np.ndarray]:
    """prox_cont.pad plus the matching [n, m] matrix of shares alongside."""
    P = pc.pad(par, children)
    pos = {c: i for i, c in enumerate(children)}
    s, slot = np.ones(P.dh.shape), np.zeros(len(children), int)
    q = par[par["child"].isin(pos)]
    for c, o in zip(q["child"], q["overlap"].to_numpy(float), strict=True):
        i = pos[c]
        s[i, slot[i]] = min(o, 1.0)
        slot[i] += 1
    return P, s


def f_rule(P: pc.Padded, share: np.ndarray, model: pc.Model, rule: str, gamma: float = 0.0) -> np.ndarray:
    """F of every child; a parent's effect (1 - F) is scaled by share ** gamma. gamma 0 = the haircut as it is today."""
    return pc.rule_vector(1.0 - share**gamma * (1.0 - pc.f_matrix(P, model)), P, rule)


def fit(P: pc.Padded, share: np.ndarray, l_mix: np.ndarray, rule: str, with_share: bool) -> tuple[pc.Model, float, float]:
    """Least squares of l on c + ln F_rule, the D150 form and bounds, plus the share exponent when asked. Returns (model, gamma, rms)."""
    x0, lo, hi = pc._bounds(False, True)
    if with_share:
        x0, lo, hi = [*x0, 1.0], [*lo, GAMMA[0]], [*hi, GAMMA[1]]

    def resid(t: np.ndarray) -> np.ndarray:
        g = t[-1] if with_share else 0.0
        m = pc.theta_model(t[:6], False, True)
        return l_mix - np.log(m.level) - np.log(f_rule(P, share, m, rule, g))

    r = least_squares(resid, x0, bounds=(lo, hi))
    return pc.theta_model(r.x[:6], False, True), float(r.x[6]) if with_share else 0.0, float(np.sqrt(np.mean(r.fun**2)))


# ---- pass marks (section 6) ------------------------------------------------------------------------------------------

BULLISH = 1.25
P1, P4, P5, H1 = (-0.15, 0.10), 0.12, (-0.20, 0.15), 0.07
BLOCK_M = 3 * 1609.344


def stats(ratio: pd.Series) -> dict[str, float]:
    """ratio = forecast / actual."""
    r = ratio.to_numpy(float)
    return {"n": len(r), "bias": float(np.median(r) - 1), "miss": float(np.exp(np.median(np.abs(np.log(r)))) - 1), "bullish": float(np.mean(r > BULLISH)), "rms": float(np.sqrt(np.mean(np.log(r) ** 2)))}


def bullish_gain(d: pd.DataFrame, n_boot: int = 2000, seed: int = 20261217) -> tuple[float, float, float]:
    """Share of falsely bullish forecasts, today's minus the new rule's, with a 90 % interval from resampling 3-mile blocks."""
    g = (d.r_today > BULLISH).astype(float) - (d.r_v2 > BULLISH).astype(float)
    b = pd.factorize(d.basin + "_" + (d.x // BLOCK_M).astype(int).astype(str) + "_" + (d.y // BLOCK_M).astype(int).astype(str))[0]
    s, n = np.bincount(b, g), np.bincount(b)
    k = np.random.default_rng(seed).integers(0, len(n), (n_boot, len(n)))
    v = s[k].sum(1) / n[k].sum(1)
    return float(g.mean()), float(np.percentile(v, 5)), float(np.percentile(v, 95))


def boxed(d: pd.DataFrame) -> pd.Series:
    return (d.fills >= 2) | d.own


def setups(d: pd.DataFrame) -> dict[str, pd.Series]:
    return {"one zone parent": (d.fills == 1) & ~d.own, "2+ zone parents": (d.fills >= 2) & ~d.own, "own-level neighbor too": d.own,
            "under 60 % alongside": d.share < SHARE_CUT, "60 %+ alongside": d.share >= SHARE_CUT}


def judge(d: pd.DataFrame) -> dict[str, dict]:
    """d: one row per zone well of the test and confirmation sets, with set, r_today, r_v2 (NaN = refused), r_haircut. Every mark of GATE1 section 6."""
    k = d[d.r_v2.notna() & d.r_today.notna()]
    out: dict[str, dict] = {}
    by = {b: g for b, g in k.groupby("basin")}
    b1 = {b: stats(g.r_v2)["bias"] for b, g in by.items()}
    out["P1"] = {"values": b1, "ok": all(P1[0] <= v <= P1[1] for v in b1.values())}
    miss = {b: (stats(g.r_v2)["miss"], stats(g.r_today)["miss"]) for b, g in (*by.items(), ("together", k))}
    out["P2"] = {"values": miss, "ok": all(n <= t for n, t in miss.values()) and miss["together"][0] < miss["together"][1]}
    bl = {b: (stats(g.r_v2)["bullish"], stats(g.r_today)["bullish"]) for b, g in by.items()}
    gain = bullish_gain(k)
    out["P3"] = {"values": bl, "gain": gain, "ok": all(n < t for n, t in bl.values()) and gain[1] > 0}
    m = k[(k.basin == "midland") & boxed(k)]
    out["P4"] = {"n": len(m), "values": stats(m.r_v2)["bias"], "ok": abs(stats(m.r_v2)["bias"]) <= P4}
    c = k[k.set == "confirm"]
    b5 = {b: stats(g.r_v2)["bias"] for b, g in c.groupby("basin")}
    l5 = {b: (stats(g.r_v2)["bullish"], stats(g.r_today)["bullish"]) for b, g in c.groupby("basin")}
    out["P5"] = {"values": b5, "bullish": l5, "ok": all(P5[0] <= v <= P5[1] for v in b5.values()) and all(n < t for n, t in l5.values())}
    h = d[(d.set == "test") & d.r_haircut.notna() & d.r_today.notna()]
    m = h[(h.basin == "midland") & boxed(h)]
    out["H1"] = {"n": len(m), "values": (stats(m.r_haircut)["bias"], stats(m.r_today)["bias"]), "ok": abs(stats(m.r_haircut)["bias"]) <= H1}
    cells = {}
    for b, g in h.groupby("basin"):
        for nm, q in setups(g).items():
            if q.sum() >= 30:
                cells[f"{b}: {nm}"] = (int(q.sum()), stats(g[q].r_haircut)["bias"], stats(g[q].r_today)["bias"])
    out["H2"] = {"values": cells, "ok": all(abs(n) - abs(t) <= 0.03 for _, n, t in cells.values())}
    e = {b: (stats(g.r_haircut)["rms"], stats(g.r_today)["rms"]) for b, g in h.groupby("basin")}
    out["H3"] = {"values": e, "ok": all(n <= t for n, t in e.values())}
    return out


# ---- version 3 marks (docs/box/precedent-v2/V3.md) -------------------------------------------------------------------

A_GAP, B_MISS, C_BIAS, C_BENCH, C_BENCH_MIN = 0.10, 0.03, 0.02, 0.03, 50


def blocks(d: pd.DataFrame) -> np.ndarray:
    return pd.factorize(d.basin + "_" + (d.x // BLOCK_M).astype(int).astype(str) + "_" + (d.y // BLOCK_M).astype(int).astype(str))[0]


def gate_gap(d: pd.DataFrame, n_boot: int = 4000, seed: int = 20261217) -> tuple[float, float, float]:
    """Falsely bullish share of today's forecast, refused minus kept, with a 90 % block interval. d: r_today, kept."""
    b, y, k = blocks(d), (d.r_today > BULLISH).to_numpy(float), d.kept.to_numpy(bool)
    s = [np.bincount(b, w) for w in (y * ~k, (~k).astype(float), y * k, k.astype(float))]
    i = np.random.default_rng(seed).integers(0, len(s[0]), (n_boot, len(s[0])))
    with np.errstate(invalid="ignore", divide="ignore"):
        v = s[0][i].sum(1) / s[1][i].sum(1) - s[2][i].sum(1) / s[3][i].sum(1)
    return float(y[~k].mean() - y[k].mean()), float(np.nanpercentile(v, 5)), float(np.nanpercentile(v, 95))


def within_bench(d: pd.DataFrame) -> float:
    """Refused minus kept inside each bench, weighted by n_refused x n_kept / (n_refused + n_kept)."""
    w, g = [], []
    for _, q in d.groupby("code"):
        a, b = (q.r_today > BULLISH)[~q.kept], (q.r_today > BULLISH)[q.kept]
        if len(a) and len(b):
            w.append(len(a) * len(b) / (len(a) + len(b)))
            g.append(a.mean() - b.mean())
    return float(np.average(g, weights=w)) if w else float("nan")


def judge_a(d: pd.DataFrame) -> dict[str, dict]:
    """Delaware zone wells: basin, code, x, y, r_today, kept (3+ matches)."""
    gap, bias, wb = gate_gap(d), stats(d[d.kept].r_today)["bias"], within_bench(d)
    return {"A1": {"values": gap, "ok": gap[0] >= A_GAP and gap[1] > 0}, "A2": {"values": bias, "ok": P1[0] <= bias <= P1[1]}, "A3": {"values": wb, "ok": wb > 0}}


def judge_b(new: pd.DataFrame, old: pd.DataFrame) -> dict[str, dict]:
    """Midland matched wells: new = V3 part B window, old = the 117 of the version 2 test. r_today, r_v2."""
    both = pd.concat([old, new], ignore_index=True)
    n, t, bn, bt = stats(new.r_v2), stats(new.r_today), stats(both.r_v2), stats(both.r_today)
    gain = bullish_gain(both)
    return {"B1": {"values": n["bias"], "ok": P1[0] <= n["bias"] <= P1[1]},
            "B2": {"values": (n["miss"], t["miss"], bn["miss"], bt["miss"]), "ok": n["miss"] <= t["miss"] + B_MISS and bn["miss"] <= bt["miss"]},
            "B3": {"values": (n["bullish"], t["bullish"]), "gain": gain, "ok": n["bullish"] < t["bullish"] and gain[1] > 0}}


def judge_c(d: pd.DataFrame) -> dict[str, dict]:
    """Midland wells outside the zone with a counting parent: code, r_today, r_haircut."""
    n, t = stats(d.r_haircut), stats(d.r_today)
    cells = {c: (len(g), stats(g.r_haircut)["bias"], stats(g.r_today)["bias"]) for c, g in d.groupby("code") if len(g) >= C_BENCH_MIN}
    return {"C1": {"values": (n["rms"], t["rms"]), "ok": n["rms"] <= t["rms"]},
            "C2": {"values": (n["bias"], t["bias"], n["bullish"], t["bullish"]), "ok": abs(n["bias"]) - abs(t["bias"]) <= C_BIAS and n["bullish"] <= t["bullish"]},
            "C3": {"values": cells, "ok": all(abs(x) - abs(y) <= C_BENCH for _, x, y in cells.values())}}
