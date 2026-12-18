import hashlib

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
