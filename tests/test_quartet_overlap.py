import pytest

from quartet import overlap
from search import logs


def test_overlaps_distinguish_seeds_from_exact_geometry_and_preserve_gaps():
    result = overlap.layout_summary(
        {
            "previous/test": {"10": "a", "20": "b"},
            "other/test": {"10": "a"},
            f"{overlap.NEW}/search": {"10": "new", "11": "another"},
            f"{overlap.NEW}/test": {"12": "b", "13": "new", "14": None},
        }
    )
    assert result == {
        "unobserved": 1,
        "earlier_observations": 3,
        "earlier_seeds": 2,
        "earlier_distinct_layouts": 2,
        "observations": 4,
        "distinct_layouts": 3,
        "seed_overlap": ["10"],
        "layout_overlap": ["b"],
    }


def test_one_complete_trace_supplies_layout_after_an_interruption(tmp_path):
    for name in ("starts", "a", "b"):
        (tmp_path / name).mkdir()
    (tmp_path / "starts/10.bin").touch()
    logs.write(tmp_path / "a/10.json", {"interrupted": True})
    logs.write(tmp_path / "a/11.json", {"interrupted": True})
    ep = {"seed": 10, "layout_hash": "h", "task": overlap.TASK}
    logs.write(tmp_path / "b/10.json", {"episode": ep})
    assert overlap.panel(tmp_path, [10, 11]) == {"10": "h", "11": None}
    logs.write(tmp_path / "b/10.json", {"episode": {**ep, "seed": 13}})
    with pytest.raises(ValueError, match="scene identity"):
        overlap.panel(tmp_path, [10, 11])


def test_repeated_sources_and_syntax_exclude_intentional_shared_founders():
    def code(source, syntax, group, origin="live"):
        return {"policy": source, "syntax": syntax, "group": group, "origin": origin}

    rows = [
        code("a", "parsed", 1),
        code("a", "parsed", 1, "shared"),
        code("a", "parsed", 1),
        code("b", "parsed", 2),
        code("b", "parsed", 3),
        code("", "", 3),
    ]
    info = overlap.programs(rows, {"a", "z"})
    assert info["assembled"] == 4
    assert info["earlier_matches"] == ["a"]
    assert info["policy"] == {"distinct": 2, "across_groups": {"b": [2, 3]}}
    assert info["syntax"] == {"distinct": 1, "across_groups": {"parsed": [1, 2, 3]}}
