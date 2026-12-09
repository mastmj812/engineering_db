"""BOX sticks, flow units step 2: a flow-unit rule (--rule) scored against its bars (read-only).

    python -m scripts.box_sticks_flow_screen --out docs/box_sticks/flow-units-<date> --cache runs/flow_units/cache
        --runs <deal-intake run dir> [<run dir> ...] [--unit 12997 --box-pad 11341] [--rule flow_unit_2 --cards 12]

Uses the step 1 pull (scripts.box_sticks_flow_units). Produces the list of flagged record BOX sticks, the bar results
(docs/box_sticks/flow-units-2026-12-08/BARS.md, BARS2.md), the back-test against reviewer calls in deal-intake runs and the
flagged oil EUR of the record forecast runs. Nothing is written to the warehouse.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shapely
import yaml
from scipy.spatial import cKDTree

from box import tag_scoreboard as sb
from box.sticks import flow_units as fu
from dealintake.render.review import (
    BENCH_COLOR,  # the standard bench colours (narvi / anduin)
)
from scripts import box_sticks_flow_units as s1

MI = s1.MI
RADII_MI = (5.0, 10.0)
SECOND_LOOK_FT = 600.0
CARD_SEED = 20261208
OUTLIER_GAP = 2.0                  # G12: cap DSU this many laterals per section above the second-highest

_EUR_SQL = """
SELECT s.location_id, r.run_id, r.basin AS run_basin, s.eur AS oil_eur
FROM box.pud_forecast_stream s JOIN box.forecast_run r ON r.run_id = s.run_id AND r.is_record AND r.basin IN ('delaware', 'midland')
WHERE s.stream = 'oil'
"""


def pull_eur(cache: Path) -> pd.DataFrame:
    f = cache / "fu_eur.pkl"
    if f.exists():
        return pd.read_pickle(f)
    from etl.db import get_connection

    with get_connection() as conn:
        e = sb._read(conn, _EUR_SQL, {})
    e["oil_eur"] = pd.to_numeric(e["oil_eur"], errors="coerce")
    e.to_pickle(f)
    return e


class Precedent:
    """Drilled density by bench set, per DSU, and the local cap read from it."""

    def __init__(self, L: pd.DataFrame, pads: pd.DataFrame, height_ft: float, rank: int = 2) -> None:
        W = L[(L["kind"] == "well") & L["in_section"] & ~L["planned"] & np.isfinite(L["z_ft"])]
        self.h, self.rank = height_ft, rank
        self.wells = {k: (g["code"].to_numpy(), g["x_ft"].to_numpy(float), g["z_ft"].to_numpy(float)) for k, g in W.groupby(["basin", "pad_id"])}
        self.keys: dict[str, list] = {}
        self.tree: dict[str, cKDTree] = {}
        cen = pads.set_index(["basin", "pad_id"])[["cx", "cy"]]
        for b in sorted({k[0] for k in self.wells}):
            ks = [k for k in self.wells if k[0] == b]
            self.keys[b] = ks
            self.tree[b] = cKDTree(cen.loc[ks].to_numpy(float))
        self.memo: dict[tuple, float] = {}

    def drilled(self, key: tuple, S: frozenset) -> float:
        k = (key, S)
        if k not in self.memo:
            code, x, z = self.wells[key]
            m = np.isin(code, list(S))
            self.memo[k] = fu.window_max(x[m], z[m], self.h)[0] if m.sum() >= fu.MIN_SLOTS else float("nan")
        return self.memo[k]

    def cap_fn(self, basin: str, cx: float, cy: float):
        near = [[self.keys[basin][j] for j in self.tree[basin].query_ball_point([cx, cy], r * MI)] for r in RADII_MI] if basin in self.tree else [[], []]
        memo: dict[frozenset, tuple] = {}
        setter: dict[frozenset, int | None] = {}

        def cap_of(S: frozenset) -> float | None:
            if S not in memo:
                memo[S] = (None, 0, None, None)
                for r, ks in zip(RADII_MI, near, strict=True):
                    kv = [(a, k) for a, k in ((self.drilled(k, S), k) for k in ks) if np.isfinite(a)]
                    v = [a for a, _ in kv]
                    c = fu.second_highest(v, self.rank)
                    if c is not None:
                        memo[S] = (c, len(v), r, fu.second_highest(v, 2))
                        setter[S] = min((int(k[1]) for a, k in kv if a == c), default=None)   # the drilled DSU the cap is read at (lowest id on a tie)
                        break
            return memo[S][0]

        cap_of.memo = memo  # type: ignore[attr-defined]
        cap_of.setter = setter  # type: ignore[attr-defined]
        return cap_of


def weakness_fn(u: pd.DataFrame):
    """bench -> drilled wells of that tag (planned surveys excluded) within 5 mi of a point."""
    w = u[~u["planned"].fillna(False).astype(bool)]
    trees = {k: cKDTree(g[["x", "y"]].to_numpy(float)) for k, g in w.groupby(["basin", "live"])}

    def at(basin: str, cx: float, cy: float, benches: set[str]) -> dict[str, int]:
        return {c: (len(trees[(basin, c)].query_ball_point([cx, cy], RADII_MI[0] * MI)) if (basin, c) in trees else 0) for c in benches}

    return at


def screen(L: pd.DataFrame, P: dict, height_ft: float = fu.RULE_WINDOW_FT, tol: float = fu.RULE_TOL_LATERALS, rank: int = 2,
           pooled: bool = False, rule: dict | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(flagged stick laterals, one row per bench row flagged, one row per DSU with sticks). pooled = substitute benches
    count as one target (fu.SUBSTITUTES, or the rule's own list). rule = a fu.RULES entry: its precedent window, yield
    order and alternates."""
    rule = rule or {}
    tg = {b: fu.targets(v) for b, v in rule.get("substitutes", fu.SUBSTITUTES).items()} if pooled else {}
    prec = Precedent(L, P["pads"], max(height_ft, rule.get("precedent_ft", height_ft)), rank)
    weak = weakness_fn(P["u"])
    Lz = L[L["in_section"] & np.isfinite(L["z_ft"]) & ((L["kind"] == "well") | L["inventory"])]
    flags, log, dsu = [], [], []
    for (basin, pad), g in Lz.groupby(["basin", "pad_id"], sort=True):
        stick = (g["kind"] == "stick").to_numpy()
        if not stick.any():
            continue
        code, x, z = g["code"].to_numpy(), g["x_ft"].to_numpy(float), g["z_ft"].to_numpy(float)
        cx, cy = float(g["cx"].iloc[0]), float(g["cy"].iloc[0])
        cap_of = prec.cap_fn(basin, cx, cy)
        t_of = tg.get(basin) or None
        benches = set(code[stick])
        benches |= {m for c in benches for m in (t_of or {}).get(c, ())}
        rows, unjudged, left = fu.screen_dsu(code, x, z, stick, cap_of, weak(basin, cx, cy, benches), height_ft, tol, t_of,
                                             rule.get("yields", {}).get(basin), rule.get("alternates", {}).get(basin))
        gone = {r["bench"] for r in rows}
        for r in rows:
            _, n, rad, second = cap_of.memo[frozenset(r["benches"].split("+"))]
            log.append({"basin": basin, "pad_id": pad, "step": len(log), **r, "cap_dsus": n, "cap_radius_mi": rad, "cap_second": second,
                        "cap_pad_id": cap_of.setter.get(frozenset(r["benches"].split("+")))})
        hit = g[stick & np.isin(code, list(gone))]
        flags.append(hit[["id", "basin", "pad_id", "code", "z_ft", "x_ft"]])
        dsu.append({"basin": basin, "pad_id": pad, "stick_laterals": int(stick.sum()), "flagged_laterals": len(hit), "rows_flagged": len(rows),
                    "windows_unjudged": unjudged, "left_excess": float(left["excess"]) if left else 0.0,
                    "left_over": bool(left and left["excess"] >= tol)})
    F = pd.concat(flags, ignore_index=True).rename(columns={"id": "location_id"})
    F["location_id"] = F["location_id"].astype("int64")
    return F, pd.DataFrame(log), pd.DataFrame(dsu)


# ----------------------------------------------------------------------------
# back-test against reviewer calls
# ----------------------------------------------------------------------------


def backtest(runs: list[Path], flagged: set[int], record: set[int]) -> pd.DataFrame:
    rows = []
    for run in runs:
        prop = json.loads((run / "proposal.json").read_text(encoding="utf-8"))
        by = yaml.safe_load((run / "benches.yaml").read_text(encoding="utf-8"))
        units_y = by.get("units", by)
        for u in prop["units"]:
            g, yb = u["gunbarrel"], (units_y.get(u["label"]) or {}).get("benches", {})
            box = pd.DataFrame([b for b in g.get("box", []) if b.get("relation") != "outside" and int(b["stick_id"]) in record])
            if not len(box):
                continue
            for bench, b in box.groupby("bench"):
                ids = {int(i) for i in b["stick_id"]}
                y = yb.get(bench, {})
                planned = g.get("planned", {}).get(bench)
                state = "kept_box" if planned and planned.get("source") == "box" else "kept_generated" if planned else "off"
                why = str(y.get("why", ""))
                rows.append({"run": run.name, "unit": u.get("dsu_name") or u["label"], "bench": bench, "box_sticks": len(ids), "reviewer": state,
                             "reviewer_call": "REVIEWER" in why, "flagged": len(ids & flagged), "why": why[:110]})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------
# run
# ----------------------------------------------------------------------------


def deal_pads(runs: list[Path], box: pd.DataFrame) -> set:
    """(basin, BOX DSU) pairs that host a stick shown in any unit of the deal runs."""
    ids = set()
    for run in runs:
        for u in json.loads((run / "proposal.json").read_text(encoding="utf-8"))["units"]:
            ids |= {int(b["stick_id"]) for b in u["gunbarrel"].get("box", [])}
    b = box[box["location_id"].isin(ids)]
    return set(zip(b["basin"], b["pad_id"], strict=True))


def _bcolor(code: str) -> str:
    return BENCH_COLOR.get(code, "#9ca3af")


def _gunbarrel(ax, rows, S: frozenset, bands: list[float]) -> None:
    """rows = (bench, offset ft, tvd ft, kind) with kind 'well' | 'stick' | 'flag'. Benches outside S are faded."""
    for top in bands:
        ax.axhspan(top, top + fu.RULE_WINDOW_FT, color="#fde68a", alpha=0.35, zorder=0)
    for c, x, z, kind in rows:
        al = 1.0 if c in S else 0.4
        if kind == "well":
            ax.scatter(x, z, s=58, marker="s", color=_bcolor(c), edgecolor="black", linewidth=0.8, alpha=al, zorder=3)
        elif kind == "flag":
            ax.scatter(x, z, s=95, marker="X", color=_bcolor(c), edgecolor="black", linewidth=0.9, zorder=4)
        else:
            ax.scatter(x, z, s=58, marker="o", facecolor="white", edgecolor=_bcolor(c), linewidth=2.0, alpha=al, zorder=3)
    ax.set_xlim(-3300, 3300)
    ax.grid(alpha=0.25)
    ax.set_xlabel("offset across section, ft")


def cards(out: Path, L: pd.DataFrame, P: dict, F: pd.DataFrame, log: pd.DataFrame, runs: list[Path], n: int, rank: int, rule: str,
          eur: pd.DataFrame | None = None, seed: int = CARD_SEED, exclude: Path | None = None) -> pd.DataFrame:
    """G11: n cards from flagged DSUs that host no deal-run unit (2/3 Delaware, 1/3 Midland, at least a quarter with an
    alternate; fixed seed). Each card = a map of the neighbourhood (wells of the window's benches in bench colour, every
    developed DSU labelled with the density it drilled in those benches), the DSU's gunbarrel, the gunbarrels of the DSU
    that sets the cap and of the two nearest developed DSUs (lettered on the map), and where BOX sits in the local
    distribution."""
    rng = np.random.default_rng(seed)
    skip = deal_pads(runs, P["box"])
    if exclude is not None:                                              # DSUs already scored on an earlier card set
        ex = pd.read_csv(exclude)
        skip |= set(zip(ex["basin"], ex["pad_id"], strict=True))
    prec_ft = fu.RULES[rule].get("precedent_ft", fu.RULE_WINDOW_FT)
    d = log.groupby(["basin", "pad_id"]).agg(rows=("bench", "size"), alt=("alternate", lambda a: bool((a != "").any()))).reset_index()
    d = d[[(b, p) not in skip for b, p in zip(d["basin"], d["pad_id"], strict=True)]].sort_values(["basin", "pad_id"]).reset_index(drop=True)
    want = {"delaware": round(n * 2 / 3), "midland": n - round(n * 2 / 3)}
    n_alt = max(1, n // 4)
    pick = list(rng.choice(d.index[d["alt"]], size=min(n_alt, int(d["alt"].sum())), replace=False))
    for b, k in want.items():
        have = int((d.loc[pick, "basin"] == b).sum())
        pool = d.index[(d["basin"] == b) & ~d.index.isin(pick)]
        pick += list(rng.choice(pool, size=max(0, min(k - have, len(pool))), replace=False))
    chosen = d.loc[pick[:n]].sort_values(["basin", "pad_id"]).reset_index(drop=True)

    prec = Precedent(L, P["pads"], prec_ft, rank)
    pads = P["pads"].set_index(["basin", "pad_id"])
    u = P["u"]
    op = u.drop_duplicates("api10").set_index("api10")["operator"]
    order = sb.bench_order()
    Lz = L[L["in_section"] & np.isfinite(L["z_ft"]) & ((L["kind"] == "well") | L["inventory"])]
    Lw = L[(L["kind"] == "well") & L["in_section"] & ~L["planned"]]
    gone_ids = set(F["location_id"].astype(str))
    real = u[~u["planned"].fillna(False).astype(bool)]
    box_e = P["box"][P["box"]["inventory"]].merge(eur[["location_id", "oil_eur"]], on="location_id", how="left") if eur is not None else None
    (out / "cards").mkdir(exist_ok=True)
    for old in (out / "cards").glob("card_*.png"):
        old.unlink()
    idx = []
    for i, c in chosen.iterrows():
        basin, pad = c["basin"], c["pad_id"]
        g = Lz[(Lz["basin"] == basin) & (Lz["pad_id"] == pad)]
        lg = log[(log["basin"] == basin) & (log["pad_id"] == pad)]
        r0 = lg.iloc[0]
        S = frozenset(r0["benches"].split("+"))
        rad = float(r0["cap_radius_mi"])
        me = pads.loc[(basin, pad)]
        cx, cy = float(me["cx"]), float(me["cy"])
        ks = [prec.keys[basin][j] for j in prec.tree[basin].query_ball_point([cx, cy], rad * MI)]
        loc = [(prec.drilled(k, S), k, float(np.hypot(pads.loc[k, "cx"] - cx, pads.loc[k, "cy"] - cy)) / MI) for k in ks]
        loc = [t for t in loc if np.isfinite(t[0])]
        others = [t for t in loc if t[1][1] != pad]
        cap_k = max(loc, key=lambda t: t[0])
        comp = ([cap_k] if cap_k[1][1] != pad else []) + [t for t in sorted(others, key=lambda t: t[2]) if t[1] != cap_k[1]][:2]
        letter = {t[1]: "ABC"[j] for j, t in enumerate(comp)}

        fig = plt.figure(figsize=(21, 11.6))
        gs = fig.add_gridspec(3, 2 + len(comp), height_ratios=[4.6, 0.9, 1.15], width_ratios=[3.6, 1.15] + [1.0] * len(comp), hspace=0.34, wspace=0.14)

        # ---- map ----
        ax = fig.add_subplot(gs[:, 0])
        half = (rad + 0.6) * MI
        view = shapely.box(cx - half, cy - half, cx + half, cy + half)
        pb = P["pads"][(P["pads"]["basin"] == basin)]
        pb = pb[shapely.intersects(pb["geom"].to_numpy(), view)]
        for geom in pb["geom"]:
            ax.plot(*np.asarray(geom.exterior.coords).T, color="#e5e7eb", lw=0.4, zorder=1)
        ub = u[(u["basin"] == basin)]
        ub = ub[shapely.intersects(ub["geom"].to_numpy(), view)]
        for geom, code, planned in zip(ub["geom"], ub["live"], ub["planned"].fillna(False), strict=True):
            hit = code in S and not planned
            ax.plot(*np.asarray(geom.coords).T, color=_bcolor(code) if hit else "#d1d5db", lw=2.0 if hit else 0.35, zorder=3 if hit else 2)
        ax.plot(*np.asarray(me["geom"].exterior.coords).T, color="black", lw=2.4, zorder=6)
        th = np.linspace(0, 2 * np.pi, 200)
        ax.plot(cx + rad * MI * np.cos(th), cy + rad * MI * np.sin(th), color="#6b7280", lw=0.9, ls="--", zorder=1)
        for v, k, _dist in others:
            kx, ky = float(pads.loc[k, "cx"]), float(pads.loc[k, "cy"])
            if k in letter:
                ax.plot(*np.asarray(pads.loc[k, "geom"].exterior.coords).T, color="black", lw=1.3, zorder=5)
            ax.text(kx, ky, f"{letter[k]}: {v:.1f}" if k in letter else f"{v:.1f}", ha="center", va="center", fontsize=9.5 if k in letter else 7.5,
                    fontweight="bold" if k in letter else "normal", zorder=7, bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "black" if k in letter else "none", "alpha": 0.85})
        ax.text(cx, cy, f"BOX {r0['wps']:.1f}", ha="center", va="center", fontsize=10, fontweight="bold", color="white", zorder=8, bbox={"boxstyle": "round,pad=0.2", "fc": "black", "ec": "black"})
        # one producer per window bench to look up in anduin: the nearest to the DSU centre
        benches_all = [b for b in order[basin] if b in set().union(*(set(x.split("+")) for x in lg["benches"]))]
        find = []
        for b in benches_all:
            cand = real[(real["basin"] == basin) & (real["live"] == b)]
            if not len(cand):
                continue
            dd = np.hypot(cand["x"].to_numpy(float) - cx, cand["y"].to_numpy(float) - cy)
            w1 = cand.iloc[int(dd.argmin())]
            find.append(f"{b} {w1['api10']} ({dd.min() / MI:.1f} mi)")
            if dd.min() <= half:
                ax.annotate(f"{b}  API10 {w1['api10']}", (float(w1["x"]), float(w1["y"])), xytext=[(16, 16), (16, -26), (-130, 34), (-130, -44)][len(find) % 4 - 1], textcoords="offset points", fontsize=8, zorder=9,
                            arrowprops={"arrowstyle": "-", "color": "black", "lw": 0.8}, bbox={"boxstyle": "round,pad=0.2", "fc": "white", "ec": _bcolor(b), "lw": 1.6})
        ax.set_xlim(cx - half, cx + half)
        ax.set_ylim(cy - half, cy + half)
        ax.set_aspect("equal")
        ticks = np.arange(-int(rad), int(rad) + 1, 1 if rad <= 5 else 2)
        ax.set_xticks(cx + ticks * MI, [f"{t:+d}" for t in ticks])
        ax.set_yticks(cy + ticks * MI, [f"{t:+d}" for t in ticks])
        ax.set_xlabel("miles east of the DSU centre (north up)")
        ax.set_title(f"Card {i + 1}: {basin.title()} DSU {pad} ({me['pad_name']}), outlined bold\n"
                     f"Coloured lines = producing wells of {' + '.join(sorted(S, key=order[basin].index))}; grey = wells of other benches.\n"
                     f"Numbers = laterals per section each DSU DRILLED in those benches within {prec_ft:.0f} ft of TVD.\n"
                     f"A / B / C = the gunbarrels at right. Dashed ring = {rad:.0f} mi (where the cap is read).", fontsize=9.5, loc="left")

        # ---- gunbarrels ----
        bands = [float(t) for t in lg["top_ft"]]
        rows = [(r["code"], r["x_ft"], r["z_ft"], "well" if r["kind"] == "well" else "flag" if r["id"] in gone_ids else "stick") for _, r in g.iterrows()]
        zs = [r[2] for r in rows]
        panels = [(fig.add_subplot(gs[0, 1]), rows, f"THIS DSU: BOX plan\n{sum(r[3] != 'well' for r in rows)} BOX stick laterals\n{sum(r[3] == 'well' for r in rows)} producers", bands)]
        for j, (v, k, dist) in enumerate(comp):
            code, x, z = prec.wells[k]
            w = Lw[(Lw["basin"] == basin) & (Lw["pad_id"] == k[1])]
            ops = op.reindex(w["id"]).dropna()
            yrs = pd.to_datetime(w["fp"]).dt.year.dropna()
            who = f"{str(ops.mode().iloc[0])[:22]}, {int(yrs.min())}-{int(yrs.max())}" if len(ops) and len(yrs) else ""
            ws = w[w["code"].isin(S)]
            who += f"\nAPI10 {ws['id'].iloc[0]} ({ws['code'].iloc[0]})" if len(ws) else ""
            role = "SETS THE CAP" if k == cap_k[1] else "nearest developed"
            panels.append((fig.add_subplot(gs[0, 2 + j], sharey=panels[0][0]), [(cc, xx, zz, "well") for cc, xx, zz in zip(code, x, z, strict=True)],
                           f"{'ABC'[j]}: DSU {k[1]}, {dist:.1f} mi\n{role}: {v:.1f} per section\n{who}", []))
            zs += list(z)
        for pax, prow, title, pb_ in panels:
            _gunbarrel(pax, prow, S, pb_)
            pax.set_title(title, fontsize=8.5)
        xlim = max(3300.0, 250.0 + max(abs(r[1]) for _, prow, *_ in panels for r in prow))      # a 2-mile-wide DSU must not be clipped
        for pax, *_ in panels:
            pax.set_xlim(-xlim, xlim)
        panels[0][0].set_ylim(max(zs) + 200, min(zs) - 200)
        panels[0][0].set_ylabel("landing TVD, ft")
        for pax, *_ in panels[1:]:
            pax.tick_params(labelleft=False)

        # ---- where BOX sits in the local distribution ----
        ax = fig.add_subplot(gs[1, 1:3])
        vals = np.array([t[0] for t in others])
        ax.scatter(vals, rng.uniform(-0.25, 0.25, len(vals)), s=30, color="#6b7280", zorder=3)
        for v, k, _dist in comp:
            j = comp.index((v, k, _dist))
            ax.annotate("ABC"[j], (v, 0.38 + 0.3 * (j % 2)), ha="center", fontsize=9, fontweight="bold")
        ax.axvline(float(r0["cap_wps"]), color="black", lw=1.5)
        ax.text(float(r0["cap_wps"]), -0.62, f"cap {r0['cap_wps']:.1f}", ha="center", va="top", fontsize=8.5)
        ax.scatter([float(r0["wps"])], [0], s=150, marker="D", color="black", zorder=4)
        ax.text(float(r0["wps"]), -0.62, f"BOX {r0['wps']:.1f}", ha="center", va="top", fontsize=8.5, fontweight="bold")
        ax.set_ylim(-1.1, 1.15)
        ax.set_yticks([])
        ax.set_xlim(0, max(float(r0["wps"]), float(vals.max()) if len(vals) else 0.0) * 1.08)
        ax.set_xlabel(f"laterals per section in {' + '.join(sorted(S, key=order[basin].index))}\none grey dot per developed DSU within {rad:.0f} mi ({len(vals)} DSUs); diamond = the BOX plan", fontsize=8.5)

        # ---- legend + plain-language caption ----
        ax = fig.add_subplot(gs[1, 3:])
        ax.axis("off")
        seen = [cc for cc in order[basin] if cc in ({r[0] for r in rows} | {cc for _, k, _ in comp for cc in prec.wells[k][0]})]
        h = [plt.Line2D([], [], marker="s", ls="", color="#6b7280", markeredgecolor="black", markersize=8, label="producer (drilled)"),
             plt.Line2D([], [], marker="o", ls="", markerfacecolor="white", markeredgecolor="#6b7280", markeredgewidth=2, markersize=8, label="BOX stick, kept"),
             plt.Line2D([], [], marker="X", ls="", color="#6b7280", markeredgecolor="black", markersize=10, label="BOX stick, FLAGGED"),
             plt.Rectangle((0, 0), 1, 1, color="#fde68a", alpha=0.5, label="300 ft window that is over")]
        h += [plt.Line2D([], [], marker="s", ls="", color=_bcolor(cc), markersize=8, label=cc) for cc in seen]
        ax.legend(handles=h, loc="center left", ncol=3, frameon=False, fontsize=8.5, borderaxespad=0)
        lines = []
        for _, r in lg.iterrows():
            t = (f"{r['bench']} row flagged ({int(((g['code'] == r['bench']) & (g['kind'] == 'stick')).sum())} laterals): the {r['benches'].replace('+', ' + ')} window plans {int(r['laterals'])} laterals = "
                 f"{r['wps']:.1f} per section; the most drilled nearby is {r['cap_wps']:.1f} ({r['excess']:.1f} laterals over). "
                 + (f"{r['bench']} gives way to {str(r['yields_to']).replace('+', ' and ')} by the stated order." if isinstance(r.get("yields_to"), str) and r.get("yields_to")
                    else f"{r['bench']}'s target has {int(r['drilled_nearby'])} drilled wells within 5 mi, the fewest in the window."))
            if isinstance(r["alternate"], str) and r["alternate"]:
                t += f" EITHER/OR: flagging {r['alternate'].replace('+', ' or ')} instead " + ("also clears it." if r["alternate_clears"] else "would NOT clear it.")
            lines.append(t)
        ax = fig.add_subplot(gs[2, 1:])
        ax.axis("off")
        if box_e is not None:
            bp = box_e[(box_e["basin"] == basin) & (box_e["pad_id"] == pad) & box_e["oil_eur"].notna()]
            per = [f"{b} {1e-3 * g_['oil_eur'].sum() / (g_['completed_lateral_ft'].sum() / 1000.0):.1f}" for b in benches_all for g_ in [bp[bp["code"] == b]] if len(g_)]
            if per:
                lines.append("BOX record forecast in this DSU, oil EUR per 1,000 ft (Mbbl, 50-yr technical, sum of EUR over sum of lateral): " + "; ".join(per) + ".")
        if find:
            lines.append("Find in anduin, nearest producer per bench: " + "; ".join(find) + ".")
        ax.text(0.0, 1.0, "\n".join(textwrap.fill(t, 150) for t in lines), fontsize=9.5, va="top", transform=ax.transAxes)
        name = f"card_{i + 1:02d}_{basin}_{pad}.png"
        fig.savefig(out / "cards" / name, dpi=100, bbox_inches="tight")
        plt.close(fig)
        idx.append({"card": i + 1, "basin": basin, "pad_id": pad, "file": name, "flags": " | ".join(lines), "verdict": ""})
    t = pd.DataFrame(idx)
    if not (out / "cards" / "cards.csv").exists():                       # never overwrite the reviewer's verdicts
        t.to_csv(out / "cards" / "cards.csv", index=False)
    return t


def redraw_cards(out: Path, cache: Path, runs: list[Path], n: int, rule: str, seed: int = CARD_SEED, exclude: Path | None = None) -> None:
    """Redraw the cards only (same seed, same DSUs); the scored outputs in out/ are not rewritten."""
    cfg = fu.RULES[rule]
    P = s1.pull(cache)
    L = s1.laterals(P)
    F, log, _ = screen(L, P, tol=cfg["tol"], rank=cfg["rank"], pooled=cfg["targets"], rule=cfg)
    cards(out, L, P, F, log, runs, n, cfg["rank"], rule, pull_eur(cache), seed, exclude)


def run(out: Path, cache: Path, runs: list[Path], unit: str | None, box_pad: int | None, rule: str = fu.RULE, n_cards: int = 0,
        seed: int = CARD_SEED, exclude: Path | None = None) -> dict:
    cfg = fu.RULES[rule]
    tol, rank, pooled = cfg["tol"], cfg["rank"], cfg["targets"]
    out.mkdir(parents=True, exist_ok=True)
    P = s1.pull(cache)
    L = s1.laterals(P)
    F, log, dsu = screen(L, P, tol=tol, rank=rank, pooled=pooled, rule=cfg)
    F2, _, dsu2 = screen(L, P, tol=tol, rank=rank, pooled=pooled, rule=cfg)   # F8: the same pull, again
    digest = [hashlib.sha256(pd.util.hash_pandas_object(f.sort_values(["location_id", "x_ft"]), index=False).to_numpy().tobytes()).hexdigest() for f in (F, F2)]
    box = P["box"]
    inv_lat = L[(L["kind"] == "stick") & L["inventory"] & L["in_section"]]
    eur = pull_eur(cache)
    sticks = F.drop_duplicates("location_id").merge(box[["location_id", "well_name", "n_legs", "inventory", "spacing_ft"]], on="location_id", how="left")
    sticks = sticks.merge(eur, on="location_id", how="left")
    legs_flagged = F.groupby("location_id").size()
    all_inv = box[box["inventory"]].merge(eur, on="location_id", how="left")

    by = []
    for (basin, code), g in sticks.groupby(["basin", "code"]):
        a = all_inv[(all_inv["basin"] == basin) & (all_inv["code"] == code)]
        by.append({"basin": basin, "bench": code, "inventory_sticks": len(a), "flagged_sticks": len(g), "flagged_pct": 100 * len(g) / max(len(a), 1),
                   "inventory_oil_mmbbl": a["oil_eur"].sum() / 1e6, "flagged_oil_mmbbl": g["oil_eur"].sum() / 1e6, "flagged_with_forecast": int(g["oil_eur"].notna().sum())})
    by = pd.DataFrame(by)
    bt = backtest(runs, set(sticks["location_id"]), set(box["location_id"]))

    bars: dict = {}
    if box_pad is not None:
        d = box[(box["pad_id"] == box_pad) & box["inventory"]]
        fl = sticks[sticks["pad_id"] == box_pad]
        per = {c: (int((fl["code"] == c).sum()), int((d["code"] == c).sum())) for c in sorted(set(d["code"]))}
        bars["F1"] = {"flagged_of_sticks": {c: f"{a} of {b}" for c, (a, b) in per.items()}, "pass": all(per.get(c, (0, 1))[0] == per.get(c, (0, 1))[1] for c in ("BS2_C", "WCXY"))}
        bars["F2"] = {"flagged_in_kept": {c: per.get(c, (0, 0))[0] for c in ("BS2_S", "BS3_C", "BS3_S", "WCA_1")}, "pass": all(per.get(c, (0, 0))[0] == 0 for c in ("BS2_S", "BS3_C", "BS3_S", "WCA_1"))}
        log[log["pad_id"] == box_pad].round(2).to_csv(out / "screen_unit_log.csv", index=False)
    kept = bt[bt["reviewer"] == "kept_box"]
    off = bt[bt["reviewer"] == "off"]
    bars["F3"] = {"kept_rows": len(kept), "kept_rows_flagged": int((kept["flagged"] > 0).sum()), "pct": float(100 * (kept["flagged"] > 0).mean()) if len(kept) else None,
                  "pass": bool(len(kept) and (kept["flagged"] > 0).mean() <= 0.10)}
    bars["F4"] = {"off_rows": len(off), "off_rows_flagged": int((off["flagged"] > 0).sum()), "reviewer_call_rows": int(off["reviewer_call"].sum()),
                  "reviewer_call_rows_flagged": int((off["reviewer_call"] & (off["flagged"] > 0)).sum())}
    size = {b: {"inventory_laterals": int((inv_lat["basin"] == b).sum()), "flagged_laterals": int((F["basin"] == b).sum())} for b in sorted(set(inv_lat["basin"]))}
    for v in size.values():
        v["pct"] = 100 * v["flagged_laterals"] / v["inventory_laterals"]
    bars["F5"] = {**size, "pass": all(1.0 <= v["pct"] <= 8.0 for v in size.values())}
    bars["F6"] = {"dsus_left_over": int(dsu["left_over"].sum()), "pass": int(dsu["left_over"].sum()) == 0}
    legs_all = inv_lat.groupby("id").size()
    legs_all.index = legs_all.index.astype("int64")
    partial = int((legs_flagged != legs_all.reindex(legs_flagged.index)).sum())
    bars["F7"] = {"flagged_not_inventory": int((~sticks["inventory"].fillna(False).astype(bool)).sum()), "sticks_partly_flagged": partial,
                  "pass": bool(sticks["inventory"].fillna(False).all() and partial == 0)}
    bars["F8"] = {"digests": digest, "pass": digest[0] == digest[1] and dsu.equals(dsu2)}
    lost_all = dsu[(dsu["flagged_laterals"] == dsu["stick_laterals"])]
    bars["F9"] = {"dsus_losing_all": len(lost_all), "pass": len(lost_all) == 0}

    if pooled and box_pad is not None:
        lu = log[log["pad_id"] == box_pad]
        need = log[log["alternate"] == ""]                                # a flag with no alternate must have no second stick row of its target in the window
        bars["F10"] = {"unit_wcxy_alternate": "+".join(lu.loc[lu["bench"] == "WCXY", "alternate"]), "flags_with_alternate": int((log["alternate"] != "").sum()),
                       "alternates_that_clear": int((log["alternate_clears"] == True).sum()), "flags_without": len(need),
                       "pass": bool((lu.loc[lu["bench"] == "WCXY", "alternate"] == "BS3_S").any())}
        if "alternates" in cfg:                                           # restated (BARS3 H10): alternates only inside the flagged window
            inside = all(set(a.split("+")) <= set(b.split("+")) for a, b in zip(log["alternate"], log["benches"], strict=True) if a)
            bars["F10"]["alternates_inside_window"] = bool(inside)
            bars["F10"]["pass"] = bool(inside and (lu.loc[lu["bench"] == "WCXY", "alternate"] == "").all())
    if rank == 1:
        gap = log["cap_wps"] - log["cap_second"]
        F_r2, _, _ = screen(L, P, tol=tol, rank=2, pooled=pooled, rule=cfg)
        bars["F12"] = {"rows_flagged": len(log), "rows_on_an_outlier_cap": int((gap > OUTLIER_GAP).sum()), "pct": float(100 * (gap > OUTLIER_GAP).mean()),
                       "median_gap": float(gap.median()), "flagged_sticks_at_second_highest": int(F_r2["location_id"].nunique())}
    _, _, dsu600 = screen(L, P, SECOND_LOOK_FT, tol=tol, rank=rank, pooled=pooled, rule=cfg)
    F600, _, _ = screen(L[~((L["kind"] == "stick") & L["id"].isin(set(F["location_id"].astype(str))))], P, SECOND_LOOK_FT, tol=tol, rank=rank, pooled=pooled, rule=cfg)
    vs1 = {}
    for name, prev in (("flow_unit_1", out.parent / "flow_unit_flags.csv"), ("flow_unit_2", out.parent / "flow_unit_2" / "flow_unit_flags.csv")):
        if rule != name and prev.exists():
            a, b = set(pd.read_csv(prev)["location_id"]), set(sticks["location_id"])
            vs1[name] = {name: len(a), rule: len(b), "in_both": len(a & b), "new": len(b - a), "dropped": len(a - b)}
    man = {"rule": rule, "window_ft": fu.RULE_WINDOW_FT, "tol_laterals": tol, "cap": "maximum" if rank == 1 else "second-highest", "targets": cfg.get("substitutes", fu.SUBSTITUTES) if pooled else None,
           "precedent_ft": cfg.get("precedent_ft", fu.RULE_WINDOW_FT), "yields": cfg.get("yields"),
           "vs_flow_unit_1": vs1,
           "dsus_with_sticks": len(dsu), "dsus_flagged": int((dsu["rows_flagged"] > 0).sum()), "bench_rows_flagged": len(log),
           "flagged_sticks": len(sticks), "inventory_sticks": int(box["inventory"].sum()), "flagged_sticks_pct": 100 * len(sticks) / int(box["inventory"].sum()),
           "flagged_oil_mmbbl": float(sticks["oil_eur"].sum() / 1e6), "inventory_oil_mmbbl": float(all_inv["oil_eur"].sum() / 1e6),
           "flagged_sticks_with_forecast": int(sticks["oil_eur"].notna().sum()), "dsus_with_unjudged_windows": int((dsu["windows_unjudged"] > 0).sum()),
           "second_look_600ft": {"alone_flagged_laterals": int(dsu600["flagged_laterals"].sum()), "after_300ft_rule_more_laterals": len(F600)},
           "bars": bars, "all_bars_pass": all(v.get("pass", True) for v in bars.values())}
    sticks.drop(columns=["x_ft"]).round(1).to_csv(out / "flow_unit_flags.csv", index=False)
    log.round(2).to_csv(cache / "screen_log.csv", index=False)
    dsu.to_csv(cache / "screen_dsu.csv", index=False)
    by.round(2).to_csv(out / "screen_by_bench.csv", index=False)
    bt.to_csv(out / "screen_backtest.csv", index=False)
    top = dsu.sort_values("flagged_laterals", ascending=False).head(10)
    top.to_csv(out / "screen_top10_dsu.csv", index=False)
    (out / "screen_manifest.json").write_text(json.dumps(man, indent=1, default=str), encoding="utf-8")
    print(json.dumps(man, indent=1, default=str))

    if unit and box_pad is not None and runs:
        prop = next(r for r in runs if any(unit in x["label"] for x in json.loads((r / "proposal.json").read_text(encoding="utf-8"))["units"])) / "proposal.json"
        U, _, _ = s1.unit_tables(prop, unit, sb.bench_order()["delaware"])
        g = next(x for x in json.loads(prop.read_text(encoding="utf-8"))["units"] if unit in x["label"])["gunbarrel"]
        ex = U["plans"]["BOX full"][: U["n_existing"]]
        gone = set(sticks["location_id"])
        U["plans"] = {"BOX full": U["plans"]["BOX full"],
                      f"Screened ({rule})": ex + [(b["bench"], float(b["offset_ft"]), float(b["tvd_ft"])) for b in g["box"] if b.get("relation") != "outside" and int(b["stick_id"]) not in gone],
                      "Reviewer plan": U["plans"]["Reviewer plan"]}
        f = s1.card(U, L, P["pads"], box_pad, out, n_offsets=3)
        (out / f).replace(out / "unit_gunbarrels_screened.png")
    if n_cards:
        cards(out, L, P, F, log, runs, n_cards, rank, rule, eur, seed, exclude)
    return man


def sensitivity(out: Path, cache: Path, runs: list[Path], box_pad: int) -> pd.DataFrame:
    """NOT the rule: how the flag set and the bars move with the cap statistic and the tolerance. For the gate only."""
    P = s1.pull(cache)
    L = s1.laterals(P)
    box, n_inv = P["box"], int(P["box"]["inventory"].sum())
    eur = pull_eur(cache).set_index("location_id")["oil_eur"]
    rows = []
    for rank, name in ((2, "second-highest"), (1, "maximum")):
        for tol in (1.0, 2.0, 3.0):
            F, log, _ = screen(L, P, tol=tol, rank=rank)
            ids = set(F["location_id"])
            bt = backtest(runs, ids, set(box["location_id"]))
            kept = bt[bt["reviewer"] == "kept_box"]
            d = box[(box["pad_id"] == box_pad) & box["location_id"].isin(ids)]
            rows.append({"cap": name, "tol_laterals": tol, "flagged_sticks": len(ids), "flagged_pct": 100 * len(ids) / n_inv,
                         "flagged_oil_mmbbl": float(eur.reindex(list(ids)).sum() / 1e6), "bench_rows": len(log),
                         "unit_rows_flagged": "+".join(sorted(d["code"].unique())), "kept_rows_flagged": f"{int((kept['flagged'] > 0).sum())} of {len(kept)}"})
            print(rows[-1], flush=True)
    t = pd.DataFrame(rows)
    t.round(2).to_csv(out / "screen_sensitivity.csv", index=False)
    return t


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--cache", required=True, type=Path)
    ap.add_argument("--runs", nargs="*", type=Path, default=[])
    ap.add_argument("--unit", default=None)
    ap.add_argument("--box-pad", type=int, default=None)
    ap.add_argument("--sensitivity", action="store_true", help="score the cap statistic x tolerance grid instead of the rule")
    ap.add_argument("--rule", default=fu.RULE, choices=sorted(fu.RULES))
    ap.add_argument("--cards", type=int, default=0, help="gunbarrel cards from flagged DSUs outside the deal runs")
    ap.add_argument("--cards-only", action="store_true", help="redraw the cards without rewriting the scored outputs")
    ap.add_argument("--card-seed", type=int, default=CARD_SEED)
    ap.add_argument("--exclude-cards", type=Path, default=None, help="cards.csv of an earlier card set: its DSUs are not drawn again")
    a = ap.parse_args(argv)
    if a.cards_only:
        redraw_cards(a.out, a.cache, a.runs, a.cards, a.rule, a.card_seed, a.exclude_cards)
        return 0
    if a.sensitivity:
        sensitivity(a.out, a.cache, a.runs, a.box_pad)
        return 0
    run(a.out, a.cache, a.runs, a.unit, a.box_pad, a.rule, a.cards, a.card_seed, a.exclude_cards)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
