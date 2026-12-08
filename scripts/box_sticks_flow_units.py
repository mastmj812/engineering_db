"""BOX sticks, flow units step 1: adjacent-bench density, drilled vs BOX (read-only).

    python -m scripts.box_sticks_flow_units --out docs/box_sticks/flow-units-<date> --cache runs/flow_units/cache
        [--proposal <deal-intake proposal.json> --unit 12997]

Nothing is written to the warehouse. Per DSU (Novi 2026Q3 polygon, the frame the record BOX sticks sit on) every
lateral is projected onto the cross-section and densities are measured by box.sticks.flow_units:

  A  drilled density per bench (to date, and the densest single 12-month campaign)
  B  per pair of benches one or two steps apart in the strat column: each bench's own density, the COMBINED density
     drilled, and the combined density the BOX sticks plan (inventory sticks + the producers already there)
  C  the same without bench names: the densest TVD window of 150 / 300 / 450 / 600 ft
  D  BOX against local precedent: the highest (and P90) combined density drilled in DSUs within 5 mi (10 mi, then basin)
  E  one deal unit: BOX full vs the reviewer's plan vs local precedent, with gunbarrel cards

Wells = producing horizontals in wells_enriched. Planned-survey wells are never precedent (they still occupy a slot in
the BOX pool). Depths = box.tag_scoreboard.evidence_depth ('clean' only in the TVD windows).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shapely
from scipy.spatial import cKDTree

from box import landing_surfaces as ls
from box import tag_scoreboard as sb
from box.sticks import flow_units as fu
from scripts import box_sticks_phase0 as p0
from scripts import box_sticks_phase2a as p2a

FT_PER_M = p0.FT_PER_M
MI = ls.M_PER_MI
SINCE = p2a.SINCE
AZ_TOL_DEG = 30.0                 # a lateral further than this off the DSU's bearing is not in its cross-section
MEMBER_FRAC = 0.30                # a well belongs to a DSU with >= 30 % of its line inside (rule 9)
RADII_MI = (5.0, 10.0)
MIN_PRECEDENT = 5                 # developed DSUs needed before a local cap is read
MAX_STEP = 2                      # bench pairs up to this many steps apart in the strat column
OVER_TOL = 0.5                    # laterals over the cap before a DSU is counted as over

_BOX_SQL = """
SELECT k.location_id, k.set_id, k.basin, k.pad_id, k.formation_blueox AS code, k.well_name, k.n_legs,
       k.target_tvd_ft, k.spacing_ft, k.completed_lateral_ft,
       CASE WHEN s.status IS NULL THEN 'not_reconciled' WHEN s.crowded THEN 'crowded' ELSE s.status END AS status,
       COALESCE(s.counts_as_inventory, TRUE) AS inventory,
       extensions.ST_AsText(extensions.ST_Transform(k.legs_geom, 3083)) AS legs_wkt
FROM box.location_stick k
JOIN box.location_set t ON t.set_id = k.set_id AND t.is_record
LEFT JOIN curated.box_location_status s ON s.location_id = k.location_id AND s.set_id = k.set_id
ORDER BY k.location_id
"""


# ----------------------------------------------------------------------------
# pull + frame
# ----------------------------------------------------------------------------


def pull(cache: Path) -> dict:
    d = p0.pull(cache)
    wg, _ = p2a.pull_geoms(cache)
    u = p2a.universe(d, wg, cache)
    f = cache / "fu_box.pkl"
    if f.exists():
        box = pd.read_pickle(f)
    else:
        from etl.db import get_connection

        with get_connection() as conn:
            box = sb._read(conn, _BOX_SQL, {})
        for c in ("target_tvd_ft", "spacing_ft", "completed_lateral_ft"):
            box[c] = pd.to_numeric(box[c], errors="coerce")
        box.to_pickle(f)
    pads = p0.pad_frame(d["pads"])
    pads = pads[pads["geom"].map(lambda g: g.geom_type == "Polygon")].reset_index(drop=True)
    cen = shapely.centroid(pads["geom"].to_numpy())
    pads["cx"], pads["cy"] = shapely.get_x(cen), shapely.get_y(cen)
    return {"u": u, "box": box, "pads": pads}


def _az(geoms: np.ndarray) -> np.ndarray:
    a, b = shapely.get_coordinates(shapely.get_point(geoms, 0)), shapely.get_coordinates(shapely.get_point(geoms, -1))
    return np.degrees(np.arctan2(b[:, 0] - a[:, 0], b[:, 1] - a[:, 1])) % 180.0


def membership(lines: np.ndarray, basin: np.ndarray, pads: pd.DataFrame) -> pd.DataFrame:
    parts = []
    for b, pb in pads.groupby("basin"):
        ix = np.flatnonzero(basin == b)
        if not len(ix):
            continue
        pg = pb["geom"].to_numpy()
        a, k = shapely.STRtree(pg).query(lines[ix], predicate="intersects")
        share = shapely.length(shapely.intersection(lines[ix][a], pg[k])) / shapely.length(lines[ix][a])
        keep = share >= MEMBER_FRAC
        parts.append(pd.DataFrame({"i": ix[a[keep]], "pad_id": pb["pad_id"].to_numpy()[k[keep]]}))
    return pd.concat(parts, ignore_index=True)


def laterals(P: dict) -> pd.DataFrame:
    """One row per lateral per DSU: producers (kind 'well') and record BOX stick legs (kind 'stick'), with the offset
    across the DSU's section (x_ft) and the landing depth (z_ft, NaN when the depth is not evidence)."""
    u, box, pads = P["u"], P["box"], P["pads"]
    wm = membership(u["geom"].to_numpy(), u["basin"].to_numpy(), pads)
    g = u["geom"].to_numpy()[wm["i"]]
    w = pd.DataFrame({"kind": "well", "id": u["api10"].to_numpy()[wm["i"]], "basin": u["basin"].to_numpy()[wm["i"]], "pad_id": wm["pad_id"].to_numpy(),
                      "code": u["live"].to_numpy()[wm["i"]], "z_ft": np.where(u["clean"].to_numpy(bool)[wm["i"]], u["depth_ft"].to_numpy(float)[wm["i"]], np.nan),
                      "fp": u["fp"].to_numpy()[wm["i"]], "planned": u["planned"].fillna(False).to_numpy(bool)[wm["i"]], "county": u["county"].to_numpy()[wm["i"]],
                      "inventory": False, "status": "producing", "mx": u["x"].to_numpy()[wm["i"]], "my": u["y"].to_numpy()[wm["i"]], "az": _az(g)})
    legs, ix = shapely.get_parts(shapely.from_wkt(box["legs_wkt"].to_numpy()), return_index=True)
    mid = shapely.line_interpolate_point(legs, 0.5, normalized=True)
    s = pd.DataFrame({"kind": "stick", "id": box["location_id"].to_numpy()[ix].astype(str), "basin": box["basin"].to_numpy()[ix], "pad_id": box["pad_id"].to_numpy()[ix],
                      "code": box["code"].to_numpy()[ix], "z_ft": box["target_tvd_ft"].to_numpy(float)[ix], "fp": pd.NaT, "planned": False, "county": None,
                      "inventory": box["inventory"].to_numpy(bool)[ix], "status": box["status"].to_numpy()[ix],
                      "mx": shapely.get_x(mid), "my": shapely.get_y(mid), "az": _az(legs)})
    L = pd.concat([w, s], ignore_index=True)
    L = L.merge(pads[["basin", "pad_id", "cx", "cy"]], on=["basin", "pad_id"], how="inner")
    az0 = L.groupby(["basin", "pad_id"])["az"].apply(lambda a: fu.axial_mean_deg(a.to_numpy())).rename("az0").reset_index()
    L = L.merge(az0, on=["basin", "pad_id"])
    L["in_section"] = fu.axial_diff_deg(L["az"].to_numpy(), L["az0"].to_numpy()) <= AZ_TOL_DEG
    t = np.radians(L["az0"].to_numpy())
    L["x_ft"] = ((L["mx"] - L["cx"]) * np.cos(t) - (L["my"] - L["cy"]) * np.sin(t)) * FT_PER_M
    L["fp_days"] = (pd.to_datetime(L["fp"]) - pd.Timestamp("1970-01-01")) / pd.Timedelta(days=1)
    return L


def pairs_of(order: list[str]) -> list[tuple[str, str]]:
    return [(order[i], order[j]) for i in range(len(order)) for j in range(i + 1, min(i + MAX_STEP, len(order) - 1) + 1)]


# ----------------------------------------------------------------------------
# per-DSU measures
# ----------------------------------------------------------------------------


def measure(L: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    order = sb.bench_order()
    L = L[L["in_section"]]
    bench, pair, win = [], [], []
    for (basin, pad), g in L.groupby(["basin", "pad_id"], sort=True):
        code, x, z = g["code"].to_numpy(), g["x_ft"].to_numpy(float), g["z_ft"].to_numpy(float)
        well, inv = (g["kind"] == "well").to_numpy(), ((g["kind"] == "stick") & g["inventory"]).to_numpy()
        prec = well & ~g["planned"].to_numpy(bool)                      # precedent: producers, never planned surveys
        lab = np.full(len(g), -1)
        recent = prec & (g["fp"] >= SINCE).to_numpy()
        lab[recent] = fu.campaigns(g["fp_days"].to_numpy(float)[recent])
        pool = well | inv                                               # what the ground carries once BOX inventory is drilled
        present = set(code[pool])
        cx, cy = float(g["cx"].iloc[0]), float(g["cy"].iloc[0])
        cty = g.loc[well, "county"].mode()
        base = {"basin": basin, "pad_id": pad, "cx": cx, "cy": cy, "county": cty.iloc[0] if len(cty) else None}
        for c in present:
            m = code == c
            bench.append(base | {"code": c, "wells": int((m & prec).sum()), "wps_drilled": fu.wps(x[m & prec]), "wps_campaign": fu.campaign_max_wps(x[m & recent], lab[m & recent]),
                                 "stick_laterals": int((m & inv).sum()), "sticks": int(g.loc[m & inv, "id"].nunique()), "wps_box": fu.wps(x[m & pool])})
        for a, b in pairs_of(order[basin]):
            if a not in present or b not in present:
                continue
            ma, mb = code == a, code == b
            mab = ma | mb
            sa, sb_ = int((ma & inv).sum()), int((mb & inv).sum())
            if (mab & prec).sum() < fu.MIN_SLOTS and not (sa and sb_):
                continue
            wbox = fu.developed_width_ft(x[mab & pool])
            with np.errstate(all="ignore"):
                dz = float(np.nanmedian(z[mb & pool]) - np.nanmedian(z[ma & pool])) if np.isfinite(z[ma & pool]).any() and np.isfinite(z[mb & pool]).any() else np.nan
            pair.append(base | {"a": a, "b": b, "wells_a": int((ma & prec).sum()), "wells_b": int((mb & prec).sum()),
                                "wps_a": fu.wps(x[ma & prec]), "wps_b": fu.wps(x[mb & prec]), "wps_ab": fu.wps(x[mab & prec]),
                                "wps_ab_campaign": fu.campaign_max_wps(x[mab & recent], lab[mab & recent]), "dz_ft": dz,
                                "stick_lat_a": sa, "stick_lat_b": sb_, "box_pool": int((mab & pool).sum()), "box_width_ft": wbox,
                                "box_wps_a": fu.wps(x[ma & pool]), "box_wps_b": fu.wps(x[mb & pool]), "box_wps_ab": fu.wps(x[mab & pool])})
        zok = np.isfinite(z)
        for h in fu.WINDOWS_FT:
            v, top, n = fu.window_max(x[prec & zok], z[prec & zok], h)
            bv, btop, bn = fu.window_max(x[pool & zok], z[pool & zok], h) if inv.any() else (np.nan, np.nan, 0)
            if not (np.isfinite(v) or np.isfinite(bv)):
                continue
            mwin = pool & zok & (z >= btop) & (z <= btop + h) if np.isfinite(bv) else np.zeros(len(g), bool)
            win.append(base | {"height_ft": h, "wps_drilled": v, "top_ft": top, "wells": n, "box_wps": bv, "box_top_ft": btop, "box_pool": bn,
                               "box_stick_lat": int((mwin & inv).sum()), "box_width_ft": fu.developed_width_ft(x[mwin]) if mwin.any() else np.nan,
                               "box_benches": "+".join(sorted(set(code[mwin & inv])))})
    return pd.DataFrame(bench), pd.DataFrame(pair), pd.DataFrame(win)


def local_cap(t: pd.DataFrame, keys: list[str], drilled: str, box: str) -> pd.DataFrame:
    """Adds cap_max / cap_p90 / cap_n / cap_basis: the combined density drilled in DSUs near each row (itself included)."""
    out = t.copy()
    for c in ("cap_max", "cap_p90"):
        out[c] = np.nan
    out["cap_n"], out["cap_basis"] = 0, None
    for idx in t.groupby(keys).indices.values():
        g = t.iloc[idx]
        p = g[np.isfinite(g[drilled])]
        need = np.flatnonzero(np.isfinite(g[box].to_numpy(float)))
        if not len(need) or not len(p):
            continue
        v = p[drilled].to_numpy(float)
        tree = cKDTree(p[["cx", "cy"]].to_numpy(float))
        q = g.iloc[need][["cx", "cy"]].to_numpy(float)
        res = [None] * len(need)
        for r in RADII_MI:
            for k, js in enumerate(tree.query_ball_point(q, r * MI)):
                if res[k] is None and len(js) >= MIN_PRECEDENT:
                    res[k] = (float(v[js].max()), float(np.quantile(v[js], 0.9)), len(js), f"{r:g} mi")
        for k, row in zip(need, res, strict=True):
            mx, p9, n, basis = row if row else (float(v.max()), float(np.quantile(v, 0.9)), len(v), "basin")
            j = out.index[idx[k]]
            out.loc[j, ["cap_max", "cap_p90", "cap_n", "cap_basis"]] = [mx, p9, n, basis]
    for c in ("max", "p90"):
        out[f"excess_{c}"] = [fu.excess_laterals(n, w, cap) for n, w, cap in zip(out["box_pool"], out["box_width_ft"], out[f"cap_{c}"], strict=True)]
    return out


def _q(v: pd.Series, p: float) -> float:
    v = v[np.isfinite(v)]
    return float(v.quantile(p)) if len(v) else np.nan


def pair_summary(pc: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    rows = []
    for key, g in pc.groupby(by, sort=False):
        both = g[np.isfinite(g["wps_a"]) & np.isfinite(g["wps_b"])]
        bx = g[(g["stick_lat_a"] > 0) & (g["stick_lat_b"] > 0) & np.isfinite(g["box_wps_ab"])]
        o = dict(zip(by, key if isinstance(key, tuple) else (key,), strict=True))
        o |= {"dsu_a": int(np.isfinite(g["wps_a"]).sum()), "dsu_b": int(np.isfinite(g["wps_b"]).sum()), "dsu_both": len(both),
              "a_p50": _q(g["wps_a"], .5), "a_p90": _q(g["wps_a"], .9), "b_p50": _q(g["wps_b"], .5), "b_p90": _q(g["wps_b"], .9),
              "ab_p50": _q(g["wps_ab"], .5), "ab_p90": _q(g["wps_ab"], .9), "ab_max": _q(g["wps_ab"], 1.0), "ab_campaign_p90": _q(g["wps_ab_campaign"], .9),
              "both_ab_p50": _q(both["wps_ab"], .5), "both_sum_p50": _q(both["wps_a"] + both["wps_b"], .5), "dz_p50_ft": _q(g["dz_ft"], .5),
              "box_dsu": len(bx), "box_ab_p50": _q(bx["box_wps_ab"], .5), "box_ab_p90": _q(bx["box_wps_ab"], .9),
              "box_over_max": int((bx["excess_max"] > OVER_TOL).sum()), "box_excess_max": float(bx["excess_max"].clip(lower=0).sum()),
              "box_over_p90": int((bx["excess_p90"] > OVER_TOL).sum()), "box_excess_p90": float(bx["excess_p90"].clip(lower=0).sum()),
              "box_stick_laterals": int((bx["stick_lat_a"] + bx["stick_lat_b"]).sum())}
        o["ratio_p90"] = fu.independence_ratio(o["ab_p90"], o["a_p90"], o["b_p90"])
        o["box_over_drilled_p90"] = o["box_ab_p50"] / o["ab_p90"] if o["ab_p90"] and np.isfinite(o["ab_p90"]) else np.nan
        rows.append(o)
    return pd.DataFrame(rows)


def window_summary(wc: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (basin, h), g in wc.groupby(["basin", "height_ft"]):
        bx = g[np.isfinite(g["box_wps"]) & (g["box_stick_lat"] > 0)]
        rows.append({"basin": basin, "height_ft": h, "dsu_drilled": int(np.isfinite(g["wps_drilled"]).sum()), "drilled_p50": _q(g["wps_drilled"], .5),
                     "drilled_p90": _q(g["wps_drilled"], .9), "drilled_max": _q(g["wps_drilled"], 1.0), "box_dsu": len(bx), "box_p50": _q(bx["box_wps"], .5),
                     "box_p90": _q(bx["box_wps"], .9), "box_over_max": int((bx["excess_max"] > OVER_TOL).sum()), "box_excess_max": float(bx["excess_max"].clip(lower=0).sum()),
                     "box_over_p90": int((bx["excess_p90"] > OVER_TOL).sum()), "box_excess_p90": float(bx["excess_p90"].clip(lower=0).sum())})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------
# one deal unit (E)
# ----------------------------------------------------------------------------

COLORS = {"AVA": "#a3a3a3", "BS1": "#0ea5e9", "BS2": "#2563eb", "BS3": "#7c3aed", "WCX": "#f59e0b", "WCA": "#dc2626", "WCB": "#ea580c", "WCC": "#be123c"}


def _color(code: str) -> str:
    return COLORS.get(str(code)[:3], "#525252")


def unit_tables(prop: Path, unit: str, order: list[str]) -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    """BOX full vs reviewer plan inside one deal-intake unit, measured the same way. Existing in-unit wells count in both."""
    u = next(x for x in json.loads(prop.read_text(encoding="utf-8"))["units"] if unit in x["label"])
    g = u["gunbarrel"]
    ex = [(e["bench"], float(e["offset_ft"]), float(e["tvd_ft"])) for e in g["existing"] if e.get("inside") and e.get("tvd_ft")]
    plans = {"BOX full": ex + [(b["bench"], float(b["offset_ft"]), float(b["tvd_ft"])) for b in g["box"] if b.get("relation") != "outside"],
             "Reviewer plan": ex + [(k, float(o), float(v["tvd_ft"])) for k, v in g["planned"].items() for o in v["leg_offsets_ft"]]}
    n_ex = len(ex)
    brow, prow = [], []
    for name, rows in plans.items():
        code = np.array([r[0] for r in rows])
        x, z = np.array([r[1] for r in rows]), np.array([r[2] for r in rows])
        for c in [c for c in order if c in set(code)]:
            brow.append({"plan": name, "code": c, "laterals": int((code == c).sum()), "tvd_ft": float(np.median(z[code == c])), "wps": fu.wps(x[code == c])})
        for a, b in pairs_of(order):
            m = (code == a) | (code == b)
            if (code == a).any() and (code == b).any():
                prow.append({"plan": name, "pair": f"{a}+{b}", "laterals": int(m.sum()), "wps_ab": fu.wps(x[m]),
                             "dz_ft": float(np.median(z[code == b]) - np.median(z[code == a]))})
        for h in fu.WINDOWS_FT:
            v, top, n = fu.window_max(x, z, h)
            prow.append({"plan": name, "pair": f"window {h:.0f} ft", "laterals": n, "wps_ab": v, "dz_ft": top})
    return {"plans": plans, "n_existing": n_ex, "cross": g["cross_extent_ft"], "label": u["label"]}, pd.DataFrame(brow), pd.DataFrame(prow)


def card(U: dict, L: pd.DataFrame, pads: pd.DataFrame, box_pad: int, out: Path, n_offsets: int = 4) -> str:
    """Gunbarrels on one scale: BOX full, the reviewer's plan, and the most developed DSUs within 5 mi."""
    me = pads[pads["pad_id"] == box_pad].iloc[0]
    near = pads[(pads["basin"] == me["basin"]) & (np.hypot(pads["cx"] - me["cx"], pads["cy"] - me["cy"]) <= 5 * MI) & (pads["pad_id"] != box_pad)]
    W = L[(L["kind"] == "well") & L["in_section"] & ~L["planned"] & L["pad_id"].isin(near["pad_id"])]
    top = W.groupby("pad_id").size().sort_values(ascending=False).head(n_offsets).index.tolist()
    panels = [(k, [(c, x, z) for c, x, z in v]) for k, v in U["plans"].items()]
    for p in top:
        g = W[(W["pad_id"] == p) & np.isfinite(W["z_ft"])]
        d = float(np.hypot(*(pads.loc[pads["pad_id"] == p, ["cx", "cy"]].iloc[0].to_numpy(float) - np.array([me["cx"], me["cy"]]))) / MI)
        panels.append((f"Drilled: DSU {p}, {d:.1f} mi away", list(zip(g["code"], g["x_ft"], g["z_ft"], strict=True))))
    zs = [z for _, rows in panels for _, _, z in rows]
    fig, axes = plt.subplots(1, len(panels), figsize=(4.2 * len(panels), 6.2), sharey=True)
    for ax, (title, rows) in zip(np.atleast_1d(axes), panels, strict=True):
        for c, x, z in rows:
            ax.scatter(x, z, s=46, color=_color(c), edgecolor="white", linewidth=0.6, zorder=3)
        ax.set_title(f"{title}\n{len(rows)} laterals", fontsize=10)
        ax.set_xlim(-3300, 3300)
        ax.set_ylim(max(zs) + 200, min(zs) - 200)
        ax.grid(alpha=0.25)
        ax.set_xlabel("offset across section, ft")
    np.atleast_1d(axes)[0].set_ylabel("landing TVD, ft")
    seen = sorted({c for _, rows in panels for c, _, _ in rows}, key=lambda c: (sb.bench_order()[me["basin"]] + [c]).index(c))
    fig.legend(handles=[plt.Line2D([], [], marker="o", ls="", color=_color(c), label=c) for c in seen], loc="lower center", ncol=min(len(seen), 12), frameon=False, fontsize=8)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    f = out / "unit_gunbarrels.png"
    fig.savefig(f, dpi=110)
    plt.close(fig)
    return f.name


# ----------------------------------------------------------------------------
# run
# ----------------------------------------------------------------------------


def run(out: Path, cache: Path, proposal: Path | None, unit: str | None, box_pad: int | None) -> None:
    out.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    P = pull(cache)
    L = laterals(P)
    bench, pair, win = measure(L)
    pair = local_cap(pair, ["basin", "a", "b"], "wps_ab", "box_wps_ab")
    win = local_cap(win, ["basin", "height_ft"], "wps_drilled", "box_wps")
    bench.to_csv(cache / "dsu_bench.csv", index=False)
    pair.to_csv(cache / "dsu_pair.csv", index=False)
    win.to_csv(cache / "dsu_window.csv", index=False)
    ps = pair_summary(pair, ["basin", "a", "b"])
    ps.round(2).to_csv(out / "pair_summary.csv", index=False)
    pcty = pair_summary(pair[pair["county"].notna()], ["basin", "county", "a", "b"])
    pcty[pcty["dsu_a"] + pcty["dsu_b"] >= 20].round(2).to_csv(out / "pair_by_county.csv", index=False)
    ws = window_summary(win)
    ws.round(2).to_csv(out / "window_summary.csv", index=False)
    over = pair[(pair["stick_lat_a"] > 0) & (pair["stick_lat_b"] > 0) & (pair["excess_max"] > OVER_TOL)]
    over.drop(columns=["cx", "cy"]).round(1).to_csv(out / "box_pairs_over_local_max.csv", index=False)
    sticks = L[(L["kind"] == "stick") & L["inventory"]]
    man = {"wells": int(P["u"]["api10"].nunique()), "record_sticks": len(P["box"]), "inventory_sticks": int(P["box"]["inventory"].sum()),
           "inventory_laterals": len(sticks), "dsus": len(P["pads"]), "dsu_with_laterals": int(L.groupby(["basin", "pad_id"]).ngroups),
           "laterals_off_section_pct": float(100 * (~L["in_section"]).mean()),
           "sets": sorted(int(s) for s in P["box"]["set_id"].unique()), "identity_sticks_once": bool(P["box"]["location_id"].is_unique),
           "dsu_pairs_over_local_max": len(over), "dsus_over_local_max_any_pair": int(over.groupby(["basin", "pad_id"]).ngroups)}
    if proposal and unit:
        order = sb.bench_order()["delaware"]
        U, bt, pt = unit_tables(proposal, unit, order)
        bt.round(1).to_csv(out / "unit_bench.csv", index=False)
        pt.round(1).to_csv(out / "unit_pairs_windows.csv", index=False)
        if box_pad is not None:
            pair[pair["pad_id"] == box_pad].drop(columns=["cx", "cy"]).round(1).to_csv(out / "unit_box_pad_pairs.csv", index=False)
            win[win["pad_id"] == box_pad].drop(columns=["cx", "cy"]).round(1).to_csv(out / "unit_box_pad_windows.csv", index=False)
            man["unit_card"] = card(U, L, P["pads"], box_pad, out)
        man["unit"] = {"label": U["label"], "existing_in_unit": U["n_existing"], **{k: len(v) for k, v in U["plans"].items()}}
    (out / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    print(json.dumps(man, indent=1))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--cache", required=True, type=Path)
    ap.add_argument("--proposal", type=Path, default=None)
    ap.add_argument("--unit", default=None)
    ap.add_argument("--box-pad", type=int, default=None)
    a = ap.parse_args(argv)
    run(a.out, a.cache, a.proposal, a.unit, a.box_pad)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
