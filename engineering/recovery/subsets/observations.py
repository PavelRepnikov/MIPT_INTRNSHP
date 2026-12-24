"""Paired views of recorded phase interventions and the 13 fresh assignments."""

from search import logs

from .. import collect
from .. import protocol as p
from ..observations import Series
from ..protocol import require
from . import design as d


def expand(values, diagnostic, available):
    """Expand a diagnostic gap without treating unissued trials as faults or clean results."""
    if not diagnostic:
        require(len(values) == d.N and available, "comparison panel")
        return tuple(values)
    require(len(values) <= 8 and (available or not values), "diagnostic results")
    if len(values) < 8 and available:
        values = [*values, "interrupted"]
    return tuple(values) + ("unavailable",) * (8 - len(values))


def prior(slot, arm):
    """Read outcomes at the two original masks. These trials were paid for previously."""
    stage = "parents" if arm == "parent" else "repairs"
    row = logs.read(p.ROOT / stage / collect.key(slot, arm) / "decision.json")
    require((row["slot"], row["arm"]) == (slot, arm), "original address")
    return collect.outcomes(row)


class Study:
    def __init__(self):
        self.root = d.ROOT
        manifest = logs.read(self.root / "manifest.json")
        self.identity = manifest["identity"]
        require(self.identity == d.identity(), "phase experiment identity")
        self.receipts, self.data, self.panels = {}, {}, {}
        survey = logs.read(p.receipt("survey"))["data"]
        for stage, path in zip(d.STAGES, d.RECEIPTS, strict=True):
            receipt = logs.read(path)
            data = self.data[stage] = receipt["data"]
            require(
                receipt["study"] == d.ID
                and receipt["stage"] == stage
                and receipt["seal"] == logs.read(self.root / stage / "seal.json")
                and receipt["seal"]["summary"] == logs.digest(data),
                "phase experiment seal",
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
                scenes = (
                    survey["panels"][survey["assignments"][slot - 1]]
                    if diagnostic
                    else data["scenes"]
                )
                by_job[slot, name] = Series(
                    folder,
                    folder / "program.py",
                    slot,
                    name,
                    job["policy"],
                    tuple(scenes),
                    expand(values, diagnostic, bool(job["policy"])),
                )
        self.pairs = {r["slot"]: r for r in self.data["screen"]["decisions"]}
        self.assignments = {r["slot"]: r for r in self.data["test"]["assignments"]}
        require(list(self.pairs) == list(self.assignments) and len(self.pairs) == 48, "phase pairs")

    def order(self, stage):
        return list(self.panels[stage])

    def series(self, stage, slot, name):
        return self.panels[stage][slot, name]

    def values(self, slot, arm, repeated=None):
        """One vector per possible mask, including the two unmodified endpoints."""
        proposal = self.pairs[slot]["arms"][arm]
        full = proposal["full"]
        items = {0: prior(slot, "parent")}
        if full:
            items[full] = prior(slot, arm)
        for k in d.masks(full):
            name = f"{arm}{k:02d}"
            items[k] = list(
                self.series("screen", slot, name).outcomes
                if repeated is None
                else repeated["screen"][slot, name]
            )
        return items

    def deployment(self, slot, label):
        pair = self.assignments[slot]
        policy = pair["entries"][label]
        name = f"policy{pair['order'].index(policy):02d}"
        require(self.series("test", slot, name).policy == policy, "selected policy")
        return name
