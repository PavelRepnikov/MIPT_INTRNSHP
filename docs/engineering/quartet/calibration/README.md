# Can a narrow interval miss a rare discovery?

> [Current setup](../../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

**Historical simulation, 17 December 2026 UTC.** This uses only the [earlier 40 searches per branch](../../wrist/deployment/METHOD.md). It was run during generation, before opening new outcomes. It does not estimate the effect in the new experiment. Its purpose is to check the nominal Student interval in a setting where we know the answer.

**A narrow interval was sometimes a warning sign.** For the matched comparison, 41,716 of 49,999 available intervals covered the true historical mean for their particular panel, or **83.43%**. Most misses were too low. In 9,263 trials the half-width was at most one percentage point (pp), meeting the [new precision goal](../PROTOCOL.md). Only 1,594 of these intervals covered the target, or **17.21%**. Selecting intervals by observed width changes the population of experiments. The 17.21% figure describes only this subset.

## Known population, varying sample

Enumerate all 91,390 distinct groups of four in the earlier pilot, retaining both branches of each search. For each of the 128 transfer layouts, calculate the exact weighted difference after validation selection, including top ties. The [historical calculator](../../../../engineering/wrist/plan_search.py) gives the population moments exactly.

Run 50,000 simulations per scenario using NumPy's default generator with seed 2026121704. In each simulation draw 12 groups independently with replacement. Draw 86 shared layouts with replacement. This samples rows and columns as in the [original precision calculation](../../wrist/planning/README.md). Historical searches and layouts may recur. The new experiment generates entirely new programs and uses disjoint groups.

For each simulated panel the **target** is the mean over the entire population of groups on those same 86 sampled layouts. Calculate the two-sided Student interval from the 12 sampled group means. Exclude constant samples from the denominator for coverage because the protocol treats their interval as unavailable. The column labeled narrow counts experiments with an available half-width at most 1 pp out of all 50,000. Sampling error alone is at most 0.23 pp in standard error for an unconditional percentage at this simulation size.

| Reference and pool | Historical mean (pp) | Analytic SD | Simulated SD | Available | Coverage | Narrow |
|---|---:|---:|---:|---:|---:|---:|
| Same count, all 40 | +1.57 | 1.053 | 1.055 | 49,999 | 83.43% | 18.53% |
| Same count, omitting 17 and 38 | +0.25 | 0.296 | 0.295 | 49,999 | 91.00% | 95.35% |
| Fresh, all 40 | +2.53 | 2.340 | 2.343 | 49,968 | 71.49% | 20.95% |
| Fresh, omitting 17 and 38 | +0.02 | 0.510 | 0.511 | 49,958 | 91.93% | 69.19% |

## Why an interval can look reassuring

In the full historical pool, the rule puts more deployment probability on either W from repetition 17 or E from repetition 38 than the matched reference in 15,475 of the 91,390 possible groups. These were the two [previously identified discoveries](../../wrist/planning/README.md). We checked exposure to these programs after observing the simulation's low coverage. The exposure check left every draw intact.

Of the 49,999 samples with defined intervals, 44,569 included at least one group giving extra weight to either program. Coverage there was 41,438 / 44,569 (92.97%). Among the remaining 5,430 samples, only 278 intervals covered the target (5.12%). A draw can lack important contributors and exhibit little variation at the same time. Resampling the observed groups alone cannot introduce the programs missed by that draw.

This calibration cannot supply a correction factor. Its empirical population is small, contains unusual successes and keeps every original validation choice fixed. Treat the declared intervals as nominal, inspect the group contributions and omissions, and keep the conservative bound visible. Do not equate achieving the width goal with establishing a benefit or ruling one out.

[Simulation source](../../../../engineering/quartet/calibrate.py) · [Raw counts](../../../../engineering/quartet/calibration/summary.json) · [Checks against one-sample t tests](../../../../tests/test_quartet_calibration.py)

```sh
uv run --locked --offline python -m quartet.calibrate
```
