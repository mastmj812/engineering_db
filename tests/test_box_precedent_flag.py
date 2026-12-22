"""Local precedent flag (box/precedent_flag): setups read from parent links, and the count that sets the flag. DB-free."""

import pandas as pd

from box import precedent_flag as pf


def _links(rows):
    return pd.DataFrame(rows, columns=["child", "parent", "rel", "dz_ft", "dv_ft", "dh_ft", "overlap"])


def test_setups_read_only_counting_parents_in_the_zone():
    L = _links([("s1", "a", "parent", 300.0, 300.0, 200.0, 0.8),      # zone parent below
                ("s1", "b", "parent", -400.0, 400.0, 100.0, 0.5),     # zone parent above, nearer sideways but farther vertically
                ("s1", "c", "parent", 60.0, 60.0, 900.0, 0.9),        # own level
                ("s2", "a", "parent", 300.0, 300.0, 900.0, 0.9),      # too far sideways for the zone
                ("s3", "a", "codev", 300.0, 300.0, 100.0, 0.9),       # not a counting parent
                ("s4", "a", "parent", 300.0, 300.0, 100.0, 0.2)])     # alongside under 30 %
    s = pf.setups(L, ["s1", "s2", "s3", "s4", "s5"])
    assert s.loc["s1"].to_dict() == {"fills": 2, "side": "both", "dz": 300.0, "own": True, "share": 0.8}
    assert list(s["fills"]) == [2, 0, 0, 0, 0] and list(s["side"])[1:] == ["none"] * 4


def _wells(n, dz=300.0, x0=0.0):
    return pd.DataFrame({"api10": [f"w{i}" for i in range(n)], "code": "WCB_1", "x": [x0 + 500.0 * i for i in range(n)], "y": 0.0, "ll": 10_000.0, "months": 24,
                         "fills": 1, "side": "below", "dz": dz, "own": False, "share": 0.8})


def test_the_flag_counts_wells_in_the_same_setup_nearby():
    s = pd.DataFrame({"code": ["WCB_1", "WCB_1", "WCC"], "x": 0.0, "y": 0.0, "ll": 10_000.0, "fills": [1, 0, 1], "side": ["below", "none", "below"],
                      "dz": [300.0, float("nan"), 300.0], "own": False, "share": 0.8}, index=["s1", "s2", "s3"])
    f = pf.flag(s, _wells(3))
    assert list(f["precedent"]) == [pf.TESTED, pf.NOT_IN_ZONE, pf.UNTESTED] and list(f["precedent_wells"]) == [3, 0, 0]
    assert pf.flag(s, _wells(2)).at["s1", "precedent"] == pf.UNTESTED               # fewer than 3
    assert pf.flag(s, _wells(3, dz=-300.0).assign(side="above")).at["s1", "precedent"] == pf.UNTESTED   # parents on the other side
    assert pf.flag(s, _wells(3, x0=20 * 1609.344)).at["s1", "precedent"] == pf.UNTESTED                 # farther than 10 miles
    assert pf.flag(s, _wells(3, dz=450.0)).at["s1", "precedent"] == pf.UNTESTED                         # offset more than 100 ft different
