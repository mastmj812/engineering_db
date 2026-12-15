"""Capex study: Steven's split must tie to his total, and Novi vs Steven compares like with like (DB-free, made-up numbers)."""

import numpy as np
import pandas as pd
import pytest

from scripts.box_capex_study import (
    STEVEN_COLS,
    _share_page,
    check_split,
    novi_vs_steven,
    state_of,
)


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


def test_state_line_splits_the_delaware_only():
    north = '{"type":"LineString","coordinates":[[-103.6,32.1],[-103.6,32.13]]}'
    south = '{"type":"MultiLineString","coordinates":[[[-103.6,31.9],[-103.6,31.93]],[[-103.61,31.93],[-103.61,31.9]]]}'
    assert [state_of("delaware", north), state_of("delaware", south), state_of("midland", north)] == ["New Mexico", "Texas", "Texas"]


def test_page_gets_its_data_and_never_the_study_model():
    geo = '{"type":"LineString","coordinates":[[-103.6,31.9],[-103.6,31.93]]}'
    row = {"basin": "delaware", "formation_blueox": "WCA_1", "geo": geo, "turn_geo": None, "steven_drill_mm": 3.0, "steven_compl_mm": 4.0, "steven_fac_mm": 1.0,
           "steven_capex_mm": 8.0, "steven_run": 1, "steven_pushed": pd.Timestamp("2026-01-02 18:00", tz="UTC"), "novi_implied_dc_mm": 8.5, "novi_implied_dcf_mm": 9.5, "dcf_mm": 7.6543,
           "well_name": "</script>X", "completed_lateral_ft": 10_000.0, "target_tvd_ft": 10_500.0, "well_type": "single", "state": "Texas"}
    d = pd.DataFrame([row, {**row, "steven_drill_mm": np.nan, "steven_compl_mm": np.nan, "steven_fac_mm": np.nan, "steven_capex_mm": np.nan}])
    page = _share_page(d, [], "2026-01-03T00:00")
    assert "/*DATA*/" not in page and page.count("</script>") == 1      # a name cannot close the script tag
    assert "3.0,4.0,1.0,8.5,9.5" in page and "null,null,null,8.5,9.5" in page
    assert "7.654" not in page
