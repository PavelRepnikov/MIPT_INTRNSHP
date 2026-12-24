# ToolHang has two separate gaps before assembly

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Measurement plan](TOOL_LIFTS.md) · [Per stream](results/tool-lifts/streams.csv) · [Per assignment](../../../studies/report/results/tool-lifts/assignments.csv) · [Summary](../../../studies/report/results/tool-lifts/summary.json) · [Tick samples](../../../studies/report/results/tool-lifts/samples.json.xz)

The search produced genuine pickups that the public observer missed. Even the closest lifted frame still needed about 96 mm of motion to reach the stand opening. Improving the observer alone would leave the manipulation problem open.

## How long did the robot hold the frame?

The 177 search episodes with native frame lifts reduce to 57 distinct streams from 12 programs on eight layouts. Replaying all 57 took 440 seconds. Every saved action, physical state digest, milestone, final outcome and public diagnosis agreed. The native lift predicate requires a two-sided grasp and a rise of more than 30 mm. It can turn off again within a trial.

| Measurement | Distinct streams | Search records |
|---|---:|---:|
| At least one lift | 57 | 177 |
| Lift for six consecutive ticks | 55 | 175 |
| Lift for 20 consecutive ticks (1 s) | 55 | 175 |
| Tip within 70 mm of the opening while lifted | 0 | 0 |
| Public approach | 56 | 176 |
| Public grip estimate and at least one visual check while lifted | 32 | 100 |
| Public lift confirmation | 0 | 0 |

The median longest hold lasted 40 ticks (2 s). The median of the closest tip-to-rim distances during lifted ticks was 158.3 mm across distinct streams. The minimum was 95.9 mm. These distances use the center of the four physical wall tops, accounting for the 45 mm lateral offset from the stand site. The 70 mm diagnostic region is much larger than the tolerances of actual assembly.

## Which signal was missing?

The [observer](../../../src/search/repair/tracking.py) first needs six steady ticks of finger closure near the measured frame. It predicts the pose of the frame from the hand and then [checks the grip and both bars](../../../src/search/repair/tools.py) in the camera images. On 25 streams it never reached a check. On 32 it reached at least one check during a lift. All 240 such checks failed to confirm a lift. In 31 of those 32 streams the median error of the predicted tip during the checks was within 5 mm. The median of stream medians was 1.90 mm, with one large error of 63.43 mm. Small tip error alone cannot establish the rotation of the crossbar. The strict check protects against a different kind of error than simply missing a pickup.

A separate loss of information happened earlier. The [rim estimate](../../../src/evaluator/vision/tools.py) was available and within 0.21 mm at reset in all 57 streams. The stored target disappeared in 50 when the observer refreshed the pickup geometry at command 10. Only seven views yielded a rim at that tick, three at 20, 51 at 30 and all 57 at 40. Every returned fit at those five probes was within 1 mm. Freshness of a pickup estimate and confidence in the stand location should be tracked separately. A cached location needs rechecking if contact could have shifted the stand.

The sample was selected for native lifts. It cannot reveal how often an unverified grip or a partial image match would give credit to an empty gripper. Neither a lift nor an accurate stand estimate demonstrates assembly. These diagnostics used simulator positions only to score fixed trajectories. They gave the coding agent no additional information.

## Reproduce the counts

After [restoring the search journal](results/README.md), check the replay summaries offline. The short script also reconstructs the extra probe counts from the compressed rows.

```bash
uv run --locked python -m report.tool_lifts report/results/tool-lifts --verify
uv run --locked python - <<'PY'
import json, lzma
from pathlib import Path
root = Path("report/results/tool-lifts")
columns = json.loads((root / "summary.json").read_text())["fields"]
with lzma.open(root / "samples.json.xz", "rt") as source:
    data = json.load(source)
for tick in (0, 10, 20, 30, 40):
    values = [v["samples"][tick][columns.index("rim_error_mm")] for v in data.values()]
    fits = [e for e in values if e is not None]
    print(tick, len(fits), max(fits))
PY
```
