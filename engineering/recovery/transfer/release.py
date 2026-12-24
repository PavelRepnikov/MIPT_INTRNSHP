"""Verify the transfer tables, stored repeats and optionally the full transfer journals."""

from search import logs

from .. import replay as engine
from .. import verification
from ..protocol import require
from . import check, evidence, export, movies, replay, run
from . import design as d
from .observations import Study

REVIEW = (
    "check.py",
    "registration.json",
    "choices.json",
    "assessment.json",
    "results/choices.csv",
    "results/sources.json",
    "results/opportunities.csv",
    "results/paired.csv",
    "results/screen.csv.xz",
    "results/test.csv.xz",
    "results/summary.json",
    "replication/summary.json",
    "videos/index.json",
    *("videos/" + name for name in movies.SOURCES),
    *("videos/" + label + ".mp4" for label in movies.NAMES),
)


def verify_repeats(result):
    return verification.verify_repeats(result, d, replay)


def verify(*, full=False):
    result = check.verify()
    verify_repeats(result)
    study = None
    if full:
        if d.ROOT.exists():
            evidence.verify(against=d.ROOT)
        else:
            evidence.restore()
        print("Transfer archives verified", flush=True)
        run.run("test", audit=True)
        study = Study()
        require(
            logs.read(replay.OUTPUT / "manifest.json")
            == {**engine.manifest(study, replay.SCHEDULE), "workers": 4},
            "transfer replay files",
        )
        export.build(study, verify=True)
        replay.verify(study)
    movies.verify(study=study)
    print("Verified", d.ID, flush=True)
