"""Verify the phase tables, stored repeats and optionally the full phase journals."""

from search import logs

from .. import replay as engine
from .. import verification
from ..protocol import require
from . import check, evidence, export, replay, run
from . import design as d
from .observations import Study

REVIEW = (
    "check.py",
    "registration.json",
    "choices.json",
    "assessment.json",
    "results/choices.csv",
    "results/screen.csv",
    "results/pairs.csv",
    "results/episodes.csv.xz",
    "results/summary.json",
    "results/intervals.json",
    "replication/summary.json",
)


def verify_repeats(result):
    return verification.verify_repeats(result, d, replay)


def verify(*, full=False):
    result = check.verify(intervals=True)
    verify_repeats(result)
    if full:
        if d.ROOT.exists():
            evidence.verify(against=d.ROOT)
        else:
            evidence.restore()
        print("Phase archives verified", flush=True)
        run.run("test", audit=True)
        study = Study()
        require(
            logs.read(replay.OUTPUT / "manifest.json")
            == {**engine.manifest(study, replay.SCHEDULE), "workers": 4},
            "phase replay files",
        )
        export.build(study, verify=True)
        replay.verify(study)
    print("Verified", d.ID, flush=True)
