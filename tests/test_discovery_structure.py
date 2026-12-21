"""A syntax match is a descriptive diagnostic. Never execute a fragment."""

from discovery import structure

CODE = """def helper(a):
    first_number = float(a[0]) + 0.1
    second_number = float(a[1]) + 0.2
    added_value = first_number + second_number
    return np.sin(added_value) + first_number
"""
REWRITTEN = (
    CODE.replace("first_number", "other_number")
    .replace("second_number", "new_number")
    .replace("helper", "another")
    .replace("float(a", "float(b")
    .replace("(a):", "(b):")
)
SHORT = CODE.replace("first_number", "x").replace("second_number", "y").replace("added_value", "z")


def test_rename_keeps_dependencies_and_magnitude_mask_is_separate():
    original = structure.parse(CODE)
    renamed = structure.parse(REWRITTEN)
    scaled = structure.parse(REWRITTEN.replace("0.1", "0.33"))
    assert not structure.match(CODE, REWRITTEN, [], [], "literal")
    assert structure.match(original, renamed, [], [], "renamed")["unique"]
    assert structure.match(original, renamed, [], [renamed], "renamed")["unique"] is False
    assert not structure.match(original, scaled, [], [], "renamed")
    assert structure.match(original, scaled, [], [], "numeric")
    for changed in ("new_number", "np.cos(added_value)", "other_number + 1", "b"):
        other = structure.parse(REWRITTEN.replace(" + other_number\n", " + " + changed + "\n"))
        assert not structure.match(original, other, [], [], "numeric")
    for changed in ("np.cos", "robot.sin", "custom.sin"):
        other = structure.parse(REWRITTEN.replace("np.sin", changed))
        assert not structure.match(original, other, [], [], "numeric")
    for changed in ("1", "True", "'pose'"):
        other = structure.parse(REWRITTEN.replace("0.1", changed))
        assert not structure.match(original, other, [], [], "numeric")


def test_prior_small_copy_is_still_counted_as_prior_and_missing_code_is_explicit():
    original = structure.parse(CODE)
    short = structure.parse(SHORT)
    assert short[0]["chars"] < 100
    assert not structure.match(original, original, [short], [], "renamed")
    assert not structure.match(original, short, [], [], "renamed")
    assert structure.match(original, original, [None], [], "renamed") is None
    assert structure.parse("if :") is None
    assert structure.parse(" ") == []
    assert structure.parse(" " * 24577) is None
    assert structure.match(CODE, CODE, [], [CODE], "literal")["unique"] is False
    assert not structure.match(CODE, CODE, [CODE], [], "literal")


def test_nested_window_locations_without_running_source(tmp_path):
    target = tmp_path / "do-not-create"
    nested = f"open({str(target)!r},'w')\ndef act(obs):\n    if obs:\n"
    body = CODE.replace("def helper(a):\n", "")
    nested += "\n".join("    " + s for s in body.splitlines()) + "\n"
    (block,) = structure.parse(nested)
    assert block["start"] == 4 and block["end"] == 7
    assert not target.exists()
    other = structure.parse(nested.replace("    return", "    # ignored\n        return"))
    assert structure.match([block], other, [], [], "renamed")["lines"] == 4


def test_comparison_counts_pairs_replies_and_incomplete_parses():
    row = {
        "arm": "transfer",
        "comparison": "other",
        "rule": "renamed",
        "match": True,
        "assessed": True,
        "reply": "a",
        "unique_peer": False,
    }
    data = structure.summary([row, row, {**row, "reply": "b", "match": None, "assessed": False}])
    assert data["renamed/transfer/other"] == {
        "pairs": 3,
        "assessed": 2,
        "matched": 2,
        "matched_replies": 1,
        "specific": 0,
    }
