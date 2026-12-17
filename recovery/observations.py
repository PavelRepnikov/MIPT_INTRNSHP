"""Read the four sealed stages. Each reserved position has a stable, paired address."""

from dataclasses import dataclass
from pathlib import Path

from search import logs
from study.rollouts import LOST

from . import collect, feedback
from . import protocol as p
from .metrics import MISSING
from .protocol import require


def diagnostic(row):
    """Distinguish a lost attempt from the rest of a panel that was never submitted."""
    values = collect.outcomes(row)
    if row["status"] == "incomplete":
        require(len(values) < 8 and row["policy"], "interrupted episode")
        values.append("interrupted")
    else:
        require(len(values) == (8 if row["policy"] else 0), "diagnostic length")
    return values + ["unavailable"] * (8 - len(values))


@dataclass(frozen=True)
class Series:
    folder: Path
    program: Path
    slot: int
    arm: str
    policy: str | None
    scenes: tuple[int, ...]
    outcomes: tuple[str, ...]

    def trials(self):
        for scene, outcome in zip(self.scenes, self.outcomes, strict=True):
            path = self.folder / f"{scene}.json"
            if outcome in MISSING:
                require(
                    (not path.exists() if outcome == "unavailable" else logs.read(path) == LOST),
                    "missing trial",
                )
                item = None
            else:
                item = logs.read(path)
                ep = item["episode"]
                require(
                    item["policy"] == self.policy
                    and (ep["seed"], ep["outcome"]) == (scene, outcome),
                    "trial identity",
                )
            yield path, scene, outcome, item


class Study:
    """A read-only view for analysis after the final seal. No provider or simulator calls."""

    def __init__(self, root=p.ROOT, *, demo=False):
        self.root = Path(root)
        manifest = logs.read(self.root / "manifest.json")
        self.identity = manifest["identity"]
        self.plan = self.identity["plan"]
        self.demo = demo
        require(
            self.identity["id"] == ("recovery-rehearsal" if demo else p.ID)
            and self.plan["demo"] is demo,
            "study",
        )
        self.receipts, self.data = {}, {}
        for stage in p.STAGES:
            path = p.receipt(stage)
            item = logs.read(self.root / path.name if demo else path)
            seal = logs.read(self.root / stage / "seal.json")
            require(
                item["study"] == self.identity["id"]
                and item["stage"] == stage
                and seal == item["seal"]
                and logs.digest(item["data"]) == seal["summary"]
                and (stage != "survey" or item["previous"] == logs.digest(manifest)),
                "receipt",
            )
            self.receipts[stage] = logs.digest(item)
            self.data[stage] = item["data"]
        selected = self.data["parents"]
        self.pairs = {b["slot"]: b for b in selected["pairs"]}
        self.budget = selected["budget"]
        self.scenes = tuple(self.data["test"]["scenes"])
        require(
            list(self.pairs) == selected["eligible"][: self.plan["max_parents"]]
            and self.budget == p.budget(self.plan, len(self.pairs))
            and list(self.scenes) == self.plan["test"][: self.budget["held_out"]],
            "allocation",
        )
        self.gates, self.rows = {}, {}
        for stage in ("parents", "repairs"):
            for slot, arm in self.order(stage):
                path = self.root / stage / collect.key(slot, arm)
                row = logs.read(path / "decision.json")
                require(
                    (row["slot"], row["arm"]) == (slot, arm)
                    and [t["seed"] for t in row["trials"]]
                    == list(self.challenge(slot)[: len(row["trials"])]),
                    "proposal",
                )
                self.rows[slot, arm] = row
        for slot, decision in zip(self.pairs, self.data["repairs"]["decisions"], strict=True):
            pair = self.pairs[slot]
            parent = self.rows[slot, "parent"]
            require(
                slot == decision["slot"]
                and decision["parent"] == parent["policy"] == pair["policy"],
                "matched parent",
            )
            self.gates[slot] = {}
            for arm in p.ARMS:
                row = self.rows[slot, arm]
                reason = feedback.gate(collect.outcomes(parent), collect.outcomes(row))
                require(
                    decision["arms"][arm]
                    == {
                        "policy": row["policy"],
                        "status": row["status"],
                        "gate": reason,
                        "deploy": arm if reason == "adopt" else "parent",
                    }
                    and row["body"] == pair["prompts"][arm],
                    "deployment rule",
                )
                self.gates[slot][arm] = reason
        self.assessment = {}
        for slot, arm in self.order("test"):
            panel = logs.read(self.root / "test" / collect.key(slot, arm) / "panel.json")
            values = panel["outcomes"]
            policy = self.rows[slot, arm]["policy"]
            require(
                (panel["slot"], panel["arm"], panel["policy"]) == (slot, arm, policy)
                and len(values) == len(self.scenes)
                and all((s == "unavailable") == (policy is None) for s in values),
                "assessment",
            )
            self.assessment[slot, arm] = tuple(values)

    def order(self, stage):
        if stage == "parents":
            for slot in range(1, 1 + self.plan["drafts"]):
                yield slot, "parent"
        else:
            require(stage in ("repairs", "test"), "stage")
            for slot, pair in self.pairs.items():
                for arm in pair["order" if stage == "repairs" else "test_order"]:
                    yield slot, arm

    def challenge(self, slot):
        survey = self.data["survey"]
        return tuple(survey["panels"][survey["assignments"][slot - 1]])

    def series(self, stage, slot, arm):
        job = collect.key(slot, arm)
        row = self.rows[slot, arm]
        source_stage = "parents" if arm == "parent" else "repairs"
        require(stage in (source_stage, "test"), "source stage")
        return Series(
            self.root / stage / job,
            self.root / source_stage / job / "program.py",
            slot,
            arm,
            row["policy"],
            self.scenes if stage == "test" else self.challenge(slot),
            self.assessment[slot, arm] if stage == "test" else tuple(diagnostic(row)),
        )

    def blocks(self, assessment=None):
        """Keep deployment fixed, including for a repeatability analysis."""
        outcomes = self.assessment if assessment is None else assessment
        return [
            {
                "slot": slot,
                "partial": pair["partial"],
                "missing_target": pair["missing_target"],
                "gate": self.gates[slot],
                "diagnostic": {arm: diagnostic(self.rows[slot, arm]) for arm in p.OPTIONS},
                "test": {arm: list(outcomes[slot, arm]) for arm in p.OPTIONS},
            }
            for slot, pair in self.pairs.items()
        ]
