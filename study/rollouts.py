"""Evaluate and check one scene at a time. Search and held-out traces live separately."""

import hashlib
from collections import Counter

from evaluator import protocol, sandbox
from evaluator import simulator as sim
from search import evaluation, logs
from search.resets import MAX_ROUNDED_CHANNELS, MatchedStarts

LOST = {"interrupted": True}


class Trials:
    """Open a simulator only for new work. Rebuild summaries from existing journals offline."""

    def __init__(self, journal, simulators, checkpoint):
        self.journal = journal
        self.simulators = simulators
        self.checkpoint = checkpoint
        self.env = None
        self.frames = {}
        self.counts = Counter()

    def close(self):
        if self.env is not None:
            self.env.close()
            self.env = None

    def _base(self, task):
        return self.journal.path / task

    def environment(self, task):
        if self.env is not None and self.env.spec.id != task:
            self.close()
        if self.env is None:
            self.env = MatchedStarts(sim.make_env(task, False), self._base(task))
            if sim.metadata(self.env, False) != self.simulators[task]:
                raise ValueError(f"{task} simulator or assets differ from registration")
        return self.env

    def _check(self, task, scene, policy, record, search):
        ep = record["episode"]
        n = len(ep["actions"])
        if (
            record["policy"] != policy
            or record["simulator"] != self.simulators[task]
            or record["policy_timeout_s"] != evaluation.TIMEOUT
            or (ep["task"], ep["seed"], ep["limit"]) != (task, scene, sim.HORIZONS[task])
            or n > ep["limit"]
            or len(ep["state_hashes"]) != n + 1
            or record["success"] != (ep["outcome"] == "success")
            or ("diagnosis" in record) != search
            or (search and len(record["driver"]) != n)
        ):
            raise ValueError("Inconsistent simulator record or policy")
        key = (task, scene)
        if key not in self.frames:
            frame = (self._base(task) / "starts" / f"{scene}.bin").read_bytes()
            if (
                len(frame) != 96 + protocol.frame_size(False)
                or hashlib.sha256(frame[32:]).digest() != frame[:32]
            ):
                raise ValueError("Invalid public reset frame")
            self.frames[key] = (
                frame[32:96].decode("ascii"),
                hashlib.sha256(frame[96:]).hexdigest(),
            )
        state, public = self.frames[key]
        actual = logs.digest([record["simulator"], ep["layout_hash"], ep["state_hashes"][0]])
        capture = record["capture"]
        if (
            state != actual
            or public != ep["reset_sensor_hash"]
            or not 0 <= capture["rounded_channels"] <= MAX_ROUNDED_CHANNELS
            or (not capture["rounded_channels"] and public != capture["raw_sensor_sha256"])
        ):
            raise ValueError("Physical state or public reset mismatch")
        self.counts.update(episodes=1, actions=n, state_hashes=n + 1, native=int(record["success"]))

    def one(self, path, job, scene, source, *, search):
        policy = sandbox.identifier(source)
        binding = logs.digest([job.key, scene, policy, search])

        def execute():
            return evaluation.evaluate(
                self.environment(job.task),
                source,
                scene,
                diagnose=search,
                camera=search and job.camera_clearance,
                entry=search and job.placement_entry,
            )

        record = self.journal.attempt(path / f"{scene}.json", binding, execute, lost=LOST)
        if self.checkpoint:
            self.checkpoint()
        if record == LOST:
            self.counts["lost_attempts"] += 1
            return None
        self._check(job.task, scene, policy, record, search)
        return record

    def search(self, path, job, source, row, history):
        """As in the pilots, a partial search batch cannot enter the archive."""
        for seed in job.scenes:
            record = self.one(path, job, seed, source, search=True)
            row["simulator_calls"] += 1
            if record is None:
                row.update(status="interrupted", diagnostic="Interrupted simulator attempt")
                return
            row["trials"].append(evaluation.summarize(record))
        trials = row["trials"]
        outcomes = [t["feedback"]["outcome"] for t in trials]
        row.update(
            successes=outcomes.count("success"),
            progress=sum(t["progress"] for t in trials),
            behavior=logs.digest([(t["actions"], t["feedback"]["outcome"]) for t in trials]),
            status="evaluated",
        )
        if all(o in evaluation.ERRORS for o in outcomes):
            row.update(status="failed", diagnostic="All trials failed inside the policy")
        if "edit" in row:
            parent = history[row["edit"]["anchor"] - 1]

            def wins(items):
                return {t["seed"] for t in items if t["feedback"]["outcome"] == "success"}

            before, after = wins(parent["trials"]), wins(trials)
            row.update(recovered=len(after - before), lost=len(before - after))

    def score(self, path, job, scenes, source):
        """An absent test record consumes only its assigned scene, with no second try."""
        trials = []
        for scene in scenes:
            row = {"scene": scene, "outcome": "empty", "steps": 0, "events": {}}
            if source is not None:
                record = self.one(path, job, scene, source, search=False)
                if record is None:
                    row["outcome"] = "interrupted"
                else:
                    ep = record["episode"]
                    row.update(
                        outcome=ep["outcome"], steps=len(ep["actions"]), events=ep["milestones"]
                    )
            trials.append(row)
        return trials
