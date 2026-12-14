"""An offline table must never run the source that it displays."""

import csv
import json

import pytest

from evaluator import sandbox
from report import transfer_view


def test_transfer_page_binds_cases_and_treats_code_as_text(tmp_path):
    code = b"</script><script>window.injected=true;</script> &"
    programs = {"1116-1": code, "1116-8": b"new program"}
    policies = {k: sandbox.identifier(v) for k, v in programs.items()}
    design = {
        "policies": policies,
        "episode_cap": 2,
        "development_scenes": [21],
        "roles": [{"seed": 1116, "founder": "1116-1", "selected": "1116-1", "final": "1116-8"}],
    }
    summary = {"examples": [["recovered", "1116-1", "1116-8", 21]]}
    (tmp_path / "summary.json").write_text(json.dumps(summary))
    with (tmp_path / "episodes.csv").open("w") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ["program", "scene", "outcome", "steps", "lifted", "entered", "trace_sha256"]
        )
        writer.writerows(
            [
                ["1116-1", 21, "truncated", 100, 1, 0, "old"],
                ["1116-8", 21, "success", 83, 1, 1, "new"],
            ]
        )
    with pytest.raises(ValueError, match="Clips"):
        transfer_view.page(tmp_path, design, programs)
    clips = tmp_path / "clips"
    clips.mkdir()
    for key in programs:
        (clips / f"{key}-21.mp4").write_bytes(b"fixture")
    html = transfer_view.page(tmp_path, design, programs)
    assert html.count("<script>") == 1 and "__SCRIPT_HASH__" not in html
    payload = json.loads(html.split('id="results">')[1].split("</script>")[0])
    assert payload["programs"]["1116-1"]["code"] == code.decode()
    assert payload["programs"]["1116-8"]["samples"] == [["success", 83, True, True, "new"]]
    with pytest.raises(ValueError, match="source"):
        transfer_view.page(tmp_path, design, {**programs, "1116-8": b"changed"})
    with pytest.raises(ValueError, match="coverage"):
        transfer_view.page(tmp_path, {**design, "episode_cap": 3}, programs)
