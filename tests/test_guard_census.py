import lzma

import pytest

from guard import census
from search import logs


def test_census_matches_historical_records_and_development_exclusion():
    table = census.catalogue()
    assert logs.read(census.INDEX) == table
    assert {row["family"] for row in table["excluded"]} == {"recovery/170"}
    rows = table["parents"]
    assert len({r["family"] for r in rows}) == 48
    assert all(r["family"] != "recovery/170" for r in rows)
    assert len({r["win"]["scene"] for r in rows}) == 52
    assert {row["slot"] for row in rows} == set(census.sources(table)) == set(range(1, 124))
    # A later unattempted duplicate is not an observed loss.
    won = next(r for r in rows if r["policy"].startswith("candidate:0289d0252dc3"))
    assert won["win"] == {
        "table": "report/results/diagnostics/search_trials.csv",
        "row": 2303,
        "scene": 2095632500,
    }
    assert won["win_starts"] == 1


def test_repeated_success_and_later_unattempted_do_not_remove_or_double_count_a_win(monkeypatch):
    def records(name, root):
        if name == "proposals":
            return [
                {
                    "arm": "parent",
                    "slot": "1",
                    "stage": "parents",
                    "status": "accepted",
                    "policy": "a",
                }
            ]
        return [
            {"policy": "a", "scene": "12", "outcome": x}
            for x in ("success", "success", "unattempted")
        ]

    monkeypatch.setattr(census, "rows", records)
    monkeypatch.setitem(census.STUDIES, "recovery", ("trial", "proposals", ["results"]))
    counts, winners = census.scan("recovery")
    assert (
        counts["winners"] == 1 and winners[0]["win_starts"] == 1 and winners[0]["win"]["row"] == 1
    )


def test_program_bytes_are_checked_without_running_them(tmp_path):
    path = tmp_path / "raw.xz"
    with lzma.open(path, "wt") as stream:
        stream.write('{"candidate:foo":"unrelated program"}')
    with pytest.raises(ValueError, match="bytes"):
        census.sources({"parents": [{"policy": "candidate:foo"}]}, path)
