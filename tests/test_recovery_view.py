import base64
import hashlib
import io
import json
from types import SimpleNamespace

import numpy as np
from PIL import Image

from evaluator import protocol as wire
from recovery import view
from report.standalone import page


def test_literal_untrusted_program_and_one_script():
    template = view.TEMPLATE.read_text()
    source = {"reply": "</script><script>unexpected()</script><a>&"}
    html = page(template, source)
    assert html.count("<script>") == 1 and html.count("</script>") == 2
    assert "innerHTML" not in html and "eval(" not in html
    assert source["reply"] not in html
    embedded = html.split('type="application/json">')[1].split("</script>")[0]
    assert json.loads(embedded) == source
    script = html.split("<script>")[1].split("</script>")[0]
    sha = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{sha}'" in html


def test_camera_images_preserve_public_pixels(monkeypatch, tmp_path):
    pixels = np.random.default_rng(16).integers(256, size=(2, 256, 256, 3), dtype=np.uint8)
    fake = SimpleNamespace(
        cameras={k: SimpleNamespace(rgb=v) for k, v in zip(wire.CAMERAS, pixels, strict=True)}
    )
    path = tmp_path / "1.bin"
    path.write_bytes(b"x" * 120)
    monkeypatch.setattr(view.panels, "frame", lambda _: {"sensor": "test"})
    monkeypatch.setattr(wire, "decode", lambda data, flag: fake)
    for expected, src in zip(pixels, view.cameras(path, "test"), strict=True):
        arr = np.array(Image.open(io.BytesIO(base64.b64decode(src.split(",")[1]))))
        np.testing.assert_array_equal(expected, arr)


def test_empty_slots_show_unvalidated_text_or_empty_string():
    assert (
        view.code({"definitions": None, "generation": {"source": "unfinished("}}) == "unfinished("
    )
    assert view.code({"definitions": None, "generation": None}) == ""
    assert "-one\n+two" in view.diff("one\n", "two\n")


def test_phase_choices_and_separate_fresh_denominators(monkeypatch):
    from recovery.subsets import check
    from recovery.subsets import view as phases

    choices = {"full": 3, "selected": dict.fromkeys(check.RULES, 1), "passing": [1, 3]}
    meta = [{"slot": 16, "site": 1, "arms": dict.fromkeys(check.ARMS, choices)}]
    summary = {
        "screen": {key: {"adoptions": dict.fromkeys(check.RULES, 1)} for key in check.ARMS},
        "fresh": {
            key: {
                "parent": {
                    "all": {
                        "success": 1,
                        "fault": 451,
                        "grasped": 935,
                        "lifted": 516,
                        "incomplete": 0,
                    }
                }
            }
            for key in check.LABELS
        },
    }

    def records(path):
        if path.name == "screen.csv":
            return [
                {"arm": a, "slot": "16", "mask": str(i), "outcomes": " ".join(["truncated"] * 8)}
                for a in check.ARMS
                for i in [1, 2]
            ]
        return [
            {
                "deployment": k,
                "reference": "parent",
                "slot": "16",
                "success": 0,
                "fault": 3,
                "grasped": 13,
                "lifted": 5,
                "incomplete": 0,
            }
            for k in check.LABELS
        ]

    monkeypatch.setattr(phases.check, "verify", lambda directory: summary)
    monkeypatch.setattr(phases.check, "read", lambda path: {"data": {"decisions": meta}})
    monkeypatch.setattr(phases.check, "records", records)
    values = phases.payload()
    assert values["total"]["usual_full"] == [1, 1, 451, 935, 516, 0]
    assert values["pairs"]["16"]["fresh"]["context_full"] == [0, 3, 13, 5, 0]
    assert values["pairs"]["16"]["arms"]["masked"]["challenges"]["2"] == ["truncated"] * 8
