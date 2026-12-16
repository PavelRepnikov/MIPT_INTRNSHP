import shutil

import pytest

from report import peg_figure


def test_all_estimates_and_layout_totals_match_released_vectors():
    rows, scenes, totals = peg_figure.read()
    assert len(rows) == 384 and len(scenes) == 8
    assert totals["all"]["pairs"] == 259
    fig = peg_figure.plot(rows, scenes)
    left, right = fig.axes
    assert left.get_xscale() == right.get_xscale() == "log"
    assert [t.get_text() for t in left.texts] == ["30.9%", "97.7%"]
    assert sum(int(t.get_text()) for t in right.texts if t.get_text().isdigit()) == 259
    with pytest.raises(ValueError, match="visible layouts"):
        peg_figure.plot(rows, scenes[:-1])


def test_transposed_reading_cannot_preserve_a_plausible_plot(tmp_path):
    directory = tmp_path / "audit"
    shutil.copytree(peg_figure.INPUT, directory)
    path = directory / "layouts.csv"
    first, a, b, *rest = path.read_text().splitlines()
    x, y = a.split(","), b.split(",")
    field = first.split(",").index("wrist_mm")
    assert x[field] != y[field]
    x[field], y[field] = y[field], x[field]
    path.write_text("\n".join([first, ",".join(x), ",".join(y), *rest]) + "\n")
    with pytest.raises(ValueError, match="transverse"):
        peg_figure.read(directory)
