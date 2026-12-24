# Can a controller use code from a different task?

[Previous search](README.md) · [Structural comparison](TRANSFER_CHECK.md) · [Руководство](LAB_RU.md)

This protocol is for **new experiments**. It follows the 60-call pilot. The pilot provided a peer program as text. It never offered the linking mechanism below. None of its scores or programs have changed.

## Intervention

In `--mode compare-library` both branches receive the same peer menu, a rotating source, and the same request to compare a locally chosen design at `V=0` with an adaptation at `V=1`. They share the initial calls. Their own histories develop separately. The `contrast` branch can rewrite or copy the example. The `library` branch can also ask to include named helper definitions verbatim. It may decline. `--mode library` uses the latter branch alone. Historical sources, when requested, must pass the same training-only and other-task rules as the existing archive.

DeepSeek selects the source, functions, call sites, arguments and all control flow. It can use this optional header after its ordinary proposal comments.

```python
# TRANSFER: source-ID | what changed in V=1
# USE: source-ID | function_a,function_b
```

Only the complete peer source actually in that request is eligible. A report, source from a prior request or a program on the current task cannot supply a function. Do not link the donor's `act`, module assignments or arbitrary code. Allow top-level functions with simple signatures and literal defaults, including their transitive helper dependencies. Preserve their original names, order and definition text. They run in the receiving program's environment, with its `mem`, `V`, `trace` and robot calibration. The combined source must pass the usual Python checks and the same 24 KiB limit. Invalid directives and name collisions consume a proposal. Search records retain the unmodified model reply and the program actually evaluated.

## Evidence of use

For **both** branches, identify exact eligible definitions shared with the full peer program. This includes manually copied definitions. Flag any whose exact text was already present in an earlier response along this branch. Identical short functions can arise independently.

When an accepted family shares such definitions, replay each version once on the same training example. Use the existing sample rule, preferring a disagreement in success, then the first start with any nonfaulting version, then the first start. An instrumented copy in a separate sandbox marks **function entry** on each action. Only saved commands control the simulator. Keep the marks only if every command matches and the complete bounded stream is valid. Missing or divergent telemetry cannot count as absence of calls. Report how many steps included an entry, and the first and last such step. This sample measures behavior on that start only.

Distinguish a citation, a link request, an included function, an observed call, an action change and a gain in success. For a strict link observation require a correctly attributed paired proposal, a requested helper new to the branch called in `V=1`, no requested helper called in `V=0`, both recordings verified and a first command change at or after the observed entry on a step reached by both. A different duration alone is insufficient. Report the first changed command using the existing tolerance of `0.00001`. A call followed by a change does not establish that the call caused it. The model can also change other code.

Validation outcomes are added to the report after generation. Neither a link nor any diagnostic is rewarded by selection. Compare the selected programs on paired unseen starts. Report input and output tokens, observations and charged slots. The library description may increase prompt length. A different program can win validation even when a borrowed function worked in training. Failure to link a helper does not exclude other forms of transfer.
