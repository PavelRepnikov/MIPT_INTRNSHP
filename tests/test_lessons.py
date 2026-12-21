"""Blind, finite Kits lesson transfer. Provider calls are always replaced by local fixtures."""

import json
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from benchmarks import deepseek
from discovery import design as d
from discovery import fields, lab, prompts
from lessons import contrast, generate, memory, plan, source, study, tokens
from search import logs, model
from tests.test_discovery_loop import generated, report


def review(pairs):
    return {
        "lessons": [
            {
                **{k: p[k] for k in memory.SUPPORT},
                **{
                    k: "Only a synthetic example of conditional testable evidence across tasks."
                    for k in memory.WORDS
                },
            }
            for p in pairs
        ]
    }


def test_only_independent_kits_training_records_enter_memory():
    pairs = source.load()
    assert [p["id"] for p in pairs] == ["kits-prefix-03", "kits-prefix-05", "kits-local-10"]
    assert [p["limit_kind"] for p in pairs] == ["reversal", "both_missed", "both_missed"]
    for p in pairs:
        assert set(p["samples"]) == {str(p["witness"]), str(p["limit"])}
        for key in ("witness", "limit"):
            item = p["samples"][str(p[key])]
            assert p["first_difference"][p[key]] < min(t["steps"] for t in item.values())
            assert item[str(p["on"])]["result"] == ("success" if key == "witness" else "truncated")
    journal = logs.read(d.HERE / "results/journal.json")
    receipts = {k: logs.read(d.RECEIPTS[k]) for k in ("prefix", "fork")}
    # Neither a decision on another task nor the validation or test block is a dependency.
    journal["decisions"] = {s: {"kits": journal["decisions"][s]["kits"]} for s in receipts}
    journal["calls"] = {
        n: c for n, c in journal["calls"].items() if n.startswith(("kits-prefix-", "kits-local-"))
    }
    assert len(source.eligible(journal, receipts)) == 10
    journal["calls"]["kits-local-10"]["request"]["shown"].append("not-allowed")
    with pytest.raises(ValueError, match="without peer"):
        source.eligible(journal, receipts)
    for role, draft in (("extract", None), ("review", review(pairs))):
        body = prompts.compact(memory.request(role, pairs, draft))
        for bad in (
            "layout_hash",
            "milestones",
            "peg-prefix",
            "assembly-",
            "kits-transfer",
            '"seed":',
            '"test_scores"',
            "holdout",
        ):
            assert bad not in body


@pytest.mark.parametrize(
    "field,bad",
    [
        ("id", "kits-transfer-10"),
        ("on", False),
        ("off", 0),
        ("witness", 5),
        ("limit", 0),
        ("limit_kind", "both_missed"),
        ("test", "x\n# malicious"),
        ("expect", ""),
        ("change", ["x"]),
    ],
)
def test_claims_require_exact_negative_and_positive_references(field, bad):
    pairs = source.load()
    obj = review(pairs)
    obj["lessons"][0][field] = bad
    value = memory.parse(generated(json.dumps(obj)), pairs)
    assert len(value["excluded"]) == 1
    assert value["lessons"] == obj["lessons"][1:]
    body = memory.render(pairs[:1], value, size=len)
    assert body["text"]["report"] == body["text"]["lesson"]


def test_empty_malformed_ambiguous_and_lost_extractions_cannot_publish_claims():
    pairs = source.load()
    obj = review(pairs)
    obj["lessons"] = [obj["lessons"][0]] * 2
    for gen in (
        None,
        generated("[]"),
        generated('{"lessons":[],"lessons":[]}'),
        generated(json.dumps(obj)),
        generated("data"),
        {**generated(json.dumps(review(pairs))), "finish_reason": "length"},
    ):
        decision = memory.parse(gen, pairs)
        assert not decision["lessons"] and decision["excluded"]


def test_calibration_and_length_matching_with_pinned_tokenizer():
    if not tokens.PATH.exists():
        pytest.skip("optional tokenizer data")
    pytest.importorskip("tokenizers")
    journal = logs.read(d.HERE / "results/journal.json")
    for record in journal["calls"].values():
        assert (
            tokens.count(record["request"]["body"])
            == record["response"]["generation"]["input_tokens"]
        )
    pairs = source.load()
    result = memory.render(pairs, review(pairs))
    assert {e["status"] for e in result["entries"]} == {"included"}
    assert tokens.size(result["text"]["report"]) == tokens.size(result["text"]["lesson"])
    assert "conditional testable" not in result["text"]["report"]
    assert "conditional testable" in result["text"]["lesson"]
    assert all(
        prompts.compact(source.facts(p)) in each for each in result["text"].values() for p in pairs
    )


def test_paired_metric_counts_only_measurable_cases():
    pred = contrast.forecast("# PREDICT: tag-15 down\n")
    assert pred == {"metric": "tag-15", "direction": "down"}
    assert not contrast.forecast("# PREDICT: tag-300 up")
    assert not contrast.forecast("# PREDICT: success up\n# PREDICT: tag-1 up")
    ok = {"result": "success", "steps": 4}
    notes = {"status": "matched", "events": [[0, 15, 1], [1, 5, 90], [3, 15, 5]]}
    assert contrast.reading("tag-15", ok, notes) == 3
    assert contrast.reading("tag-15", ok, {**notes, "status": "diverged"}) is None
    assert contrast.reading("tag-15", {"result": "policy_error"}, notes) is None
    assert contrast.reading("tag-2", ok, notes) is None
    assert contrast.reading("steps", ok) == 4
    stats = contrast.verdict(pred, [(7, None), (6, 2), (1, 3)])
    assert stats["verdict"] == "agrees" and stats["missing"] == 1
    assert contrast.verdict(pred, [(0, None)])["verdict"] == "unknown"
    assert contrast.verdict(pred, [(2, 2)])["verdict"] == "flat"
    assert contrast.verdict(pred, [(0, 1)])["verdict"] == "opposite"


def test_register_all_sixty_including_source_and_order_randomization(tmp_path):
    design = plan.design()
    assert design["editor_requests"] == 6 and design["search"]["request_cap"] == 54
    assert design["search"]["max_rollouts"] == {"training": 972, "validation": 2592, "test": 1536}
    assert design["search"]["max_diagnostic_replays"] == 162
    for order in design["order"]:
        assert len(order) == 18 and all("prefix" in n for n in order[:6])
    assert sum("lesson" in order[i] for order in design["order"] for i in range(6, 18, 2)) == 9
    gate = study.Ledger(tmp_path, design)
    assert gate.count() == 0
    with pytest.raises(ValueError, match="successive"):
        gate.guard(tmp_path / gate.slots[2], True)
    with pytest.raises(ValueError, match="known call"):
        gate.guard(tmp_path / "extra", True)
    for cap in (None, 0, 59, 61):
        with pytest.raises(ValueError, match="exact 60"):
            study.execute(workers=1, limit=cap)
    path = tmp_path / gate.slots[1]
    path.mkdir(parents=True)
    logs.write(path / "request.json", {})
    with pytest.raises(ValueError, match="global call order"):
        gate.count()


def test_no_length_only_pair_or_failure_only_pair_can_be_a_donor():
    original = logs.read(d.HERE / "results/journal.json")
    row = original["decisions"]["prefix"]["kits"]["rows"]["kits-prefix-03"]
    for i, diff in enumerate(row["first_move_diff"]):
        for j in range(len(diff)):
            diff[j] = min(row["versions"][v]["train"][j]["steps"] for v in (0, i + 1))
    assert source.pair(row) is None
    assert source.pair(original["decisions"]["prefix"]["kits"]["rows"]["kits-prefix-01"]) is None


@contextmanager
def fake(root, stage, key, starts, previous, exclude, workers):
    folder = root / stage / key
    if workers:
        folder.mkdir(parents=True, exist_ok=True)
        logs.write(folder / "timing.json", {"active_s": 0.0})

    def measure(programs, *, probe=False):
        rows = {
            name: report(int(raw.startswith(b"V = 1")), len(starts))
            for name, raw in programs.items()
        }
        return rows, [[0] * len(starts) for _ in range(max(0, len(programs) - 1))]

    yield SimpleNamespace(
        root=root,
        seeds=starts,
        timer=SimpleNamespace(checkpoint=lambda: None),
        measure=measure,
        summary=lambda: {"layouts": dict.fromkeys(map(str, starts), stage)},
    )


def test_whole_loop_rebuilds_every_prompt_and_reserves_a_lost_reply_once(tmp_path, monkeypatch):
    pairs = source.load()
    lock = {"design": plan.design()}
    calls = []

    def fixture(body):
        calls.append(body)
        idx = len(calls)
        if idx == 1:
            raise TimeoutError
        if idx <= 6:
            return generated(json.dumps(review(pairs)))
        return generated(f"""# TRANSFER: kits-prefix-03 | experiment
# PREDICT: success up
def act(obs):
    label = {idx}
    return [V / 10]*7
""")

    monkeypatch.setattr(deepseek, "token", lambda: "fixture")
    monkeypatch.setattr(model, "propose", fixture)
    monkeypatch.setattr(plan, "ROOT", tmp_path)
    monkeypatch.setattr(plan, "verify", lambda **kw: lock)
    monkeypatch.setattr(lab, "stage_book", fake)
    monkeypatch.setattr(fields, "attach", lambda *args: None)
    monkeypatch.setattr(tokens, "size", lambda text: len(text.split()))

    def run(phase):
        return study.execute(tmp_path, workers=1, limit=60, through=phase)

    with pytest.raises(RuntimeError, match="Resume"):
        run("memory")
    assert len(calls) == 1
    assert run("memory")["stage"] == "memory"
    assert len(calls) == 6 and not (tmp_path / "search").exists()
    assert run("fork")["usage"]["replies"] == 59
    assert len(calls) == 60 and not any(tmp_path.glob("search/repeat-*/validation"))
    result = run("validation")
    assert result["stage"] == "validation" and not any(tmp_path.glob("search/repeat-*/test"))
    result = run("test")
    assert result["paired"]["mean"]["tied"] == 3
    assert result == study.execute(tmp_path) == run("test")
    assert len(calls) == 60
    for i, order in enumerate(lock["design"]["order"]):
        prefix = tmp_path / "search" / f"repeat-{i + 1:02d}"
        for j, slot in enumerate(order):
            req = logs.read(prefix / "requests" / slot / "request.json")
            assert req["body"] == calls[6 + 18 * i + j]
            message = req["body"]["messages"][-1]["content"]
            assert ("kits-prefix-03" in message) == ("prefix" not in slot or len(req["shown"]) > 0)
            assert ("Source entries" in message) == ("prefix" not in slot)
            assert ("conditional testable" in message) == ("lesson" in slot)
            assert not any(term in message for term in ("-report-", "-lesson-"))
            assert "milestones" not in message and "test_scores" not in message
            if slot.endswith("06"):
                assert '"verdict":"agrees"' in message
        raw = logs.read(prefix / "fork/peg/seal.json")["data"]["rows"]
        assert all(r["reuse"]["status"] == "paired" for r in raw.values())
    original = tmp_path / lock["design"]["ledger"][1] / "request.json"
    logs.write(original, {"changed": 1})
    with pytest.raises(ValueError, match="recorded editor"):
        study.execute(tmp_path)
    assert len(calls) == 60


def test_source_only_revision_and_response_ids_are_validated(monkeypatch):
    pairs = source.load()
    archive = memory.render(pairs, review(pairs), size=lambda s: len(s.split()))
    monkeypatch.setattr(tokens, "size", lambda text: len(text.split()))
    slots = [slot for _, slot in lab.schedule(plan.SPEC)]
    rows = {
        s.name: {
            "name": s.name,
            "arm": s.arm,
            "turn": s.turn,
            "claims": {},
            "problem": "no reply",
            "versions": [],
            "text": s.key if s.arm == "prefix" else s.arm + " forbidden peer",
        }
        for s in slots
    }
    for slot in slots:
        body = generate.request(slot, rows, archive)["body"]
        msg = body["messages"][-1]["content"]
        if slot.arm == "report":
            assert "lesson forbidden peer" not in msg and "conditional testable" not in msg
        if slot.arm == "lesson":
            assert "report forbidden peer" not in msg
        if slot.arm == "prefix":
            assert "kits-prefix-" not in msg
    row = {"claims": {"transfer": "kits-prefix-03 | kits-local-10"}, "versions": [{}, {}]}
    assert contrast.attribution(row, [p["id"] for p in pairs])["status"] == "invalid_source"
