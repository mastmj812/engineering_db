"""box/pool_live.py: analog lists by live tag, card verdicts carried, old-vs-new comparison (pure, no DB)."""
import pandas as pd

from box import pool_live as pl


def _live():
    return pd.DataFrame({
        "api10": ["1", "2", "3", "4", "5", "6"],
        "formation_blueox": ["WCA_1", "WCXY", "WCB_1", "WCB_2", "OTHER", "WCB_2"],
        "formation_blueox_source": ["novi", "novi", "enverus", "novi", "novi", "ratified_override"],
        "first_production_date": ["2018-01-01", "2019-01-01", "2020-01-01", "2021-01-01", "2022-01-01", "2026-06-01"],
    })


def _old():
    wca = pd.DataFrame({"api10": ["1", "3", "5"], "box_reason": ["", "card verdict AGREE (WCB_1->WCA)", ""], "first_production_date": ["2018-01-01", "2020-01-01", "2022-01-01"]})
    wcb1 = pd.DataFrame({"api10": ["4", "6"], "box_reason": ["", "card verdict AGREE (WCB_2->WCB_1)"], "first_production_date": ["2021-01-01", "2023-01-01"]})
    return {"WCA": wca, "WCB_1": wcb1}


def test_list_of_maps_wca_members_and_ignores_other():
    assert pl.list_of("WCXY", pl.DELAWARE) == "WCA"
    assert pl.list_of("WCB_2", pl.DELAWARE) == "WCB_2"
    assert pl.list_of("OTHER", pl.DELAWARE) is None
    assert pl.list_of("WCA_1", pl.MIDLAND) == "WCA_1"


def test_card_is_carried_unless_a_later_human_call_set_the_tag():
    cards = pl.carried_cards(_old(), _live(), pl.DELAWARE)
    assert list(cards["api10"]) == ["3"]          # well 6: the live tag is a later human call, so it wins
    assert cards.iloc[0]["list"] == "WCA" and cards.iloc[0]["live_tag"] == "WCB_1"


def test_build_follows_the_tag_and_the_carried_card():
    live = _live()
    new = pl.build(live, pl.DELAWARE, pl.carried_cards(_old(), live, pl.DELAWARE), "tag run 1")
    assert list(new["WCA"]["api10"]) == ["1", "2", "3"]
    assert list(new["WCB_1"]["api10"]) == []
    assert list(new["WCB_2"]["api10"]) == ["4", "6"]
    assert list(new["WCA"].columns) == pl.COLUMNS
    assert new["WCA"].set_index("api10").loc["3", "box_action"] == "reassign"
    assert set(new["WCA"]["box_bench"]) == {"WCA"}
    assert sum(len(d) for d in new.values()) == 5  # OTHER feeds no list; no well sits in two lists


def test_compare_names_where_each_well_went_and_came_from():
    live = _live()
    new = pl.build(live, pl.DELAWARE, pl.carried_cards(_old(), live, pl.DELAWARE), "tag run 1")
    moves, summ = pl.compare(_old(), new, live, pl.DELAWARE)
    m = {(r.api10, r.list, r.change): r.other for r in moves.itertuples()}
    assert m[("5", "WCA", "left")] == "OTHER"
    assert m[("2", "WCA", "joined")] == "in no list"
    assert m[("4", "WCB_1", "left")] == "WCB_2" and m[("4", "WCB_2", "joined")] == "WCB_1"
    assert m[("6", "WCB_2", "joined")] == "WCB_1"
    s = summ.set_index("list")
    assert (s.loc["WCA", "old"], s.loc["WCA", "new"], s.loc["WCA", "kept"]) == (3, 3, 2)
