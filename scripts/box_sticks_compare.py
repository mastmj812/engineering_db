"""A generated candidate stick set against the basin's record set (READ ONLY): what a refresh changes, by bench and by DSU.

    python -m scripts.box_sticks_compare --run runs/sticks_<date> --out <dir>

Reads set_<basin>.pkl (scripts.box_sticks_run generate) and the record set. Counts are per DSU and bench row.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from etl.db import get_connection

_REC = """
SELECT s.basin, s.pad_id, s.formation_blueox AS bench, count(*) AS sticks, sum(s.completed_lateral_ft)::float8 AS ft, avg(s.target_tvd_ft)::float8 AS tvd, avg(s.spacing_ft)::float8 AS spacing,
       count(*) FILTER (WHERE st.counts_as_inventory) AS inventory, sum(s.completed_lateral_ft) FILTER (WHERE st.counts_as_inventory)::float8 AS inventory_ft
FROM box.location_stick s JOIN box.location_set t ON t.set_id = s.set_id AND t.is_record
LEFT JOIN curated.box_location_status st ON st.location_id = s.location_id AND st.set_id = s.set_id
GROUP BY 1, 2, 3
"""


def candidate(run: Path) -> pd.DataFrame:
    out = []
    for b in ("delaware", "midland"):
        a = pd.read_pickle(run / f"set_{b}.pkl")
        d = pd.DataFrame([{"basin": b, "pad_id": int(s["pad_id"]), "bench": s["bench"], "ft": float(s["completed_lateral_ft"]), "tvd": float(s["target_tvd_ft"]),
                           "spacing": float(s["spacing_basis"]["final_ft"])} for s in a["sticks"]])
        out.append(d)
    d = pd.concat(out, ignore_index=True)
    return d.groupby(["basin", "pad_id", "bench"]).agg(sticks=("ft", "size"), ft=("ft", "sum"), tvd=("tvd", "mean"), spacing=("spacing", "mean")).reset_index()


def compare(new: pd.DataFrame, old: pd.DataFrame) -> pd.DataFrame:
    """One row per DSU x bench in either set; `old` carries inventory counts."""
    m = old.merge(new, on=["basin", "pad_id", "bench"], how="outer", suffixes=("_old", "_new"))
    for c in ("sticks_old", "sticks_new", "ft_old", "ft_new", "inventory", "inventory_ft"):
        m[c] = m[c].fillna(0.0)
    m["d_tvd"], m["d_spacing"] = m.tvd_new - m.tvd_old, m.spacing_new - m.spacing_old
    m["row"] = "kept"
    m.loc[m.sticks_old == 0, "row"], m.loc[m.sticks_new == 0, "row"] = "new", "gone"
    return m


def by_bench(m: pd.DataFrame) -> pd.DataFrame:
    g = m.groupby(["basin", "bench"])
    k = m[m.row == "kept"].groupby(["basin", "bench"])
    return pd.DataFrame({"sticks_record": g.sticks_old.sum(), "inventory_now": g.inventory.sum(), "sticks_new": g.sticks_new.sum(), "mmft_inventory": g.inventory_ft.sum() / 1e6, "mmft_new": g.ft_new.sum() / 1e6,
                         "rows_gone": g.row.apply(lambda s: (s == "gone").sum()), "rows_new": g.row.apply(lambda s: (s == "new").sum()), "rows_moved_over_100ft": k.d_tvd.apply(lambda s: (s.abs() > 100).sum()),
                         "rows_respaced_over_100ft": k.d_spacing.apply(lambda s: (s.abs() > 100).sum())}).fillna(0)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    with get_connection() as conn:
        conn.rollback()
        conn.read_only = True
        cur = conn.cursor()
        cur.execute(_REC)
        old = pd.DataFrame(cur.fetchall(), columns=[d[0] for d in cur.description])
        conn.rollback()
    m = compare(candidate(a.run), old)
    a.out.mkdir(parents=True, exist_ok=True)
    m.to_csv(a.out / "dsu_bench.csv", index=False, float_format="%.6g")
    t = by_bench(m)
    t.round(3).to_csv(a.out / "bench.csv")
    pd.set_option("display.width", 220, "display.max_columns", 20)
    print(t.round(1).to_string())
    print(t.groupby("basin").sum().round(1).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
