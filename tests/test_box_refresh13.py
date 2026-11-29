"""Step 13b: the refresh contract's rules as code (D126), DB-free."""

import datetime as dt

from box import refresh13 as r13


def test_due_on_a_production_lag_over_four_months_never_on_a_novi_vintage():
    """BOX sticks phase 8 (Michael 2026-11-25): locations are ours, so a Novi Intelligence vintage is no trigger.
    D126's lag rule is unchanged and is now the only one."""
    d = dt.date
    assert r13.LAG_MONTHS == 4
    assert r13.due(d(2026, 7, 1), d(2026, 8, 1)) == (False, [])
    assert r13.due(d(2026, 7, 1), d(2026, 11, 1))[0] is False          # 4 months: inside the rule
    ok, why = r13.due(d(2026, 7, 1), d(2026, 12, 1))
    assert ok and "5 months" in why[0]
    assert "intel_locations" not in r13.STATE_SQL and "report_version" not in r13.STATE_SQL


def test_extent_trigger_is_n_10():
    assert r13.EXTENT_N == 10 and r13.EXTENT_X_MI == 2.0
    assert r13.extent_trigger({"BS2_S": 9, "BS3_C": 10, "WCA": 0}) == ["BS3_C"]


def test_chain_runs_the_r2_build_on_all_13_groups_and_every_write_is_a_go():
    c = r13.chain("docs/box/pool-x", "runs/x", 14)
    build = next(s for s in c if s["step"].startswith("build"))
    assert "--selection r2" in build["cmd"] and "--wells docs/box/pool-x" in build["cmd"]
    assert "--source box_sticks" in build["cmd"]  # never the Novi sticks again by default (BOX sticks cutover, 2026-11-24)
    assert not any("--record" in s["cmd"] for s in c) and sum("box_record23 flip" in s["cmd"] for s in c) == 1  # the flip is its own go
    assert [s["go"] for s in c if "box_record23" in s["cmd"]] == [False, True, True]  # measure, derived store, flip
    assert build["cmd"].split("--benches ")[1].split()[0].split(",") == list(r13.GROUPS) and len(r13.GROUPS) == 13
    writes = [s for s in c if "store" in s["cmd"] or "prune" in s["cmd"]]
    assert writes and all(s["go"] for s in writes)
    assert any("--include-priced" in s["cmd"] for s in c)  # D123
    assert not any(s["go"] for s in c if s["step"].startswith(("pool refresh", "build", "water build", "proximity re-measure")))


def test_groups_match_the_prospective_definition():
    from box import prospective16 as ps

    assert set(r13.GROUPS) == set(ps.GROUPS)
    assert all(list(r13.GROUPS[g][0]) == ps.DEFINITION["cohort"]["groups"][g]["formations"] for g in r13.GROUPS)


def test_midland_groups_are_the_step23_records():
    """The nine groups scripts.box_record23_midland builds, in its order; one warehouse tag and one extent bench each (D128 / D135)."""
    from box import production as pr
    from scripts import box_record23_midland as mid

    g = r13.groups_for("midland")
    assert list(g) == list(mid.GROUPS)
    assert g == {"MID_WCA_1": (("WCA_1",), "WCA_1"), "MID_WCB_1": (("WCB_1",), "WCB_1"), "MID_WCB_2": (("WCB_2",), "WCB_2"),
                 "MID_WCC": (("WCC",), "WCC"), "MID_WCD": (("WCD",), "WCD"), "MID_MS": (("MS",), "MS"), "MID_JM": (("JM",), "JM"),
                 "MID_LSSH": (("LSSH",), "LSSH"), "MID_DEAN": (("DEAN",), "DEAN")}
    assert pr.run_basin(list(g)) == "midland"
    assert all(pr.PRODUCTION_BENCHES[k] == ("midland", bench, frozenset(forms)) for k, (forms, bench) in g.items())
    assert r13.groups_for("delaware") is r13.GROUPS and not set(g) & set(r13.GROUPS)


def test_midland_chain_prints_the_midland_build_and_the_same_gos():
    c = r13.chain("ignored", "runs/m", 14, "midland")
    d = r13.chain("docs/box/pool-x", "runs/x", 14, "delaware")
    assert [s["go"] for s in c] == [s["go"] for s in d] and len(c) == len(d)
    build = next(s for s in c if s["step"].startswith("build"))
    groups = ",".join(r13.MIDLAND_GROUPS)
    assert build["cmd"] == f"python -m scripts.box_record23_midland build --source box_sticks --groups {groups} --workers 14 --out runs/m"
    water = next(s for s in c if s["step"].startswith("water build"))
    assert f"--groups {groups}" in water["cmd"] and "--run-pkl runs/m/run.pkl" in water["cmd"]  # box_water_run's default groups are Delaware's
    assert not any("box_pud_run" in s["cmd"] or "box_pool_refresh" in s["cmd"] or "ignored" in s["cmd"] for s in c)
    assert c[0]["cmd"] == "-" and r13.MIDLAND_POOL_DIR in c[0]["step"] and not c[0]["go"]
    assert next(s for s in c if s["step"].startswith("store the base run"))["cmd"] == "python -m scripts.box_record23_midland store --out runs/m"
    assert not any("--record" in s["cmd"] for s in c)  # the base run is never a record
    prox = [s["cmd"] for s in c if "box_record23 " in s["cmd"]]
    assert len(prox) == 3 and all("--basin midland" in x for x in prox)
    assert any("box_prune_runs" in s["cmd"] and "--basin midland" in s["cmd"] for s in c)
    assert not any("delaware" in s["cmd"] for s in c)
    writes = [s for s in c if " store" in s["cmd"] or "prune" in s["cmd"] or " flip" in s["cmd"]]
    assert len(writes) == 5 and all(s["go"] for s in writes)


def test_midland_chain_commands_parse(monkeypatch):
    """Every printed Midland build / store command is one the script's own parser accepts."""
    from scripts import box_record23_midland as mid

    seen = []
    monkeypatch.setattr(mid, "cmd_build", lambda a: seen.append(("build", a)) or 0)
    monkeypatch.setattr(mid, "cmd_store", lambda a: seen.append(("store", a)) or 0)
    for s in r13.chain("ignored", "runs/m", 14, "midland"):
        if "box_record23_midland" in s["cmd"]:
            assert mid.main(s["cmd"].split()[3:]) == 0
    assert [k for k, _ in seen] == ["build", "store"]
    assert seen[0][1].groups == list(r13.MIDLAND_GROUPS) and seen[0][1].source == "box_sticks" and seen[0][1].workers == 14


def test_refresh_script_pool_rule_per_basin(tmp_path):
    import pytest

    from scripts import box_refresh as br

    assert br.pool_for(None, "midland").as_posix() == r13.MIDLAND_POOL_DIR == "docs/box/pool-midland-2026-10-31"
    assert br.pool_for(br.Path(r13.MIDLAND_POOL_DIR), "midland").as_posix() == r13.MIDLAND_POOL_DIR
    with pytest.raises(SystemExit, match="takes no other"):
        br.pool_for(tmp_path, "midland")
    with pytest.raises(SystemExit, match="--pool is required"):
        br.pool_for(None, "delaware")
    assert br.pool_for(tmp_path, "delaware") == tmp_path


def test_lag_rule_is_basin_blind():
    """The trigger is settled (D126): one LAG_MONTHS for both basins, and the state query carries no basin-specific rule."""
    assert r13.LAG_MONTHS == 4 and r13.STATE_SQL.count("%(basin)s") == 1
