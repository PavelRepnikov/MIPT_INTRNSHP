"""An ineligible duplicate may have no source file and its bytes can differ from its match."""

from pathlib import Path

import pytest

from evaluator import sandbox
from search import logs, program
from wrist import tabulate


def functions(value):
    other = ("perceive", "grasp", "transport")
    body = "".join(f"def {name}(obs, mem, tick, cycle): return 1, False\n" for name in other)
    return body + f"def place(obs, mem, tick, cycle): return {value}, True\n"


def make_case(root, patch):
    folder = root / "search" / "task" / "seed" / "wrist"
    a = program.validate(functions(2))
    b = program.validate(functions(1))
    for slot, value in enumerate((a, b), 1):
        p = logs.folder(folder, slot)
        p.mkdir(parents=True)
        (p / "program.py").write_bytes(value.source)
        logs.write(
            p / "decision.json",
            {
                "status": "evaluated",
                "identity": value.identity,
                "policy": sandbox.identifier(value.source),
            },
        )
    request = {"slot": 3}
    content = functions(2).replace("return 2", "return    2")
    if patch:
        content = content[content.index("def place") :]
        request["edit"] = {"anchor": 2, "allowed": "place"}
    trial = program.validate(
        content,
        anchor=b.source if patch else None,
        allowed="place" if patch else None,
        single=patch,
    )
    assert a.identity == trial.identity and a.source != trial.source
    q = logs.folder(folder, 3)
    q.mkdir()
    logs.write(q / "request.json", request)
    logs.write(
        q / "response.json",
        {
            "request": logs.digest(request),
            "generation": {"source": content, "finish_reason": "stop"},
        },
    )
    logs.write(
        q / "decision.json",
        {
            "status": "duplicate",
            "trials": [],
            "simulator_calls": 0,
            "slot": 3,
            "request_sha256": logs.digest(request),
            "identity": trial.identity,
            "policy": sandbox.identifier(trial.source),
        },
    )
    return q, trial.source


@pytest.mark.parametrize("patch", [False, True])
def test_restore_duplicate_only_in_analysis_copy(tmp_path, patch):
    before = tmp_path / "original"
    p, raw = make_case(before, patch)
    dest = tmp_path / "export"
    tabulate.snapshot(before, dest, [("task/seed/wrist", 3)])
    assert (dest / p.relative_to(before) / "program.py").read_bytes() == raw
    assert not (p / "program.py").exists()


@pytest.mark.parametrize(
    "key,value,error",
    [
        ("status", "evaluated", "Unexpected duplicate"),
        ("simulator_calls", 1, "Unexpected duplicate"),
        ("identity", "changed", "equivalent earlier"),
        ("policy", "changed", "syntax or bytes"),
        ("request_sha256", "other", "Unexpected duplicate"),
    ],
)
def test_no_recovery_of_scored_or_different_sources(tmp_path, key, value, error):
    folder, _ = make_case(tmp_path, True)
    receipt: Path = folder / "decision.json"
    logs.write(receipt, {**logs.read(receipt), key: value})
    with pytest.raises(ValueError, match=error):
        tabulate.duplicate(folder)
