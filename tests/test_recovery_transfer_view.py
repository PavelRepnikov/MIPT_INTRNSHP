import csv
import json

from recovery.transfer import design as d
from recovery.transfer import export, view


def test_transfer_donors_and_recipients_use_distinct_boundaries(tmp_path, monkeypatch):
    span = {"place": {"start": 2, "end": 3}}
    original = {"place": {"start": 6, "end": 9}}
    data = {
        "recipients": [{"definitions": n, "phases": original} for n in ("A", "B")],
        "donors": {"donor": span},
    }
    (tmp_path / "sources.json").write_text(json.dumps(data))
    recipients = [
        {
            "study": study,
            "scenes": list(range(20)),
            "outcomes": ["success", "policy_error"] + ["truncated"] * 18,
        }
        for study in ("x", "y")
    ]

    def actions(arms):
        return [{"recipient": slot, "arm": a} for slot in (1, 2) for a in arms]

    monkeypatch.setattr(view.check, "read", lambda *_: {"recipients": recipients})
    monkeypatch.setattr(
        view.check,
        "verify",
        lambda *_: {"screen": actions(d.ARMS), "fresh": actions(["recipient", *d.ARMS])},
    )
    export.table(
        tmp_path / "screen.csv.xz",
        (
            {"slot": s, "name": "proposal", "outcome": "policy_error" if s == 2 else "success"}
            for s in (1, 2)
            for _ in range(20)
        ),
    )
    with (tmp_path / "opportunities.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ["recipient", "arm", "pair", "priority", "donor", "name", "function", "gate"]
        )
        for s in (1, 2):
            for i in range(1, 193):
                for a in d.ARMS:
                    writer.writerow(
                        [s, a, 4, i, "donor", "proposal", "place", "adopt"]
                        if i < 192
                        else [s, a, 1, i, "", "", "place", "unavailable"]
                    )
    first, second = view.payload(tmp_path)
    assert first["bounds"]["place"] == [6, 9]
    assert first["options"]["draft"][0]["span"] == [2, 3]
    assert first["options"]["draft"][0]["values"] == ["success"] * 20
    assert second["options"]["context"][0]["values"] == ["policy_error"] * 20
    assert second["options"]["usual"][-1]["values"] == []
    assert second["options"]["usual"][-1]["span"] is None
