"""sql/41 curated.water_data_quality, v2 (water tied to gas) and v3 (total water / total oil): the rule's shape, pinned from the
file text (the suite has no DB)."""

import re
from pathlib import Path

import pandas as pd

from box import water11 as w
from scripts import apply_water_data_quality as ap

ROOT = Path(__file__).resolve().parent.parent
SQL41 = (ROOT / "sql" / "41_water_data_quality.sql").read_text(encoding="utf-8")
SQL31 = (ROOT / "sql" / "31_comments.sql").read_text(encoding="utf-8")
BODY = re.search(r"CREATE MATERIALIZED VIEW curated\.water_data_quality AS\n(.*?);", SQL41, re.DOTALL).group(1)
NEW_COLUMNS = ("n_wgr_months", "wgr_mean", "wgr_cv", "water_calc_basis", "wor_total_24")


def _flat(s: str) -> str:
    return re.sub(r"\s+", " ", s)


def _label_case() -> list[str]:
    case = re.search(r"CASE(.*?)END AS water_source", BODY, re.DOTALL).group(1)
    return [_flat(x).strip() for x in re.split(r"\bWHEN\b", case)[1:]]


def test_label_order_and_thresholds():
    whens = _label_case()
    assert [w.split("THEN")[1].split()[0].strip("'") for w in whens] == ["insufficient", "measured", "calculated", "calculated", "measured"]
    assert whens[0].startswith("s.n_wor_months < 6")
    assert whens[1].startswith("s.water_prop_share >= 0.9")  # operator-share water stays measured
    assert "s.wor_sd / NULLIF(s.wor_mean, 0) < 0.05" in whens[2]
    gas = whens[3]  # the v2 test: after operator share, before the variance test
    assert "s.water_prop_share <= 0.1" in gas and "s.n_wgr_months >= 6" in gas and "s.wgr_sd / NULLIF(s.wgr_mean, 0) < 0.01" in gas
    assert whens[4].startswith("s.wor_sd / NULLIF(s.wor_mean, 0) >= 0.15")
    assert "ELSE 'indeterminate'" in _flat(BODY)


def test_gas_months_and_float_division():
    b = _flat(BODY)
    # float division: integer volumes divided as integers truncate the ratio and fake a constant
    assert "water_per_month_bbl::double precision / NULLIF(gas_per_month_mcf, 0) AS wgr" in b
    assert "(months_on_production BETWEEN 1 AND 24 AND gas_per_month_mcf >= 500 AND water_per_month_bbl > 0) AS gas_ok" in b


def test_basis_follows_the_label_case():
    basis = _flat(re.search(r"water_source,(.*?)END AS water_calc_basis", BODY, re.DOTALL).group(1))
    oil, gas = basis.index("THEN 'oil'"), basis.index("THEN 'gas'")
    assert basis.index("THEN NULL") < oil < gas
    assert "s.n_wor_months < 6 OR s.water_prop_share >= 0.9 THEN NULL" in basis


def test_new_columns_selected_and_commented_in_both_files():
    for c in NEW_COLUMNS:
        assert re.search(rf"AS {c}\b", BODY), c
        for text in (SQL41, SQL31):
            assert f"COMMENT ON COLUMN curated.water_data_quality.{c} IS" in text, c


def test_comments_identical_in_sql41_and_sql31():
    def comments(text: str) -> dict[str, str]:
        out = dict(re.findall(r"COMMENT ON COLUMN curated\.water_data_quality\.(\w+) IS\n'(.*?)';", text, re.DOTALL))
        out["(matview)"] = re.search(r"COMMENT ON MATERIALIZED VIEW curated\.water_data_quality IS\n'(.*?)';", text, re.DOTALL).group(1)
        return out

    a, b = comments(SQL41), comments(SQL31)
    assert set(a) == set(b)
    for k in ("(matview)", "water_source", *NEW_COLUMNS):
        assert a[k] == b[k], k


def test_apply_check_uses_the_sql_thresholds():
    assert ap.GAS_TIED == "water_prop_share <= 0.1 AND n_wgr_months >= 6 AND wgr_cv < 0.01"


def test_label_moves():
    before = {"a": "measured", "b": "indeterminate", "c": "measured", "d": "calculated", "gone": "measured"}
    after = {"a": "calculated", "b": "calculated", "c": "measured", "d": "calculated", "new": "insufficient"}
    moves = ap.label_moves(before, after)
    assert moves == {("measured", "calculated"): 1, ("indeterminate", "calculated"): 1}
    assert set(moves) <= ap.ALLOWED_MOVES
    assert not set(ap.label_moves({"a": "calculated"}, {"a": "measured"})) <= ap.ALLOWED_MOVES


def test_wor_total_is_a_ratio_of_sums_over_the_usable_wor_months():
    b = _flat(BODY)
    assert "water_per_month_bbl::double precision AS water" in b and "oil_per_month_bbl::double precision AS oil" in b  # float sums
    assert "SUM(p.water) FILTER (WHERE p.ok) AS water_sum" in b and "SUM(p.oil) FILTER (WHERE p.ok) AS oil_sum" in b
    assert "s.water_sum / NULLIF(s.oil_sum, 0) AS wor_total_24" in b
    # the same month test as the WOR statistics, so one well is judged on one window
    assert "(months_on_production BETWEEN 1 AND 24 AND oil_per_month_bbl > 0 AND water_per_month_bbl > 0) AS ok" in b


def test_v3_changes_no_label():
    case = _flat(re.search(r"CASE(.*?)END AS water_source", BODY, re.DOTALL).group(1))
    assert "wor_total" not in case and "water_sum" not in case  # information only: no label reads it


def test_wor_total_formula_is_the_box_number():
    """The SQL's formula, done by hand on rows shaped like the matview's source, against box/water11.wor_stats."""
    rows = pd.DataFrame({"api10": ["A"] * 5 + ["B"] * 2, "prod_date": pd.Timestamp("2024-01-01").date(), "prop": False,
                         "oil": [100.0, 2.0, 0.0, 50.0, 40.0, 10.0, 0.0], "water": [300.0, 200.0, 500.0, 0.0, 120.0, 400.0, 90.0],
                         "gas": 0.0})
    ok = (rows["oil"] > 0) & (rows["water"] > 0)
    by_sql = (rows[ok].groupby("api10")["water"].sum() / rows[ok].groupby("api10")["oil"].sum()).to_dict()
    box = w.wor_stats(rows[rows["water"] > 0], None).set_index("api10")["wor_total"].to_dict()  # BOX reads months with water > 0
    assert by_sql == {"A": 620.0 / 142.0, "B": 40.0}
    for a, v in by_sql.items():
        assert abs(box[a] - v) < 1e-12
    assert by_sql["B"] > w.WOR_CAP > by_sql["A"]


def test_apply_checks_the_new_column_and_allows_no_label_move_on_v3():
    q = " ".join(ap.WOR_TOTAL_CHECK.split())
    assert "months_on_production BETWEEN 1 AND 24 AND oil_per_month_bbl > 0 AND water_per_month_bbl > 0" in q
    assert "IS DISTINCT FROM" in q and "LEFT JOIN" in q  # a well with no usable month must read NULL on both sides
    assert ap.allowed_moves(had_gas_rule=True) == set()
    assert ap.allowed_moves(had_gas_rule=False) == ap.ALLOWED_MOVES


def test_the_gas_rule_probe_reads_pg_attribute():
    # information_schema.columns has no rows for a materialized view, so a probe there is always "no"
    assert "pg_attribute" in ap.HAS_GAS_RULE and "information_schema" not in ap.HAS_GAS_RULE
    assert "'curated.water_data_quality'::regclass" in ap.HAS_GAS_RULE and "water_calc_basis" in ap.HAS_GAS_RULE
