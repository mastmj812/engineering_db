import pandas as pd

from scripts import box_sticks_compare as bc


def test_compare_and_bench_totals():
    old = pd.DataFrame({"basin": "midland", "pad_id": [1, 2], "bench": ["JM", "JM"], "sticks": [4, 3], "ft": [4e4, 3e4], "tvd": [9000.0, 9100.0], "spacing": [900.0, 900.0], "inventory": [4, 2], "inventory_ft": [4e4, 2e4]})
    new = pd.DataFrame({"basin": "midland", "pad_id": [1, 3], "bench": ["JM", "JM"], "sticks": [5, 2], "ft": [5e4, 2e4], "tvd": [9150.0, 9000.0], "spacing": [750.0, 900.0]})
    m = bc.compare(new, old)
    assert dict(zip(m.pad_id, m.row, strict=True)) == {1: "kept", 2: "gone", 3: "new"}
    t = bc.by_bench(m).loc[("midland", "JM")]
    assert (t.sticks_record, t.inventory_now, t.sticks_new, t.rows_gone, t.rows_new) == (7, 6, 7, 1, 1)
    assert (t.rows_moved_over_100ft, t.rows_respaced_over_100ft) == (1, 1)
