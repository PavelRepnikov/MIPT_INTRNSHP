# What the wrist image adds at placement

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Measurement plan](PEG_SIGNAL.md) · [Per-layout errors](../../../studies/report/results/peg-signal/layouts.csv) · [Parent programs](../../../studies/report/results/peg-signal/parents.csv) · [Raw vectors](../../../studies/report/results/peg-signal/samples.json) · [Summary](../../../studies/report/results/peg-signal/summary.json)

**The camera can give the coding agent useful evidence even when the grip check abstains.** In 259 measurable parent and layout pairs, fitting the held peg in the wrist image reduced the median tip error relative to the opening from 6.47 mm to 1.52 mm. The measurement improved on the rigid pickup prediction in 223 pairs and worsened it in 36. It was within 3 mm in 253 pairs. The pickup prediction was within 3 mm in 80.

![Error distributions and the two median errors on each of the eight search layouts. The wrist estimate had lower median error on all eight.](peg-signal.png)

The plot covers the 259 pairs with both readings. The left panel gives the fraction whose error is at or below each horizontal value, using a log scale. The right panel follows the registered search order, with the number of measurable parents out of 48 at the right. Three millimeters is the nominal clearance on one side of the aligned peg. The native success test uses a different condition. No new motion or credit resulted from this check.

## When can the agent see a discrepancy?

The post hoc [replay](../../../studies/report/peg_signal.py) used every parent of a phase-only peg placement request. It reconstructed the view just before the first placement command on the eight **search layouts**. All 384 recordings reproduced the original state hashes, milestones, public diagnosis and task outcome. All reached a placement command. The public observer lacked enough evidence of retained transport in 53, the camera fit failed in 53, and the observer had no active grasp in 19.

The pickup prediction uses the relation between the peg and hand estimated at closure, carried forward by joint kinematics. The wrist fit uses the predicted pose to locate the object in the image. Both calculations use the same measured opening. The simulator supplies the reference only after the public estimates are complete. Each error below is the Euclidean distance between estimated and true lateral and vertical offsets of the leading tip from the opening.

| Original diagnosis | Pairs measured / total | Pickup median, mm | Wrist median, mm | Improved | Worsened | Wrist within 3 mm |
|---|---:|---:|---:|---:|---:|---:|
| Stable entry | 154 / 154 | 4.54 | 1.58 | 130 | 24 | 148 |
| Outside approach region | 84 / 84 | 7.73 | 1.43 | 74 | 10 | 84 |
| Other | 21 / 146 | 11.07 | 1.32 | 19 | 2 | 21 |
| **All** | **259 / 384** | **6.47** | **1.52** | **223** | **36** | **253** |

The median paired error decrease was 4.60 mm. Comparing the estimated tip directly to its physical 3D position, independently of opening localization, gave medians of 7.64 mm and 0.57 mm. In this world-coordinate check 248 fits helped and 11 hurt.

On 182 pairs, the two public estimates disagreed by at least 3 mm in the opening plane. The wrist estimate was more accurate in 178 of those and less accurate in four. On the other 77, it helped in 45. The discrepancy was available on at least two layouts for 46 of 48 parents, accounting for 103 of 110 placement requests and 19 of the 20 searches that requested placement edits. At least two large discrepancies occurred for 40 parents, 88 requests and 16 searches.

## How much repetition is in the evidence?

Different placement revisions can reuse identical pickups. As an additional sensitivity check, we counted each distinct layout, action prefix and physical state sequence once. This left 122 measurable histories. On those histories the wrist fit was more accurate in 103. The two median errors were 5.61 and 1.51 mm. Of 83 histories with a discrepancy of at least 3 mm, 81 improved. All four regressions in the larger-discrepancy group came from two histories on the same layout. Even distinct histories share layouts, founders and search decisions.

<details>
<summary>Recompute the sensitivity after restoring the main journal</summary>

```bash
uv run --locked python - <<'PY'
from collections import defaultdict
from pathlib import Path
from statistics import median
import csv
from search import logs
from study import register
inputs = defaultdict(list)
with Path("report/results/peg-signal/layouts.csv").open() as source:
    for row in csv.DictReader(source):
        if row["reason"] != "measured":
            continue
        slot = logs.folder(register.ROOT / "search" / row["job"], int(row["anchor"]))
        run = logs.read(slot / (row["scene"] + ".json"))
        assert logs.digest(run) == row["record"]
        ep, t = run["episode"], int(row["entry"])
        key = logs.digest([ep["seed"], ep["actions"][:t], ep["state_hashes"][:t+1]])
        inputs[key].append(row)
for values in inputs.values():
    assert len({(r["size_mm"], r["rigid_mm"], r["wrist_mm"]) for r in values}) == 1
unique = [v[0] for v in inputs.values()]
for subset in (unique, [r for r in unique if float(r["size_mm"]) >= 3]):
    before = [float(r["rigid_mm"]) for r in subset]
    after = [float(r["wrist_mm"]) for r in subset]
    print(len(subset), sum(b < a for a, b in zip(before, after, strict=True)),
          median(before), median(after), sum(b <= 3 for b in after))
PY
```

</details>

## Implication for the next search

Show the model the signed discrepancy, the time of the reading and the reason when no fit is available. Let it propose the correction itself. The test should compare new searches on how often they preserve a successful pickup and discover a placement change that transfers. A difference between estimates can reflect an inaccurate pickup estimate, movement within the grip or a poor image fit. It is not a direct measurement of slip.

The earlier [intervention on selected programs](refit/RESULTS.md) shows that the return value mattered in a few unusually successful cases. This audit asks whether the image could inform a larger number of edits. It cannot say how the model would change its code or whether any new program would succeed.

Verify and redraw from the repository root. The first command needs the [restored main journal](results/README.md). The second uses the published measurements alone.

```bash
uv run --locked python -m report.peg_signal report/results/peg-signal --verify
uv run --locked python -m report.peg_figure runs/signal.png
```
