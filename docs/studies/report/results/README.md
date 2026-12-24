# Registered results and original evidence

> [Current setup](../../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Protocol](../../../PROTOCOL.md) · [Study lock](../../../../studies/study/registration.json) · [Selection receipt](../../../../studies/study/selection.json) · [Deviations](../../study/DEVIATIONS.md) · [Reproduction](../REPRODUCTION.md)

The [registered summary](registered/summary.json) retains all 325 assigned searches and every contrast. The [proposals](registered/proposals.csv) include unsuccessful, interrupted and repeated proposals. The [checkpoints](registered/curves.csv) identify each leader. The [panel table](registered/panels.csv) includes every validation and test assignment. The [search-level table](registered/searches.csv) records the program selected per job and its score.

| Stage and archive index | Assigned | Recorded | Interrupted | Unattempted | Native wins | Parts |
|---|---:|---:|---:|---:|---:|---:|
| [Search](../../../../studies/report/results/evidence/search.json) | 26,000 | 22,253 | 14 | 3,733 | 272 | 13 |
| [Validation](../../../../studies/report/results/evidence/validation.json) | 13,000 | 12,992 | 8 | 0 | 248 | 8 |
| [Test](../../../../studies/report/results/evidence/test.json) | 32,500 | 32,490 | 10 | 0 | 531 | 20 |

The totals distinguish complete execution records from budget. A proposal failure can leave assignments unused. An attempted but missing execution receives zero. In a partially returned parallel search batch only the prefix through the first missing record affects the study. Results returned after that interruption are archived for auditing. The [collection procedure](../../../src/collection/README.md) and [incident history](../../study/DEVIATIONS.md) document the runtime amendment and every loss.

All 41 parts are ordinary tar.xz files. The [bundle verifier](../../../../studies/report/bundle.py) checks their hashes and member paths. The original model responses and generated programs are untrusted data. Review them as text. Use the project's isolated evaluator for executing generated programs.

```bash
uv run --locked python -m report.check_main report/results/registered
uv run --locked python -m report.bundle verify report/results/evidence
```

Restoration uses a new directory. In a fresh full checkout with the dependencies installed, these commands verify the decisions offline.

```bash
uv run --locked python -m report.bundle restore report/results/evidence runs/autonomous-v1
uv run --locked python -m collection.amendment audit
uv run --locked python -m collection.verify
```

These are the definitive scored observations. Replays, post hoc diagnostics and supplementary development comparisons cannot change them.
