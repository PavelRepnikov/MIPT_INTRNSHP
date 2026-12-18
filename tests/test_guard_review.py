import hashlib
import json

import pytest

from guard import review


def hashes(root, names):
    lines = []
    for name in names:
        sha = hashlib.sha256((root / name).read_bytes()).hexdigest()
        lines.append(f"{sha}  {name}\n")
    (root / "SHA256SUMS").write_text("".join(lines))


@pytest.mark.parametrize("defect", ["replacement", "link", "extra", "duplicate", "traversal"])
def test_review_integrity_checks_the_complete_extracted_set(tmp_path, defect):
    root = tmp_path / "review"
    folder = root / "guard"
    folder.mkdir(parents=True)
    file = folder / "notes"
    file.write_text("test")
    first = ["guard/notes"]
    hashes(root, first)
    review.inventory(root)
    if defect == "replacement":
        file.write_text("new")
    elif defect == "link":
        (folder / "copy").symlink_to(file)
        hashes(root, [*first, "guard/copy"])
    elif defect == "extra":
        (folder / "other").write_text("data")
    elif defect == "duplicate":
        hashes(root, first * 2)
    else:
        (tmp_path / "outside").write_text("outside")
        hashes(root, [*first, "../outside"])
    with pytest.raises(ValueError):
        review.inventory(root)


@pytest.mark.parametrize("defect", ["source", "family", "seed", "physical"])
def test_compact_comparisons_are_independent(tmp_path, defect):
    fixed = {"slot": 2, "policies": {"parent": "a", "open": "b"}, "schedule": {"scenes": [7]}}
    plan = {"controls": {"9": "x"}, "survey": [11], "test": [13, 15]}
    other = {"family": "study/4", "policy": "d"}
    index = {"parents": [other], "excluded": [{"family": "recovery/2", "policy": "a"}]}
    fresh = ["z"]

    def write(path, data):
        file = tmp_path / path
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text(json.dumps({**data, "checksum": review.digest(data)}))

    def publish():
        write("case/registration.json", fixed)
        write("case/assessment.json", {"data": {"layouts": ["old"]}})
        write("registration.json", {"plan": plan})
        write("assessment.json", {"data": {"layouts": fresh}})
        write("panels.json", {"data": {"measurements": [{"layout": "x"}, {"layout": "y"}]}})
        write("catalogue.json", index)

    publish()
    review.separation(tmp_path)
    if defect == "source":
        other["policy"] = "b"
    elif defect == "family":
        other["family"] = "recovery/2"
    elif defect == "seed":
        plan["test"][-1] = 7
    else:
        fresh[0] = "old"
    publish()
    with pytest.raises(ValueError):
        review.separation(tmp_path)


@pytest.mark.parametrize(
    "field", ["native_changed", "outcome_changed", "actions_changed", "after_steps", "after"]
)
def test_repetition_flags_cannot_hide_a_lost_win(field):
    row = {
        "classification": "exact",
        "before": "success",
        "after": "success",
        "before_steps": "51",
        "after_steps": "51",
        "native_changed": "False",
        **{k + "_changed": "False" for k in review.FIELDS},
    }
    review.check_change(row)
    row[field] = {"after": "truncated", "after_steps": "52"}.get(field, "True")
    with pytest.raises(ValueError):
        review.check_change(row)
    row.update(
        after="truncated",
        native_changed="True",
        outcome_changed="True",
        classification="unexplained",
    )
    review.check_change(row)


def test_missing_repetition_remains_unknown():
    row = {
        "classification": "missing",
        "before": "success",
        "after": "",
        "before_steps": "51",
        "after_steps": "",
        "fresh_identity": "",
        "native_changed": "",
        **{k + "_changed": "" for k in review.FIELDS},
    }
    review.check_change(row)
    row["native_changed"] = "False"
    with pytest.raises(ValueError, match="missing repetition"):
        review.check_change(row)
