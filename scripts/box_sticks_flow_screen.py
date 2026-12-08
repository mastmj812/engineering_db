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
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml
from scipy.spatial import cKDTree

from box import tag_scoreboard as sb
from box.sticks import flow_units as fu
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

        def cap_of(S: frozenset) -> float | None:
            if S not in memo:
                memo[S] = (None, 0, None, None)
                for r, ks in zip(RADII_MI, near, strict=True):
                    v = [a for a in (self.drilled(k, S) for k in ks) if np.isfinite(a)]
                    c = fu.second_highest(v, self.rank)
                    if c is not None:
                        memo[S] = (c, len(v), r, fu.second_highest(v, 2))
                        break
            return memo[S][0]

        cap_of.memo = memo  # type: ignore[attr-defined]
        return cap_of


def weakness_fn(u: pd.DataFrame):
    """bench -> drilled wells of that tag (planned surveys excluded) within 5 mi of a point."""
    w = u[~u["planned"].fillna(False).astype(bool)]
    trees = {k: cKDTree(g[["x", "y"]].to_numpy(float)) for k, g in w.groupby(["basin", "live"])}

    def at(basin: str, cx: float, cy: float, benches: set[str]) -> dict[str, int]:
        return {c: (len(trees[(basin, c)].query_ball_point([cx, cy], RADII_MI[0] * MI)) if (basin, c) in trees else 0) for c in benches}

    return at


def screen(L: pd.DataFrame, P: dict, height_ft: float = fu.RULE_WINDOW_FT, tol: float = fu.RULE_TOL_LATERALS, rank: int = 2,
           pooled: bool = False) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(flagged stick laterals, one row per bench row flagged, one row per DSU with sticks). pooled = substitute benches
    count as one target (fu.SUBSTITUTES)."""
    tg = {b: fu.targets(v) for b, v in fu.SUBSTITUTES.items()} if pooled else {}
    prec = Precedent(L, P["pads"], height_ft, rank)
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
        rows, unjudged, left = fu.screen_dsu(code, x, z, stick, cap_of, weak(basin, cx, cy, benches), height_ft, tol, t_of)
        gone = {r["bench"] for r in rows}
        for r in rows:
            _, n, rad, second = cap_of.memo[frozenset(r["benches"].split("+"))]
            log.append({"basin": basin, "pad_id": pad, "step": len(log), **r, "cap_dsus": n, "cap_radius_mi": rad, "cap_second": second})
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


def cards(out: Path, L: pd.DataFrame, P: dict, F: pd.DataFrame, log: pd.DataFrame, runs: list[Path], n: int, rank: int, rule: str) -> pd.DataFrame:
    """G11: n gunbarrel cards from flagged DSUs that host no deal-run unit. 2/3 Delaware, 1/3 Midland, at least a
    quarter with an alternate. Fixed seed."""
    rng = np.random.default_rng(CARD_SEED)
    skip = deal_pads(runs, P["box"])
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
    prec = Precedent(L, P["pads"], fu.RULE_WINDOW_FT, rank)
    pads = P["pads"].set_index(["basin", "pad_id"])
    order = sb.bench_order()
    Lz = L[L["in_section"] & np.isfinite(L["z_ft"]) & ((L["kind"] == "well") | L["inventory"])]
    gone_ids = set(F["location_id"].astype(str))
    (out / "cards").mkdir(exist_ok=True)
    idx = []
    for i, c in chosen.iterrows():
        basin, pad = c["basin"], c["pad_id"]
        g = Lz[(Lz["basin"] == basin) & (Lz["pad_id"] == pad)]
        lg = log[(log["basin"] == basin) & (log["pad_id"] == pad)]
        S = frozenset(lg.iloc[0]["benches"].split("+"))
        me = pads.loc[(basin, pad)]
        ks = [prec.keys[basin][j] for j in prec.tree[basin].query_ball_point([me["cx"], me["cy"]], RADII_MI[1] * MI)]
        near = sorted(((prec.drilled(k, S), k) for k in ks if k[1] != pad and np.isfinite(prec.drilled(k, S))), reverse=True)[:3]
        fig, axes = plt.subplots(1, 1 + len(near), figsize=(4.4 * (1 + len(near)), 6.4), sharey=True)
        axes = np.atleast_1d(axes)
        zs = list(g["z_ft"])
        ax = axes[0]
        for _, r in g.iterrows():
            col = s1._color(r["code"])
            if r["kind"] == "well":
                ax.scatter(r["x_ft"], r["z_ft"], s=52, marker="s", color=col, edgecolor="black", linewidth=0.7, zorder=3)
            elif r["id"] in gone_ids:
                ax.scatter(r["x_ft"], r["z_ft"], s=70, marker="x", color=col, linewidth=2.0, zorder=4)
            else:
                ax.scatter(r["x_ft"], r["z_ft"], s=46, color=col, edgecolor="white", linewidth=0.6, zorder=3)
        ax.set_title(f"Card {i + 1}: {basin} DSU {pad}\nBOX {int((g['kind'] == 'stick').sum())} sticks + {int((g['kind'] == 'well').sum())} producers (squares); x = flagged", fontsize=9)
        for a, (v, k) in zip(axes[1:], near, strict=True):
            code, x, z = prec.wells[k]
            for cc, xx, zz in zip(code, x, z, strict=True):
                a.scatter(xx, zz, s=52, marker="s", color=s1._color(cc), edgecolor="black", linewidth=0.7, alpha=1.0 if cc in S else 0.25, zorder=3)
            dist = float(np.hypot(pads.loc[k, "cx"] - me["cx"], pads.loc[k, "cy"] - me["cy"])) / MI
            a.set_title(f"Drilled: DSU {k[1]}, {dist:.1f} mi\n{v:.1f} per section in {'+'.join(sorted(S))}", fontsize=9)
            zs += list(z)
        for a in axes:
            a.set_xlim(-3300, 3300)
            a.set_ylim(max(zs) + 200, min(zs) - 200)
            a.grid(alpha=0.25)
            a.set_xlabel("offset across section, ft")
        axes[0].set_ylabel("landing TVD, ft")
        txt = "; ".join(f"{r['bench']} flagged ({r['benches']}: {r['wps']:.1f} vs cap {r['cap_wps']:.1f} per section, {r['excess']:.1f} laterals over"
                        + (f"; either/or with {r['alternate']}" + ("" if r["alternate_clears"] else ", which alone would not clear it") if r["alternate"] else "") + ")" for _, r in lg.iterrows())
        seen = sorted(set(g["code"]) | {cc for _, k in near for cc in prec.wells[k][0]}, key=lambda cc: (order[basin] + [cc]).index(cc))
        fig.legend(handles=[plt.Line2D([], [], marker="o", ls="", color=s1._color(cc), label=cc) for cc in seen], loc="lower center", ncol=min(len(seen), 12), frameon=False, fontsize=8, bbox_to_anchor=(0.5, 0.045))
        fig.text(0.01, 0.005, f"{rule}: {txt}", fontsize=8, wrap=True, va="bottom")
        fig.tight_layout(rect=(0, 0.11, 1, 1))
        name = f"card_{i + 1:02d}_{basin}_{pad}.png"
        fig.savefig(out / "cards" / name, dpi=105)
        plt.close(fig)
        idx.append({"card": i + 1, "basin": basin, "pad_id": pad, "file": name, "flags": txt, "verdict": ""})
    t = pd.DataFrame(idx)
    t.to_csv(out / "cards" / "cards.csv", index=False)
    return t


def run(out: Path, cache: Path, runs: list[Path], unit: str | None, box_pad: int | None, rule: str = fu.RULE, n_cards: int = 0) -> dict:
    cfg = fu.RULES[rule]
    tol, rank, pooled = cfg["tol"], cfg["rank"], cfg["targets"]
    out.mkdir(parents=True, exist_ok=True)
    P = s1.pull(cache)
    L = s1.laterals(P)
    F, log, dsu = screen(L, P, tol=tol, rank=rank, pooled=pooled)
    F2, _, dsu2 = screen(L, P, tol=tol, rank=rank, pooled=pooled)        # F8: the same pull, again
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
    if rank == 1:
        gap = log["cap_wps"] - log["cap_second"]
        F_r2, _, _ = screen(L, P, tol=tol, rank=2, pooled=pooled)
        bars["F12"] = {"rows_flagged": len(log), "rows_on_an_outlier_cap": int((gap > OUTLIER_GAP).sum()), "pct": float(100 * (gap > OUTLIER_GAP).mean()),
                       "median_gap": float(gap.median()), "flagged_sticks_at_second_highest": int(F_r2["location_id"].nunique())}
    _, _, dsu600 = screen(L, P, SECOND_LOOK_FT, tol=tol, rank=rank, pooled=pooled)
    F600, _, _ = screen(L[~((L["kind"] == "stick") & L["id"].isin(set(F["location_id"].astype(str))))], P, SECOND_LOOK_FT, tol=tol, rank=rank, pooled=pooled)
    prev = out.parent / "flow_unit_flags.csv"
    vs1 = None
    if rule != "flow_unit_1" and prev.exists():
        a, b = set(pd.read_csv(prev)["location_id"]), set(sticks["location_id"])
        vs1 = {"flow_unit_1": len(a), rule: len(b), "in_both": len(a & b), "new": len(b - a), "dropped": len(a - b)}
    man = {"rule": rule, "window_ft": fu.RULE_WINDOW_FT, "tol_laterals": tol, "cap": "maximum" if rank == 1 else "second-highest", "targets": fu.SUBSTITUTES if pooled else None,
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
        cards(out, L, P, F, log, runs, n_cards, rank, rule)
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
    a = ap.parse_args(argv)
    if a.sensitivity:
        sensitivity(a.out, a.cache, a.runs, a.box_pad)
        return 0
    run(a.out, a.cache, a.runs, a.unit, a.box_pad, a.rule, a.cards)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
