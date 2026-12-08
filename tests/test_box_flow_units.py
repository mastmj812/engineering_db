"""Flow-unit density arithmetic (box/sticks/flow_units.py). DB-free."""

from __future__ import annotations

import numpy as np
import pytest

from box.sticks import flow_units as fu


def row(n: int, s: float, x0: float = 0.0) -> np.ndarray:
    return x0 + s * np.arange(n)


def test_one_row_reads_its_spacing_whatever_the_count():
    assert fu.wps(row(6, 880.0)) == pytest.approx(6.0)
    assert fu.wps(row(4, 880.0)) == pytest.approx(6.0)
    assert fu.wps(row(8, 660.0)) == pytest.approx(8.0)


def test_vertical_stack_and_stagger_both_read_double():
    one = row(6, 880.0)
    assert fu.wps(np.r_[one, one]) == pytest.approx(12.0)             # two rows, no stagger: 6 slots, 12 laterals
    assert fu.wps(np.r_[one, one + 440.0]) == pytest.approx(12.0)     # wine rack: 12 slots at 440 ft


def test_not_a_density():
    assert np.isnan(fu.wps(row(2, 880.0)))                            # two slots
    assert np.isnan(fu.wps(row(3, 400.0)))                            # 1,200 ft developed: under half a section
    assert np.isnan(fu.wps(np.array([])))
    assert fu.n_slots(np.array([0.0, 100.0, 250.0, 900.0])) == 2      # chained inside 300 ft = one slot


def test_window_max_finds_the_tight_interval():
    x = np.r_[row(6, 880.0), row(6, 880.0, 440.0), row(4, 1320.0)]
    z = np.r_[np.full(6, 11000.0), np.full(6, 11200.0), np.full(4, 12000.0)]
    v, top, n = fu.window_max(x, z, 300.0)
    assert (v, top, n) == (pytest.approx(12.0), 11000.0, 12)
    v, top, n = fu.window_max(x, z, 150.0)
    assert v == pytest.approx(6.0) and n == 6                         # the two rows are 200 ft apart


def test_campaigns_anchor_on_the_first_well():
    lab = fu.campaigns(np.array([0.0, 300.0, 600.0, 366.0, np.nan]))
    assert lab.tolist() == [0, 0, 1, 1, -1]                           # 366 opens campaign 1; 600 is within 365 d of 366
    x = np.r_[row(4, 880.0), row(4, 880.0, 440.0)]
    lab = np.r_[np.zeros(4, int), np.ones(4, int)]
    assert fu.campaign_max_wps(x, lab) == pytest.approx(6.0)          # infill later: no campaign drilled 12
    assert fu.wps(x) == pytest.approx(12.0)


def test_axial_mean_and_offsets():
    assert fu.axial_mean_deg(np.array([179.0, 1.0])) == pytest.approx(0.0, abs=1e-9) or fu.axial_mean_deg(np.array([179.0, 1.0])) == pytest.approx(180.0)
    assert fu.axial_mean_deg(np.array([88.0, 92.0])) == pytest.approx(90.0)
    assert fu.axial_diff_deg(np.array([179.0]), 1.0)[0] == pytest.approx(2.0)
    # a north-south section (bearing 0): offset = easting difference
    assert fu.offsets_ft(np.array([100.0]), np.array([999.0]), 0.0, 0.0, 0.0, 1.0)[0] == pytest.approx(100.0)
    # an east-west section (bearing 90): offset = northing difference (sign arbitrary)
    assert abs(fu.offsets_ft(np.array([999.0]), np.array([100.0]), 0.0, 0.0, 90.0, 1.0)[0]) == pytest.approx(100.0)


def test_excess_and_ratio():
    assert fu.excess_laterals(12, 5280.0, 8.0) == pytest.approx(4.0)
    assert fu.excess_laterals(6, 5280.0, 8.0) == 0.0
    assert np.isnan(fu.excess_laterals(6, float("nan"), 8.0))
    assert fu.independence_ratio(12.0, 6.0, 6.0) == pytest.approx(1.0)
    assert fu.independence_ratio(6.0, 6.0, 6.0) == pytest.approx(0.5)
