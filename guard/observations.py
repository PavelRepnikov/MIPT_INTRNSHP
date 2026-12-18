"""Index the sealed programs, both physical executions and logical deployments."""

from pathlib import Path

from evaluator import sandbox
from recovery.collect import key
from recovery.observations import Series
from search import logs
from study import register

from . import census, collect, planning, protocol
from .case import design as case
from .scoring import KNOWN, require


class Study:
    """A read-only view. No environment reset, generated-code execution or model request."""

    def __init__(self, d, *, demo_root=None):
        require(d is protocol or (d is case and demo_root is None), "study name")
        self.design = d
        self.demo = demo_root is not None
        self.root = Path(demo_root) if self.demo else d.ROOT
        manifest = logs.read(self.root / "manifest.json")
        self.identity = manifest["identity"]
        if self.demo:
            expected = protocol.identity(demo=True)
        else:
            expected = d.identity()
            if d is protocol:
                expected["case_receipt"] = protocol.prior_case()[0]
        require(self.identity == expected, "study manifest")
        self.receipts, self.data, self._index = {}, {}, {}
        revision = manifest["revision"]
        binding = logs.digest(manifest)
        for stage, path in zip(d.STAGES, d.RECEIPTS, strict=True):
            if self.demo:
                path = self.root / path.name
            else:
                new = register.publication(path)
                register.git("merge-base", "--is-ancestor", revision, new + "^")
                revision = new
            row = logs.read(path)
            seal = logs.read(self.root / stage / "seal.json")
            require(
                row["study"] == self.identity["id"]
                and row["stage"] == stage
                and row["previous"] == binding
                and not seal["pending"]
                and row["seal"] == seal
                and seal["summary"] == logs.digest(row["data"]),
                "receipt " + stage,
            )
            binding = logs.digest([row, revision])
            self.receipts[stage] = logs.digest(row)
            self.data[stage] = row["data"]
            if stage != "survey":
                self._index[stage] = {}
        self.scenes = tuple(self.data["test"]["scenes"])
        if d is case:
            schedule = case.schedule()
            require(list(self.scenes) == schedule["scenes"], "fixed seeds")
            entries = {k: sandbox.identifier(v) for k, v in case.policies().items()}
            self.groups = [
                {
                    "slot": case.SLOT,
                    "entries": entries,
                    "sources": {name: name for name in entries},
                    "programs": [
                        {"name": name, "source": name, "policy": entries[name]}
                        for name in schedule["order"]
                    ],
                }
            ]
            self.families = {case.SLOT: census.RESERVED}
        else:
            self._diagnostics()
        expected = [
            {"slot": group["slot"], "name": job["name"], "policy": job["policy"], "reason": ""}
            for group in self.groups
            for job in group["programs"]
        ]
        require(self.data["test"]["jobs"] == expected, "execution order")
        for job in expected:
            self._add("test", job, self.scenes)

    def _diagnostics(self):
        screening, choices = self.data["parents"], self.data["repairs"]
        selected = screening["selected"]
        budget = planning.budget(len(selected), demo=self.demo)
        self.groups = choices["assignments"]
        require(
            screening["budget"] == budget
            and self.scenes == tuple(self.identity["plan"]["test"][: budget["layouts"]])
            and [d["slot"] for d in choices["decisions"]] == selected
            and len(self.groups) == len(selected) == len(set(selected))
            and set(selected) == {b["slot"] for b in self.groups},
            "sample",
        )
        self.families = (
            {1: "demo"}
            if self.demo
            else {r["slot"]: r["family"] for r in logs.read(census.INDEX)["parents"]}
        )
        for row in screening["screen"]:
            self._add("parents", row, self.challenge(row["slot"]))
        decisions = {r["slot"]: r["proposals"] for r in choices["decisions"]}
        for call in choices["calls"]:
            s, i = call["slot"], call["round"]
            rules = ("open", "wrapped") if call["arm"] == "open" else ("focused",)
            for rule in rules:
                self._add("repairs", decisions[s][f"{rule}{i}"], self.challenge(s))

    def _add(self, stage, row, scenes):
        s, name, policy = row["slot"], row["name"], row["policy"]
        folder = self.root / stage / key(s, name)
        if stage == "test":
            detail = logs.read(folder / "panel.json")
            outcomes = detail.pop("outcomes")
            require(
                detail == row and len(outcomes) == len(scenes) and set(outcomes) <= KNOWN,
                "assessment",
            )
        else:
            detail = logs.read(folder / "decision.json")
            trials = detail.pop("trials")
            if stage == "repairs":
                detail.pop("request")
            require(
                detail == row
                and collect.outcomes(trials) == row["outcomes"]
                and tuple(t["seed"] for t in trials) == scenes[: len(trials)]
                and (policy or not trials),
                "diagnostic",
            )
            outcomes = collect.observed(row["outcomes"], policy)
        path = folder / "program.py"
        require(
            (s, name) not in self._index[stage]
            and (
                sandbox.identifier(sandbox.load_source(path)) == policy
                if policy
                else not path.exists()
            ),
            "unique policy address",
        )
        self._index[stage][s, name] = Series(folder, path, s, name, policy, scenes, tuple(outcomes))

    def challenge(self, slot):
        return tuple(self.data["survey"]["panels"][slot - 1])

    def order(self, stage):
        return list(self._index[stage])

    def series(self, stage, slot, name):
        return self._index[stage][slot, name]

    def deployed(self, group):
        physical = {
            job["policy"]: self.series("test", group["slot"], job["name"])
            for job in group["programs"]
        }
        require(
            len(physical) == len(group["programs"])
            and physical.keys() == set(group["entries"].values()),
            "shared policy",
        )
        return {role: physical[digest] for role, digest in group["entries"].items()}

    def blocks(self, repeated=None):
        """One paired vector per method. Copy identical positions only from the same observation."""
        return [
            {
                "slot": g["slot"],
                "family": self.families[g["slot"]],
                "entries": g["entries"],
                "outcomes": {
                    role: list(s.outcomes) if repeated is None else repeated[s.slot, s.arm]
                    for role, s in self.deployed(g).items()
                },
            }
            for g in self.groups
        ]
