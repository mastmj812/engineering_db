"""sql/41 curated.water_data_quality, v2 (water tied to gas): the rule's shape, pinned from the file text (the suite has no DB)."""

import re
from pathlib import Path

from scripts import apply_water_data_quality as ap

ROOT = Path(__file__).resolve().parent.parent
SQL41 = (ROOT / "sql" / "41_water_data_quality.sql").read_text(encoding="utf-8")
SQL31 = (ROOT / "sql" / "31_comments.sql").read_text(encoding="utf-8")
BODY = re.search(r"CREATE MATERIALIZED VIEW curated\.water_data_quality AS\n(.*?);", SQL41, re.DOTALL).group(1)
NEW_COLUMNS = ("n_wgr_months", "wgr_mean", "wgr_cv", "water_calc_basis")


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
