"""Regression checks for the documentation mirror, independent of the simulator."""

import shutil
from pathlib import Path

import pytest

from scripts import sync_docs as docs

needs_renderer = pytest.mark.skipif(shutil.which("cmark-gfm") is None, reason="needs cmark-gfm")


def put(name, data):
    path = Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf-8")
    return path


def test_inventory_uses_only_published_viewers_and_their_tables(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    viewer = put(
        "study/index.html",
        '<video src="clips/one.mp4"></video><a href="counts.csv?task=kits#row">Table</a>'
        '<a href="summary.json">Summary</a><a href="#here">Here</a>',
    )
    template = put("study/template.html", '<script type="application/json">__DATA__</script>')
    published = {
        viewer,
        *(viewer.parent / s for s in ("counts.csv", "summary.json", "clips/one.mp4")),
    }
    excluded = {template, Path("study/raw.csv"), Path("study/input.tar.xz"), docs.READER}
    assert docs.inventory(published | excluded) == {p: docs.DOCS / p for p in published}
    with pytest.raises(ValueError, match="counts.csv"):
        docs.inventory(published - {Path("study/counts.csv")})


@needs_renderer
def test_rebase_preserves_code_queries_anchors_and_original_page():
    source = Path("search/README.md")
    mapping = {source: docs.DOCS / source, Path("README.md"): docs.DOCS / "PROJECT.md"}
    example = (
        "`[literal](engine.py)`\n\n```python\ns = '[literal](engine.py)'\n```\n"
        "[site](https://example.org/a) [fragment](#why) [paper](../paper%20%283%29.pdf)\n"
    )
    data = (
        "→ [program](engine.py) · [installation](../README.md#install) "
        "[guide](../docs/CODE_TOUR.md) [data](q.json?slot=1&layout=3#id)\n" + example
    )
    result = docs.copy_markdown(data.encode(), source, mapping).decode()
    assert result == (
        "→ [program](../../search/engine.py) · [installation](../PROJECT.md#install) "
        "[guide](../CODE_TOUR.md) [data](../../search/q.json?slot=1&layout=3#id)\n"
        + example.replace("../paper", "../../paper")
    )


@needs_renderer
def test_sync_and_check_in_an_offline_checkout(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    for path in docs.SUPPORT:
        put(path, "<!-- PAGES -->")
    for path in docs.ORIGINALS:
        put(path, "# Start\n" if path.suffix == ".md" else "<title>Replay</title>")
    protocol = put("docs/PROTOCOL.md", "# Frozen\n\n[Open](../study/README.md#test-1)\n")
    root = put("README.md", "# Project\n\n[Study](study/README.md)\n")
    source = put("study/README.md", "# Plan\n\n## Test\n\n## Test\n")
    bibliography = put("references/README.md", "# References\n")
    tracked = {root, source, bibliography, *docs.SUPPORT, *docs.ORIGINALS}
    monkeypatch.setattr(docs, "git_files", lambda: tracked)
    assert docs.sync(check=False) == 0
    assert (docs.DOCS / "PROJECT.md").read_bytes() == root.read_bytes()
    assert protocol.read_bytes() == b"# Frozen\n\n[Open](../study/README.md#test-1)\n"
    assert 'href="#study/README.md#test-1"' in docs.READER.read_text()
    tracked.update(p for p in docs.DOCS.rglob("*") if p.is_file())
    assert docs.sync(check=True) == 0
    assert not (docs.DOCS / "docs").exists()

    # Check mode leaves changes alone. Regeneration restores only the copies.
    copy = put("docs/study/README.md", "Edited copy\n")
    assert docs.sync(check=True) == 1
    assert str(copy) in capsys.readouterr().err
    assert copy.read_text() == "Edited copy\n"
    paper = put("references/test.pdf", "%PDF-1.6\n")
    assert docs.sync(check=False) == 0
    assert copy.read_bytes() == source.read_bytes()
    assert (docs.DOCS / paper).read_bytes() == paper.read_bytes()
    assert docs.sync(check=True) == 0
    tracked.add(put("docs/study/old.md", "Old copy"))
    assert docs.sync(check=True) == 1
    assert "docs/study/old.md" in capsys.readouterr().err
