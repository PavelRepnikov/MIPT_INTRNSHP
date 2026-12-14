"""Same CLI as study, with a scene pool behind the registered Trials interface."""

import os


def main():
    for key in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[key] = "1"

    from study import __main__ as cli
    from study import workflow

    from .pool import SceneTrials

    # Only the single-process constructor in this invocation changes. In
    # particular, admission checks and the DeepSeek transport stay in study.
    prior = workflow.Trials
    workflow.Trials = SceneTrials
    try:
        cli.main()
    finally:
        workflow.Trials = prior


if __name__ == "__main__":
    main()
