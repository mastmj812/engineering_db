"""Neighbour-consistency screen on TODAY'S formation_blueox tags (read-only QA/QC; re-tags nothing).

Question it answers: is a producing horizontal's applied tag in step with the tags of the wells around it at the
same depth? It is assembly of pieces that already exist:

- evidence and depth: box.tag_rule_run.frame (= box.tag_scoreboard.evidence_depth 'best' minus live depth
  exclusions). Planned surveys, round-100 header depths with no survey, depths < 4,000 ft, excluded depths and wells
  with no position are SET ASIDE: counted, never judged, never witnesses.
- neighbours: box.tag_scoreboard.neighbour_pairs (minimum distance between points along each lateral, same basin).
- the test: box.bench_qc consensus v2.2 (local bands of >= 3 witnesses with IQR <= 150 ft, the subject left out;
  flag = sits <= 120 ft from another band, own band >= 2x farther or absent, runner-up >= 1.5x). Constants are the
  detector's, not tuned here. Witnesses also need >= 6 months online (v2.1).

What is new and small: every code is a subject (OTHER and unmapped included), a lone-tag distance, the Delaware WCC
block, flag grouping, a radius-stability pre-check and the review queue. Bands are BENCH bands only: OTHER / unmapped is
not a stratigraphic unit, so a cluster of such wells neither vouches for one of its own nor counts against a bench.

Limit, by construction: a neighbour test cannot see an error that is locally coherent (a whole area named the same
wrong way). The WCC block's extent and depth-below-WCA columns are there for that case; they inform, never decide.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
import shapely
from scipy.spatial import cKDTree

from box import bench_qc as bq
from box import tag_rule_run as trr
from box import tag_scoreboard as sb

UNMAPPED = trr.UNMAPPED
OTHER = "OTHER"
NO_BENCH = (OTHER, UNMAPPED)
WCA_FAMILY = ("WCXY", "WCA_1", "WCA_2")
SET_ASIDE = ("planned", "no_depth", "shallow", "round100_no_survey", "depth_excluded", "no_position")


@dataclass(frozen=True)
class Params:
    cons: bq.ConsensusParams = bq.DEFAULT_PARAMS
    radius_mi: float = 1.5                       # the detector's radius of record (D138)
    sens_mi: tuple[float, ...] = (1.0, 2.0)      # sensitivity radii; also the queue pre-check
    lone_mi: float = 3.0                         # no same-code witness within this = a lone tag
    seasoning_days: int = bq.SEASONING_DAYS
    queue_neighbours: int = 40                   # wells staged with a review item (nearest first)


DEFAULT = Params()


# ----------------------------------------------------------------------------
# Frame
# ----------------------------------------------------------------------------


def prepare(wells: pd.DataFrame, vendors: pd.DataFrame, extents: pd.DataFrame, exclusions: pd.DataFrame,
            today: dt.date, p: Params = DEFAULT) -> pd.DataFrame:
    """Every producing horizontal with `tag` (today's applied tag; NULL -> '(unmapped)'), `set_aside` (reason, or
    None for a judged well) and `witness` (judged and seasoned)."""
    w = trr.frame(wells, vendors, extents, exclusions)
    w["tag"] = [t if isinstance(t, str) else UNMAPPED for t in w["live"]]
    planned = w["planned"].fillna(False).astype(bool)
    tvd = pd.to_numeric(w["tvd_ft"], errors="coerce")
    reason = np.select(
        [planned, w["depth_ft"].isna(), w["depth_ft"] < sb.MIN_EVIDENCE_TVD_FT,
         (w["depth_source"] != "survey") & (tvd % 100 == 0), w["depth_excluded"], ~np.isfinite(w["x"])],
        list(SET_ASIDE), default="")
    w["set_aside"] = [r or None for r in reason]
    assert (w["set_aside"].isna() == w["in_frame"]).all(), "set-aside reasons must partition the rule's frame"
    online = (pd.Timestamp(today) - pd.to_datetime(w["first_production_date"], errors="coerce")).dt.days
    w["witness"] = w["in_frame"] & (online >= p.seasoning_days)
    return w


def judged(w: pd.DataFrame) -> pd.DataFrame:
    return w[w["in_frame"]].reset_index(drop=True)


# ----------------------------------------------------------------------------
# Consensus on every code
# ----------------------------------------------------------------------------


def witness_bands(d: pd.DataFrame, pairs: pd.DataFrame, cons: bq.ConsensusParams) -> dict[int, dict[str, tuple[float, int, float]]]:
    """Subject index -> {code: (median depth, n, IQR)} from witness neighbours (bench_qc.local_bands semantics)."""
    wit = d["witness"].to_numpy()
    j = pairs["j"].to_numpy()
    q = pairs[wit[j] & ~np.isin(d["tag"].to_numpy()[j], NO_BENCH)]   # OTHER / unmapped never forms a band
    q = q.assign(code=d["tag"].to_numpy()[q["j"]], depth=d["depth_ft"].to_numpy(float)[q["j"]])
    gb = q.groupby(["i", "code"])["depth"]
    g = pd.DataFrame({"med": gb.median(), "n": gb.size(), "q1": gb.quantile(0.25), "q3": gb.quantile(0.75)}).reset_index()
    g = g[(g["n"] >= cons.min_witness) & (g["q3"] - g["q1"] <= cons.iqr_max_ft)]
    out: dict[int, dict[str, tuple[float, int, float]]] = {}
    for i, c, m, n, q1, q3 in zip(g["i"], g["code"], g["med"], g["n"], g["q1"], g["q3"], strict=True):
        out.setdefault(int(i), {})[c] = (float(m), int(n), float(q3 - q1))
    return out


def consensus(d: pd.DataFrame, pairs: pd.DataFrame, cons: bq.ConsensusParams = bq.DEFAULT_PARAMS) -> pd.DataFrame:
    """bench_qc.score_subject for every judged well, plus the runner-up band and the witness count behind the
    suggestion. One row per row of `d` (positional index)."""
    bands = witness_bands(d, pairs, cons)
    rows = []
    for i, (tag, dep) in enumerate(zip(d["tag"], d["depth_ft"], strict=True)):
        b = bands.get(i, {})
        r = bq.score_subject(float(dep), tag, b, cons)
        near = r["cons_nearest"]
        others = sorted((abs(dep - m[0]), c) for c, m in b.items() if c != near)
        r["cons_runner"], r["cons_runner_delta"] = (others[0][1], others[0][0]) if others else (None, np.nan)
        r["cons_suggest_n"] = b[r["cons_suggest"]][1] if r["cons_suggest"] else 0
        r["cons_suggest_med"] = b[r["cons_suggest"]][0] if r["cons_suggest"] else np.nan
        rows.append(r)
    return pd.DataFrame(rows, index=d.index)


def same_code_nearest_mi(d: pd.DataFrame) -> np.ndarray:
    """Midpoint distance (mi) to the nearest OTHER witness carrying the same tag in the same basin; inf if none."""
    out = np.full(len(d), np.inf)
    xy = d[["x", "y"]].to_numpy(float)
    wit = d["witness"].to_numpy()
    for idx in d.groupby(["basin", "tag"]).indices.values():
        wi = idx[wit[idx]]
        if len(wi) == 0:
            continue
        k = min(2, len(wi))
        dist, pos = cKDTree(xy[wi]).query(xy[idx], k=k)
        dist, pos = np.reshape(dist, (len(idx), k)), np.reshape(pos, (len(idx), k))
        for r, i in enumerate(idx):
            cand = [dist[r, c] for c in range(k) if wi[pos[r, c]] != i and np.isfinite(dist[r, c])]
            if cand:
                out[i] = min(cand) / sb.M_PER_MI
    return out


# Class decisions on this screen's own flags (Michael, 2026-12-14, after 120 carded wells): Delaware WCC -> WCB_2 is
# accepted (right on 83 of 85), Delaware WCB_2 -> WCC is rejected (right on 7 of 35). A rejected class is still counted
# in the tables but never queued for review.
REJECTED_GROUP = "rejected_class"

def flag_group(basin: str, tag: str, suggest: str | None) -> str | None:
    """Review grouping of a flag. Order matters: the first that applies."""
    if suggest is None:
        return None
    if tag in NO_BENCH:
        return "no_bench_at_tagged_depth"
    if basin == "delaware" and (tag, suggest) == ("WCC", "WCB_2"):
        return "delaware_wcc_wcb2"
    if basin == "delaware" and (tag, suggest) == ("WCB_2", "WCC"):
        return REJECTED_GROUP
    if tag in WCA_FAMILY and suggest in WCA_FAMILY:
        return "thin_wca_split"
    if tag[:3] == suggest[:3]:
        return "sub_bench"
    return "cross_bench"


def screen(d: pd.DataFrame, pairs: dict[float, pd.DataFrame], p: Params = DEFAULT) -> pd.DataFrame:
    """The judged frame + consensus at the radius of record, the same at each sensitivity radius (suffix _r<mi>),
    lone-tag distance, flag class / group and the radius-stability pre-check.

    precheck = 'pass' when the widest sensitivity radius gives the same suggestion and no narrower one says the
    tag agrees or suggests another bench; else the reason. It is a robustness check on plain local medians (no
    fitted surfaces anywhere in this screen), not independent evidence."""
    c = consensus(d, pairs[p.radius_mi], p.cons)
    out = d.join(c)
    for r in p.sens_mi:
        s = consensus(d, pairs[r], p.cons)
        out[f"status_r{r}"], out[f"suggest_r{r}"] = s["cons_status"], s["cons_suggest"]
    out["same_code_nearest_mi"] = same_code_nearest_mi(d)
    out["lone_tag"] = out["same_code_nearest_mi"] > p.lone_mi
    flag = out["cons_status"] == "flag"
    out["flag_group"] = [flag_group(b, t, s) if f else None for b, t, s, f in zip(out["basin"], out["tag"], out["cons_suggest"], flag, strict=True)]
    out["flag_class"] = np.where(flag, out["basin"] + " " + out["tag"] + "->" + out["cons_suggest"].fillna(""), None)
    out["margin_ft"] = out["cons_runner_delta"] - out["cons_nearest_delta"]
    wide, narrow = max(p.sens_mi), [r for r in p.sens_mi if r < p.radius_mi]
    sug = out["cons_suggest"]
    not_wide = out[f"suggest_r{wide}"].fillna("") != sug.fillna("")
    contra = pd.Series(False, index=out.index)
    for r in narrow:
        contra |= (out[f"status_r{r}"] == "agree") | (out[f"suggest_r{r}"].notna() & (out[f"suggest_r{r}"] != sug))
    pre = np.select([~flag, not_wide, contra],
                    [None, f"not the same at {wide} mi (" + out[f"status_r{wide}"] + ")", f"contradicted inside {max(narrow, default=0)} mi"],
                    default="pass")
    out["precheck"] = pre
    return out


# ----------------------------------------------------------------------------
# Tables
# ----------------------------------------------------------------------------


def status_table(s: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Consensus outcome counts. `testable` = wells with a verdict either way (agree or flag); the flag rate is of
    those. ambiguous / off_band / no_evidence are reported, never counted as agreement."""
    g = s.groupby(by, dropna=False)["cons_status"]
    t = g.value_counts().unstack(fill_value=0)
    for c in ("agree", "flag", "ambiguous", "ambiguous_lith", "off_band", "no_evidence"):
        if c not in t:
            t[c] = 0
    t["wells"] = t.sum(axis=1)
    t["testable"] = t["agree"] + t["flag"]
    t["flag_pct"] = np.where(t["testable"] > 0, 100 * t["flag"] / t["testable"].where(t["testable"] > 0), np.nan)
    return t[["wells", "testable", "agree", "flag", "flag_pct", "ambiguous", "ambiguous_lith", "off_band", "no_evidence"]].reset_index()


def class_table(s: pd.DataFrame) -> pd.DataFrame:
    f = s[s["cons_status"] == "flag"]
    g = f.groupby(["flag_group", "flag_class"])
    t = pd.DataFrame({"wells": g.size(), "precheck_pass": g["precheck"].apply(lambda x: int((x == "pass").sum())),
                      "median_delta_ft": g["cons_nearest_delta"].median(), "median_margin_ft": g["margin_ft"].median(),
                      "lone": g["lone_tag"].sum(), "human_calls": g["live_source"].apply(lambda x: int((x == "ratified_override").sum())),
                      "in_box_extents": g["in_box_extents"].sum()})
    return t.reset_index().sort_values(["flag_group", "wells"], ascending=[True, False])


def set_aside_table(w: pd.DataFrame) -> pd.DataFrame:
    t = w.assign(set_aside=w["set_aside"].fillna("judged")).groupby(["basin", "set_aside"]).size().rename("wells").reset_index()
    return t


# ----------------------------------------------------------------------------
# Delaware WCC block
# ----------------------------------------------------------------------------


def family_median(d: pd.DataFrame, pairs: pd.DataFrame, codes: tuple[str, ...], min_n: int) -> tuple[np.ndarray, np.ndarray]:
    """Per subject: median depth and count of witness neighbours whose tag is in `codes` (pooled). NaN under min_n."""
    wit, tag = d["witness"].to_numpy(), d["tag"].to_numpy()
    j = pairs["j"].to_numpy()
    q = pairs[wit[j] & np.isin(tag[j], codes)]
    g = q.assign(depth=d["depth_ft"].to_numpy(float)[q["j"]]).groupby("i")["depth"].agg(med="median", n="size")
    med, n = np.full(len(d), np.nan), np.zeros(len(d), int)
    n[g.index.to_numpy()] = g["n"].to_numpy()
    ok = g[g["n"] >= min_n]
    med[ok.index.to_numpy()] = ok["med"].to_numpy()
    return med, n


def wcc_block(s: pd.DataFrame, pairs: pd.DataFrame, extents: pd.DataFrame, p: Params = DEFAULT) -> pd.DataFrame:
    """Delaware WCC and WCB_2 wells (WCB_2 is the yardstick): local WCB_2 / WCC band medians, depth below the local
    WCA-family median, and for WCC the position against the Delaware WCC record extent."""
    bands = witness_bands(s, pairs, p.cons)
    wca, wca_n = family_median(s, pairs, WCA_FAMILY, p.cons.min_witness)
    m = (s["basin"] == "delaware") & s["tag"].isin(["WCC", "WCB_2"])
    out = s[m].copy()
    idx = np.where(m.to_numpy())[0]
    for code in ("WCB_2", "WCC"):
        out[f"{code.lower()}_band_med"] = [bands.get(i, {}).get(code, (np.nan,))[0] for i in idx]
        out[f"{code.lower()}_band_n"] = [bands.get(i, {}).get(code, (np.nan, 0))[1] for i in idx]
    out["wca_med"], out["wca_n"] = wca[idx], wca_n[idx]
    out["below_wca_ft"] = out["depth_ft"] - out["wca_med"]
    ex = extents[(extents["basin"] == "delaware") & (extents["bench"] == "WCC")]
    out["in_wcc_extent"], out["wcc_extent_mi"] = False, np.nan
    if len(ex):
        geom = shapely.union_all([shapely.from_wkt(t) for t in ex["wkt"]])
        pts = shapely.points(out["x"].to_numpy(float), out["y"].to_numpy(float))
        out["in_wcc_extent"] = shapely.contains(geom, pts)
        out["wcc_extent_mi"] = shapely.distance(geom, pts) / sb.M_PER_MI
    has_b2, has_c = out["wcb_2_band_n"] > 0, out["wcc_band_n"] > 0
    out["local_read"] = np.select(
        [out["cons_status"] == "flag", out["cons_status"] == "agree", has_b2 & has_c, has_b2, has_c],
        ["flag -> " + out["cons_suggest"].fillna(""), "own band agrees", "both bands, ambiguous", "WCB_2 band only, not decisive",
         "WCC band only, off it"], default="no local WCB_2 or WCC band")
    return out


# ----------------------------------------------------------------------------
# Review queue
# ----------------------------------------------------------------------------


def review_queue(s: pd.DataFrame, pairs: pd.DataFrame, group: str, p: Params = DEFAULT) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(queued, held back) review items for one flag group. One item = the flagged well + its nearest judged
    neighbours (one local picture for a gun-barrel). Items that fail the pre-check are returned apart."""
    f = s[(s["flag_group"] == group)]
    api, d_by_i = s["api10"].to_numpy(), {}
    sub = pairs[pairs["i"].isin(f.index)].sort_values(["i", "d"])
    for i, g in sub.groupby("i"):
        d_by_i[int(i)] = ";".join(api[g["j"].to_numpy()[: p.queue_neighbours]])
    cols: dict[str, Any] = {
        "api10": f["api10"], "well_name": f["well_name"], "operator": f["operator"], "basin": f["basin"], "state_code": f["state_code"],
        "county": f["county"], "flag_class": f["flag_class"], "current_tag": f["tag"], "tag_source": f["live_source"],
        "vendor_raw": f["vendor_raw"], "novi_code": f["novi_code"], "env_code": f["env_code"],
        "proposed": f["cons_suggest"], "depth_ft": f["depth_ft"].round(0), "depth_source": f["depth_source"], "tvd_ft": f["tvd_ft"],
        "band_med_ft": f["cons_suggest_med"].round(0), "delta_ft": f["cons_nearest_delta"].round(0), "witnesses": f["cons_suggest_n"],
        "runner_up": f["cons_runner"], "margin_ft": f["margin_ft"].round(0), "in_box_extents": f["in_box_extents"],
        "precheck": f["precheck"], "neighbour_api10s": [d_by_i.get(int(i), "") for i in f.index], "verdict": "", "note": "",
    }
    q = pd.DataFrame(cols)
    return q[q["precheck"] == "pass"].reset_index(drop=True), q[q["precheck"] != "pass"].reset_index(drop=True)
