"""Read the fixed panel and index every program by its deployment label."""

from search import logs

from .. import collect
from ..observations import Series
from ..protocol import require
from . import design as d


class Study:
    def __init__(self):
        self.root = d.ROOT
        self.identity = logs.read(self.root / "manifest.json")["identity"]
        require(self.identity == d.identity(), "confirmation identity")
        receipt = logs.read(d.ASSESSMENT)
        panel = receipt["data"]
        require(
            receipt["study"] == d.ID
            and receipt["stage"] == "test"
            and receipt["seal"] == logs.read(self.root / "test" / "seal.json")
            and receipt["seal"]["summary"] == logs.digest(panel),
            "confirmation receipt",
        )
        self.data = {"test": panel}
        self.receipts = {"test": logs.digest(receipt)}
        self.panels = {}
        for job in panel["jobs"]:
            role = job["name"]
            folder = self.root / "test" / collect.key(d.SLOT, role)
            detail = logs.read(folder / "panel.json")
            outcomes = detail.pop("outcomes")
            require(
                detail == job and len(outcomes) == d.N and role not in self.panels, "case panel"
            )
            self.panels[role] = Series(
                folder,
                folder / "program.py",
                d.SLOT,
                role,
                job["policy"],
                tuple(panel["scenes"]),
                tuple(outcomes),
            )
        require(list(self.panels) == d.schedule()["order"], "case order")

    def order(self, stage):
        require(stage == "test", "case stage")
        return [(d.SLOT, role) for role in self.panels]

    def series(self, stage, slot, role):
        require(stage == "test" and slot == d.SLOT, "case address")
        return self.panels[role]
