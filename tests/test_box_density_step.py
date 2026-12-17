"""The density step (box/sticks/density_step): each settled rule on a small section, DB-free."""

import numpy as np
import pytest

from box.sticks import density_step as ds


def _dsu(rows, eur, wells, cap=8.0, basin="midland", targets=None, producers=()):
    """rows: bench -> (tvd, laterals evenly across a 5,280-ft section)."""
    code, x, z, stick = [], [], [], []
    for (b, (t, n)), s in [(r, True) for r in rows.items()] + [(r, False) for r in producers]:
        code += [b] * n
        x += list(np.linspace(-2400, 2400, n))
        z += [t] * n
        stick += [s] * n
    return ds.Dsu(basin, 1, np.array(code), np.array(x, float), np.array(z, float), np.array(stick), lambda s: cap, eur, wells, targets or {})


def test_nothing_gives_way_under_the_cap():
    assert ds.step(_dsu({"JM": (8900, 4), "LSSH": (9100, 4)}, {"JM": 40, "LSSH": 45}, {"JM": 5, "LSSH": 50}, cap=9)) == []


def test_least_drilled_gives_way():
    log = ds.step(_dsu({"JM": (8900, 6), "LSSH": (9100, 6)}, {"JM": 45, "LSSH": 40}, {"JM": 5, "LSSH": 50}))
    assert [o["bench"] for o in log] == ["JM"] and log[0]["why"] == "least_drilled" and ds.dropped(log) == {"JM"}


def test_a_much_better_bench_with_enough_wells_stays():
    log = ds.step(_dsu({"JM": (8900, 6), "LSSH": (9100, 6)}, {"JM": 60, "LSSH": 40}, {"JM": 10, "LSSH": 50}))
    assert ds.dropped(log) == {"LSSH"} and log[0]["why"] == "much_lower_eur"
    log = ds.step(_dsu({"JM": (8900, 6), "LSSH": (9100, 6)}, {"JM": 60, "LSSH": 40}, {"JM": 9, "LSSH": 50}))     # nine wells are not enough
    assert ds.dropped(log) == {"JM"}


@pytest.mark.parametrize(("eur", "gone"), [({"WCB_2": 50, "WCC": 40}, "WCC"), ({"WCB_2": 40, "WCC": 50}, "WCB_2"), ({"WCB_2": 50, "WCC": 49}, "WCC")])
def test_substitutes_go_by_eur_then_by_wells(eur, gone):
    t = frozenset({"WCB_2", "WCC"})
    log = ds.step(_dsu({"WCB_2": (9800, 6), "WCC": (9950, 6)}, eur, {"WCB_2": 30, "WCC": 4}, targets={"WCB_2": t, "WCC": t}))
    assert ds.dropped(log) == {gone}


def test_wcxy_yields_in_the_delaware_whatever_its_eur():
    log = ds.step(_dsu({"WCXY": (11000, 6), "WCA_1": (11150, 6)}, {"WCXY": 90, "WCA_1": 40}, {"WCXY": 80, "WCA_1": 5}, basin="delaware"))
    assert ds.dropped(log) == {"WCXY"} and log[0]["why"] == "yields"


def test_put_back_returns_a_row_a_later_drop_made_unnecessary():
    d = _dsu({"A": (9000, 8), "B": (9200, 6), "C": (9400, 6)}, {"A": 40, "B": 41, "C": 42}, {"A": 1, "B": 2, "C": 3}, cap=8)
    log = ds.step(d)
    assert [o["bench"] for o in log] == ["A", "B"] and ds.dropped(log) == {"B"}


def test_producers_count_but_never_give_way():
    log = ds.step(_dsu({"JM": (8900, 4), "MS": (8750, 4)}, {"JM": 45, "MS": 30}, {"JM": 5, "MS": 3}, cap=6, producers=[("LSSH", (9100, 6))]))
    assert ds.dropped(log) <= {"JM", "MS"}


def test_a_row_without_a_forecast_is_refused_as_input():
    with pytest.raises(ValueError, match="without an oil EUR"):
        ds.step(_dsu({"JM": (8900, 6)}, {"JM": float("nan")}, {"JM": 5}))
