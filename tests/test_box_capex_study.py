"""Capex study: Steven's split must tie to his total, and Novi vs Steven compares like with like (DB-free, made-up numbers)."""

import numpy as np
import pandas as pd
import pytest

from scripts.box_capex_study import STEVEN_COLS, check_split, novi_vs_steven


def _split(*rows):
    return pd.DataFrame(rows, columns=list(STEVEN_COLS))


def test_split_that_sums_passes():
    check_split(_split((10.0, 4.0, 5.0, 1.0), (6.0, 2.0, 3.5, 0.5)))


@pytest.mark.parametrize("row", [(10.0, 4.0, 5.0, 0.5), (10.0, 4.0, 5.0, np.nan)])
def test_split_that_does_not_sum_or_is_missing_stops_the_run(row):
    with pytest.raises(SystemExit, match="1 of 2"):
        check_split(_split((10.0, 4.0, 5.0, 1.0), row))


def test_no_priced_locations_stops_the_run():
    with pytest.raises(SystemExit):
        check_split(_split())


def test_novi_vs_steven_uses_his_facilities_and_skips_unpriced():
    d = pd.DataFrame({"basin": ["a", "a"], "steven_capex_mm": [10.0, np.nan], "steven_dc_mm": [8.0, np.nan], "steven_fac_mm": [2.0, np.nan],
                      "novi_implied_dc_mm": [10.0, 99.0], "novi_implied_dcf_mm": [11.0, 99.0]})
    r = novi_vs_steven(d, ["basin"]).iloc[0]
    assert r.n == 1
    assert r.dc_gap == pytest.approx(0.25)      # 10 / 8, not against capex less a flat figure
    assert r.fac_gap == pytest.approx(-1.0)     # (11 - 10) - 2
    assert r.all_gap == pytest.approx(0.10)
