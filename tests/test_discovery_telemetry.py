"""Count retained probes and keep literal trace sites distinct from dynamic observations."""

import pytest

from discovery import execution, telemetry

SOURCE = """def act(obs):
    trace(1, 0)
    trace(2, 1)
    if mem.get("x"): trace(2, 2)
    if mem.get("y"): trace(V + 5, 0)
    return [0]*7
"""


def test_literal_sites_require_syntax_and_never_execute_code():
    assert telemetry.sites(SOURCE) == ((2, 1), (3, 2), (4, 2), (5, None))
    assert telemetry.snippets(SOURCE)[0] == [2, 1, "trace(1, 0)"]
    assert telemetry.sites("not a valid expression") is None
    assert telemetry.sites("# trace(9)\nraise AssertionError()") == ()
    assert telemetry.sites("trace(True)\ntrace(0)\ntrace(256)") == ((1, None), (2, None), (3, None))
    assert telemetry.sites("trace(1)\n" * 3000) is None
    assert len(telemetry.snippets("trace(1)\n" * 30)) == 16


def test_never_report_tags_from_discarded_copies():
    assert telemetry.kept({"status": "matched", "events": []}) == {}
    data = {"status": "matched", "events": [[0, 2, 1], [1, 2, 1], [2, 5, 0]]}
    assert telemetry.kept(data) == {2: 2, 5: 1}
    item = {
        "episode": {"actions": [[1] * 7] * 3},
        "hand": [[0, 0, 1, 80]] * 4,
        "notes": data,
    }
    assert execution.public(item, [], None)["kept_tags"] == [[2, 2], [5, 1]]
    for state in ("unavailable", "diverged"):
        data["status"] = state
        assert telemetry.kept(data) is None
        assert "kept_tags" not in execution.public(item, [], None)


def test_overwritten_literal_tag_vs_sampled_steps_and_missing_data():
    name = "peg-prefix-01"
    history = [{"readings": [[0, 2, 1], [2, 5]]}, {"readings": "unavailable"}]
    row = {"text": SOURCE, "versions": [{"train": history}], "code": {"probe": True}}
    data = {"decisions": {"prefix": {"peg": {"rows": {name: row}}}, "fork": {}}}
    records = [
        {
            "stage": "prefix",
            "version": name + ".0",
            "index": 0,
            "probe": "matched",
            "trace_counts": '{"2":2,"5":1}',
            "readings": 3,
        },
        {
            "stage": "prefix",
            "version": name + ".0",
            "index": 1,
            "probe": "diverged",
            "trace_counts": "",
            "readings": 0,
        },
    ]
    tags = list(telemetry.coverage(data, records))
    assert [(t["tag"], t["literal_lines"], t["kept_steps"], t["sampled_steps"]) for t in tags] == [
        (1, "2", 0, 0),
        (2, "3 4", 2, 1),
        (5, "", 1, 1),
    ]
    assert all(t["other_direct_lines"] == "5" for t in tags)
    assert all(t["matched"] == 1 and t["trials"] == 2 for t in tags)
    history[0]["readings"] = [[0, 1]]
    with pytest.raises(ValueError, match="retained"):
        list(telemetry.coverage(data, records))
    records[0].update(probe="unavailable", trace_counts="", readings=0)
    history[0]["readings"] = "unavailable"
    assert all(t["kept_steps"] is None for t in telemetry.coverage(data, records))
