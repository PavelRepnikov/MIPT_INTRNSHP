from types import SimpleNamespace

import pytest

from discovery import evolution
from evaluator import sandbox
from retention import demo


def test_demo_uses_selected_variant_and_rejects_modified_controller():
    path = "case-02/repeat-01"
    slot = SimpleNamespace(name="C", key="peg", arm="hold", turn=1)
    row = evolution.family(
        slot, {"source": "def act(obs):return [V*0.1]*7", "finish_reason": "stop"}, []
    )
    files = {
        "manifest.json": {"design": {"units": {path: {"task": "peg"}}}},
        "choices.json": {"choices": {path: {"new": {"hold": "C.2", "recent": None}}}},
        path + "/fork/peg/seal.json": {"data": {"rows": {"C": row}}},
    }
    task, name, code = demo.lookup(files, path, "hold")
    assert name == "C.2" and task == "peg" and code.startswith(b"V = 2")
    assert sandbox.identifier(code) == row["versions"][2]["policy"]
    with pytest.raises(ValueError, match="accepted version"):
        demo.lookup(files, path, "recent")
    row["text"] += "\n# mutation\n"
    with pytest.raises(ValueError, match="exact published"):
        demo.lookup(files, path, "C.0")
