"""sql/86 (replaces the wording of sql/85): the downtime_basis comment says what box_calendar_factor means on a refresh run; comment only (no database)."""
from pathlib import Path

from scripts import apply_box_econ_downtime_basis as ab

ROOT = Path(ab.__file__).resolve().parents[1]
SQL = ab.SQL.read_text(encoding="utf-8")
DDL = "\n".join(line for line in SQL.splitlines() if not line.startswith("--"))


def test_the_file_is_one_comment_statement_and_nothing_else():
    assert DDL.strip().startswith("COMMENT ON COLUMN box_econ.box_pud_econ.downtime_basis IS") and sum(line.rstrip().endswith(";") for line in DDL.splitlines()) == 1
    for word in ("ALTER", "CONSTRAINT", "CREATE", "DROP", "DELETE", "UPDATE", "INSERT", "GRANT"):
        assert word not in DDL


def test_the_comment_names_both_labels_and_no_third_and_where_the_paired_factors_are():
    text = ab.comment_text(SQL)
    assert all(label in text for label in ab.LABELS)
    assert "downtime_factor_by_basin_formation" not in text                  # decided 2026-12-24: no third label
    assert "calendar_factor_paired_26" in text and "formation_blueox" in text and "uncapped" in text
    assert "month 24" in text and "Fk24_pair" in text and "not a monthly curve" in text     # which F(k), and that it is flat
    assert "  " not in text and text.endswith("say which.")                   # the quoted pieces join into clean prose


def test_the_contract_file_and_the_dictionary_carry_the_same_comment():
    text = ab.comment_text(SQL)
    c61 = (ROOT / "sql" / "61_box_econ_contract.sql").read_text(encoding="utf-8")
    assert ab.comment_text(c61) == text                                       # re-running sql/61 must not put the old text back
    assert text in (ROOT / "docs" / "DATA_DICTIONARY.md").read_text(encoding="utf-8")


def test_the_apply_script_applies_the_latest_wording_and_the_older_file_stays_as_history():
    assert ab.SQL.name == "86_box_econ_downtime_basis_month24.sql"
    older = (ROOT / "sql" / "85_box_econ_downtime_basis.sql").read_text(encoding="utf-8")
    assert ab.comment_text(older) != ab.comment_text(SQL) and "month 24" not in ab.comment_text(older)
