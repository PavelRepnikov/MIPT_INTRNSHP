"""Read the two sealed journals and index every shared execution by its program."""

from search import logs

from .. import collect
from ..observations import Series
from ..protocol import require
from . import design as d


def expand(values, diagnostic):
    if not diagnostic:
        require(len(values) == d.N, "comparison positions")
        return tuple(values)
    require(len(values) <= d.M, "screen lengths")
    if len(values) < d.M:
        values = [*values, "interrupted"]
    return tuple(values) + ("unavailable",) * (d.M - len(values))


class Study:
    def __init__(self):
        self.root = d.ROOT
        self.identity = logs.read(self.root / "manifest.json")["identity"]
        require(self.identity == d.identity(), "transfer identity")
        self.receipts, self.data, self.panels = {}, {}, {}
        for stage, path in zip(d.STAGES, d.RECEIPTS, strict=True):
            receipt = logs.read(path)
            data = self.data[stage] = receipt["data"]
            require(
                receipt["study"] == d.ID
                and receipt["stage"] == stage
                and receipt["seal"] == logs.read(self.root / stage / "seal.json")
                and receipt["seal"]["summary"] == logs.digest(data),
                "transfer seal",
            )
            self.receipts[stage] = logs.digest(receipt)
            diagnostic = stage == "screen"
            leaf = "decision.json" if diagnostic else "panel.json"
            by_job = self.panels[stage] = {}
            for job in data["jobs"]:
                slot, name = job["slot"], job["name"]
                folder = self.root / stage / collect.key(slot, name)
                detail = logs.read(folder / leaf)
                values = detail.pop("outcomes")
                require(detail == job and (slot, name) not in by_job, "unique execution panel")
                scenes = data["panels"][slot - 1] if diagnostic else data["scenes"]
                by_job[slot, name] = Series(
                    folder,
                    folder / "program.py",
                    slot,
                    name,
                    job["policy"],
                    tuple(scenes),
                    expand(values, diagnostic),
                )
        self.pairs = {r["slot"]: r for r in self.data["screen"]["decisions"]}
        self.assignments = {r["slot"]: r for r in self.data["test"]["assignments"]}
        require(list(self.pairs) == list(self.assignments) == [1, 2], "two recipients")

    def order(self, stage):
        return list(self.panels[stage])

    def series(self, stage, slot, name):
        return self.panels[stage][slot, name]

    def deployment(self, slot, label):
        assignment = self.assignments[slot]
        policy = assignment["entries"][label]
        name = f"policy{assignment['order'].index(policy):02d}"
        require(self.series("test", slot, name).policy == policy, "assigned source")
        return name
