"""Stage 5 of the December 2026 refresh: the pieces of the live store that need no database."""

import json

import numpy as np
import pandas as pd
import pytest

from etl import box_recon as br
from scripts import box_refresh26_store as st
from scripts import box_sticks_run as sr


def _density(tmp_path, log_bench="JM", dropped=("1-JM-01", "1-JM-02")):
    f = pd.DataFrame({"basin": "midland", "pad_id": 1, "well_name": ["1-JM-01", "1-JM-02", "1-LSSH-01"], "formation_blueox": ["JM", "JM", "LSSH"],
                      "forecast": True, "oil_eur": [1e5, 2e5, 3e5], "gas_eur": [1e6, np.nan, 3e6]})
    f["density_dropped"] = f["well_name"].isin(dropped)
    f.to_csv(tmp_path / "sticks_after_density.csv.gz", index=False)
    pd.DataFrame({"basin": ["midland"], "pad_id": [1], "bench": [log_bench], "why": ["least_drilled"], "window": ["JM+LSSH"], "put_back": [False]}).to_csv(
        tmp_path / "density_log.csv", index=False)
    (tmp_path / "density_summary.json").write_text(json.dumps({"basin": "midland", "version": "density_step_1", "sticks_dropped": len(dropped)}), encoding="utf-8")
    return tmp_path


def test_density_files_give_the_dropped_candidates_by_name(tmp_path):
    d = sr.read_density(_density(tmp_path), "midland")
    assert d["dropped"] == {"1-JM-01": (1e5, 1e6), "1-JM-02": (2e5, None)} and d["names"] == {"1-JM-01", "1-JM-02", "1-LSSH-01"}
    assert set(d["sha256"]) == set(sr.DENSITY_FILES)


def test_density_files_of_another_basin_are_refused(tmp_path):
    with pytest.raises(SystemExit, match="not the delaware"):
        sr.read_density(_density(tmp_path), "delaware")


def test_a_log_that_does_not_explain_the_dropped_sticks_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="not the DSU x bench"):
        sr.read_density(_density(tmp_path, log_bench="LSSH"), "midland")


def test_the_judge_can_be_pointed_at_a_named_set_and_is_otherwise_the_nightly_sql():
    assert br.judge_sql() is br.JUDGE_SQL
    named = br.judge_sql([27, 28])
    head = named.split("w AS MATERIALIZED")[0]
    assert "WHERE set_id IN (27, 28)" in head and "is_record" not in head
    assert named.replace("WHERE set_id IN (27, 28)", "WHERE is_record") == br.JUDGE_SQL    # nothing else differs


def test_month_rows_are_written_exactly():
    b = st.month_block(7, 10000001, "oil", np.array([1.5, 0.1 + 0.2])).decode().splitlines()
    assert b == ["7\t10000001\toil\t1\t1.5", "7\t10000001\toil\t2\t0.30000000000000004"] and float(b[1].split("\t")[-1]) == 0.1 + 0.2


def test_every_forecast_stick_is_stored_covered():
    assert st.COVERED == "covered" and st.NOT_DRILLABLE == ("conflict", "crowded")
