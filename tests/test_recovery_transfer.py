import io
import random
import tarfile
from collections import Counter

import pytest

from evaluator import sandbox
from experiments import records
from recovery import protocol as p
from recovery.subsets import design as phases
from recovery.transfer import design as d
from recovery.transfer import inputs, run
from search import program


def sample(wins=1, faults=2):
    return ["success"] * wins + ["policy_error"] * faults + ["truncated"] * (20 - wins - faults)


def fixture(change="", reverse=False):
    names = d.FUNCTIONS[::-1] if reverse else d.FUNCTIONS
    parts = []
    for name in names:
        body = (
            "    return 3, False"
            if name != change
            else "    def helper():\n        return 2\n    return helper(), True"
        )
        parts.append(f"def {name}(obs, mem, tick, cycle):\n{body}\n")
    return program.validate("\n# shared\n".join(parts))


def test_order_exclusions_and_budget():
    plan = p.schedule()
    assert len(set(d.scenes())) == d.N == 512
    assert set(d.scenes()).isdisjoint(
        p.excluded().union(plan["survey"], plan["test"], phases.scenes())
    )
    rng = random.Random(d.SEEDS["priority"])
    a, b = d.priority(rng), d.priority(rng)
    assert a != b and a == d.priority(random.Random(d.SEEDS["priority"]))
    assert len(a) == len(b) == len(set(a).intersection(b)) == 192
    assert d.BUDGET == {"screen": 2 * d.M * (1 + 192 * 4), "test": 2 * d.N * 5}


def test_census_checks_repeated_programs_and_refuses_partial_panels():
    def block(job, policy, results):
        return [
            {
                "policy": policy,
                "job": job,
                "slot": "2",
                "checkpoint": "5",
                "scene": str(s),
                "outcome": o,
            }
            for s, o in enumerate(results)
        ]

    a, b = block("a", "source", sample()), block("b", "source", sample())
    counts, matches = inputs.scan(
        "study", [{"policy": ""}, *a, *b, *block("c", "clean", sample(1, 0))]
    )
    assert counts == {"uses": 3, "unique": 2, "eligible": 1}
    assert matches[0]["job"] == "a" and matches[0]["outcomes"] == sample()
    b[1]["outcome"] = "success"
    with pytest.raises(ValueError, match="repeated validation"):
        inputs.scan("study", a + b)
    with pytest.raises(ValueError, match="complete historical"):
        inputs.scan("study", a[:-1])


def test_archive_rejects_bad_digests_duplicate_members_and_links(tmp_path, monkeypatch):
    file = tmp_path / "test.tar.xz"

    def prepare(count, link=False):
        with tarfile.open(file, "w:xz") as stream:
            for _ in range(count):
                info = tarfile.TarInfo("program.py")
                info.size = 3
                if link:
                    info.type = tarfile.SYMTYPE
                stream.addfile(info, io.BytesIO(b"abc"))
        digest = records.file_hash(file)
        monkeypatch.setattr(inputs, "archive", lambda *_: ("manifest", file, digest))

    def read():
        return inputs.members("name", "search", {"program.py": 4})

    prepare(1)
    assert read() == {"program.py": b"abc"}
    file.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="archived input"):
        read()
    for count, link in ((2, False), (1, True)):
        prepare(count, link)
        with pytest.raises(ValueError, match="bounded unique"):
            read()


def test_preservation_is_paired_and_strict():
    before = sample()
    assert d.gate(before, sample(1, 0)) == "adopt"
    assert d.gate(before, sample(3, 0)[::-1]) == "lost_success"
    assert d.gate(before, sample(2, 2)) == "no_reduction"
    assert d.gate(before, sample(1, 0)[:-1]) == "incomplete"
    assert d.gate(before, [*sample(1, 0)[:-1], "interrupted"]) == "incomplete"
    assert (
        d.gate(before, ["success", "policy_timeout", "invalid_action", *sample(0, 0)[3:]])
        == "no_reduction"
    )
    with pytest.raises(ValueError, match="complete recipient"):
        d.gate(before[:-1], sample())


def test_rank_precedence_and_exact_deployment_sharing():
    panels = [sample(), sample(1, 0), sample(2, 1), sample(2, 0), sample(2, 0), sample(3, 0)[::-1]]
    outcomes = {f"policy{i:03d}": v for i, v in enumerate(panels)}
    rows = [
        {"name": f"policy{i:03d}", "priority": i, "arm": a, "policy": f"new{i}"}
        for a in ("draft", "usual")
        for i in range(1, len(panels))
    ]
    for j in (1, 2, 3, 4, 5):
        partial = [r for r in rows if r["priority"] <= j]
        selected = d.select(partial[::-1], outcomes)
        assert selected["usual"] == selected["draft"] == min(3, j)
        assert selected["context"] is None and selected["masked"] is None
        payload = {"selected": selected, "policy": "root", "rows": partial}
        entries, order = d.order(payload, random.Random(1))
        assert len(order) == len(set(order)) == 2
        assert entries["masked"] == entries["recipient"] == entries["context"] == "root"


def test_restricted_edit_has_exact_nested_definition_and_no_unrelated_change():
    parent = fixture()
    child = fixture("transport", True)
    result = d.replace(parent, "transport", d.definition(child, "transport"))
    assert result.source == fixture("transport").source
    with pytest.raises(ValueError):
        d.replace(parent, "place", d.definition(child, "place"))
    with pytest.raises(ValueError):
        d.replace(parent, "grasp", d.definition(child, "transport"))


def test_reproduction_is_first_and_required_before_transfers():
    base, change = fixture(), fixture("place")
    recipient = inputs.Recipient(
        {
            "study": "sample",
            "policy": sandbox.identifier(base.source),
            "scenes": list(range(20)),
            "outcomes": sample(),
        },
        base,
        {},
    )
    library = {
        (1, arm): (82, sandbox.identifier(src.source) if src else None, src)
        for arm, src in zip(d.ARMS, [base, change, None, change], strict=True)
    }
    calls = []

    def execute(slot, name, data, scenes):
        assert slot == 1 and scenes == list(range(20))
        calls.append(name)
        return sample() if data == base.source else sample(1, 0)

    row = run.screen_one(1, recipient, library, [(1, "place")], execute)
    assert calls == ["policy000", "policy001"]
    assert row["selected"] == {"draft": None, "masked": 1, "usual": None, "context": 1}
    assert Counter(r["status"] for r in row["rows"]) == {
        "accepted": 2,
        "unchanged": 1,
        "unavailable": 1,
    }
    with pytest.raises(ValueError, match="historical validation reproduction"):
        run.screen_one(1, recipient, {}, [(1, "place")], lambda *_: sample()[::-1])


def test_experiment_writes_only_unique_policies_and_refuses_physical_reuse(tmp_path, monkeypatch):
    from evaluator import simulator as sim
    from study.ledger import Journal

    base, edit = fixture(), fixture("place")
    recipient = inputs.Recipient(
        {
            "study": "sample",
            "policy": sandbox.identifier(base.source),
            "scenes": list(range(20)),
            "outcomes": sample(),
        },
        base,
        {s: str(s).encode() for s in range(20)},
    )
    library = {
        (n, a): (n, sandbox.identifier(edit.source), edit) for n in range(1, 49) for a in d.ARMS
    }
    monkeypatch.setattr(run, "donors", lambda: library)

    class Trials:
        def one(self, path, job, scene, data, search):
            assert search == (path.parts[-4] == "screen")
            value = (
                (sample() if data == base.source else sample(1, 0))[scene]
                if search
                else "truncated"
            )
            return {"episode": {"layout_hash": str(scene), "outcome": value}}

    screen = run.Experiment(
        Journal(tmp_path / "screen", "prior"), Trials(), {"panels": [list(range(20))]}
    )
    choices = screen.screen([recipient])
    assert len(screen.jobs) == 2 and screen.positions == d.BUDGET["screen"] // 2
    assert (tmp_path / "screen" / sim.PEG / "starts" / "15.bin").read_bytes() == b"15"
    monkeypatch.setattr(run, "prior_layouts", lambda: {str(s) for s in range(20)})
    fresh = run.Experiment(Journal(tmp_path / "test", "next"), Trials(), None)
    result = fresh.fresh(choices)
    assert fresh.positions == d.BUDGET["test"] // 2 and len(fresh.jobs) == 2
    assert len(result["assignments"][0]["order"]) == 2 and len(result["layouts"]) == 512
    assert len(set(result["assignments"][0]["entries"].values())) == 2
    monkeypatch.setattr(run, "prior_layouts", lambda: {str(d.scenes()[0])})
    with pytest.raises(ValueError, match="matched layout"):
        run.Experiment(Journal(tmp_path / "collision", "next"), Trials(), None).fresh(choices)
