"""Local precedent as a FLAG on a stick (refresh 2026-12, Michael 2026-12-17: "local precedent = flag only"). Pure, no database.

A stick that sits in a zone (a producer 150 - 550 ft above or below it, within 400 ft sideways and alongside >= 30 %) is asked
one question: have wells been drilled in the same setup nearby? "Same setup" is box/precedent_v2.matches, the rule of the version 2
back-test (GATE1.md): same bench, parents on the same side, within 10 miles, completed lateral within 40 %, vertical offset to the
nearest zone parent within 100 ft, at least 6 months of production. Fewer than 3 such wells = `untested_here`.

The flag never changes a forecast, an outcome or the density step. The version 2 forecast rule failed its back-test (2026-12-17) and
version 3 is frozen for later scoring; only the matching of version 2 is used here, to count.

Both sides are read from parent links (child, parent, rel, dz_ft, dv_ft, dh_ft, overlap): the stick side from the build's own
proximity measure, the drilled side from the drilled-child links of the proximity studies.
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import pandas as pd

from box import precedent_v2 as p2
from box import prox_cont as pc

OWN_DH_FT = 1400.0
M_PER_FT = 0.3048
UNTESTED, TESTED, NOT_IN_ZONE = "untested_here", "tested", "not_in_zone"


def setups(links: pd.DataFrame, ids: list[str]) -> pd.DataFrame:
    """Per child: fills (zone parents), side (above / below / both / none), dz (to the nearest zone parent, + = parent deeper),
    own (an own-level parent within 1,400 ft), share (largest share alongside a zone parent). Counting parents only (rel 'parent',
    >= 30 % alongside), as the proximity factor reads them."""
    out = pd.DataFrame({"fills": 0, "side": "none", "dz": np.nan, "own": False, "share": 0.0}, index=pd.Index([str(x) for x in ids], name="child"))
    if not len(links):
        return out
    q = links[(links["rel"] == "parent") & (links["overlap"] >= pc.MIN_OVERLAP)].assign(child=lambda d: d["child"].astype(str))
    q = q[q["child"].isin(out.index)]
    dv, dh = q["dv_ft"].to_numpy(float), q["dh_ft"].to_numpy(float)
    z = q[(dv > p2.ZONE_MIN_DV) & (dv <= p2.ZONE_DV) & (dh <= p2.ZONE_DH)]
    if len(z):
        g = z.groupby("child")
        below, above = g["dz_ft"].apply(lambda s: int((s > 0).sum())), g["dz_ft"].apply(lambda s: int((s < 0).sum()))
        out.loc[below.index, "fills"] = (below + above).to_numpy()
        out.loc[below.index, "side"] = np.select([(below > 0) & (above > 0), below > 0, above > 0], ["both", "below", "above"], "none")
        near = z.assign(a=z["dz_ft"].abs()).sort_values(["a", "parent"]).drop_duplicates("child").set_index("child")["dz_ft"]
        out.loc[near.index, "dz"] = near.to_numpy(float)
        out.loc[below.index, "share"] = np.minimum(g["overlap"].max().reindex(below.index).to_numpy(float), 1.0)
    own = q[(dv <= p2.ZONE_MIN_DV) & (dh <= OWN_DH_FT)]["child"].unique()
    out.loc[out.index.isin(own), "own"] = True
    return out


def flag(sticks: pd.DataFrame, wells: pd.DataFrame) -> pd.DataFrame:
    """sticks / wells: code (bench), x, y (metres), ll (ft) and the setups() columns; wells also api10 and months (of production
    known). Returns, per stick: precedent (untested_here / tested / not_in_zone), precedent_wells (matches, capped at 20) and
    precedent_nearest_mi."""
    by: Mapping[str, pd.DataFrame] = {c: g for c, g in wells[wells["fills"] > 0].groupby("code")}
    lab, n, near = [], [], []
    for r in sticks.itertuples():
        if r.fills <= 0:
            lab.append(NOT_IN_ZONE)
            n.append(0)
            near.append(np.nan)
            continue
        e = by.get(r.code)
        m = p2.matches(r, e) if e is not None and len(e) else None
        k = 0 if m is None else len(m)
        lab.append(TESTED if k >= p2.MIN_WELLS else UNTESTED)
        n.append(k)
        near.append(float(m["dist"].iloc[0]) / 1609.344 if k else np.nan)
    return pd.DataFrame({"precedent": lab, "precedent_wells": n, "precedent_nearest_mi": near}, index=sticks.index)
