import pytest

from evaluator import simulator as sim
from recovery import evidence as main
from recovery.subsets import design as d
from recovery.subsets import evidence
from search import logs


@pytest.mark.parametrize(
    "stage,role,item",
    [
        ("screen", "context14", "decision.json"),
        ("screen", "usual08", "132114.json"),
        ("screen", "masked01", "program.py"),
        ("test", "policy12", "panel.json"),
        ("test", "policy00", "program.py"),
    ],
)
def test_role_paths_stay_separate(stage, role, item):
    name = f"{stage}/{sim.PEG}/0034/{role}/{item}"
    assert evidence.allowed(stage, name)
    assert not main.allowed(stage, name)
    assert not evidence.allowed(stage, "../" + name)
    assert evidence.allowed(stage, "dispatch/" + name.rsplit("/", 1)[0] + "/batch-008/intent.json")


@pytest.mark.parametrize(
    "stage,role,item",
    [
        ("screen", "context00", "decision.json"),
        ("screen", "context15", "decision.json"),
        ("screen", "usual", "request.json"),
        ("test", "context", "panel.json"),
        ("test", "policy02", "decision.json"),
        ("test", "policy00", "program.py.tmp"),
        ("test", "policy13", "program.py"),
        ("test", "policy01", "../.env"),
        ("test", "policy00", "x/program.py"),
    ],
)
def test_unknown_names_rejected(stage, role, item):
    assert not evidence.allowed(stage, f"{stage}/{sim.PEG}/0034/{role}/{item}")


def test_two_stage_reconstruction(tmp_path, monkeypatch):
    root, directory, dest = [tmp_path / name for name in ("source", "archive", "destination")]
    root.mkdir()
    manifest = {"id": "fixture"}
    logs.write(root / "manifest.json", manifest)
    seal = {"pending": None}

    def binding(stage, _):
        return {"stage": stage, "seal": logs.digest(seal), "manifest": logs.digest(manifest)}

    schema = main.ArchiveSchema(d.STAGES, evidence.allowed, binding)
    monkeypatch.setattr(evidence, "SCHEMA", schema)
    monkeypatch.setattr(evidence, "DIRECTORY", directory)
    monkeypatch.setattr(d, "ROOT", root)
    for stage, role in zip(d.STAGES, ("context14", "policy05"), strict=True):
        folder = root / stage / sim.PEG / "0056" / role
        folder.mkdir(parents=True)
        (folder / "program.py").write_text("raise RuntimeError('No execution here')\n")
        logs.write(root / stage / "seal.json", seal)
        evidence.pack(stage)
    total = evidence.restore(dest)
    assert total == evidence.verify(root)
    assert total["screen"]["files"] == 3 and total["test"]["files"] == 2
    assert (dest / "manifest.json").read_bytes() == (root / "manifest.json").read_bytes()
    with pytest.raises(ValueError, match="known stage"):
        main.verify(stages=("screen",), directory=directory)
