# Do the recommended edits help a local search?

## Question

The [timing audit](ENTRY.md) found that the same five layouts repeatedly suggested a grip change. Acting on that suggestion could still fail. In a bounded numerical search starting from an existing peg controller, does selecting the editable function by geometry improve native insertion success over choosing the first failed phase? Does it improve on randomly revisiting the grasp?

This development experiment tests selection **inside a deliberately small family of programs**. The parent and the search space were designed after observing previous results. It cannot establish that a language model would invent the controller, that this rule helps arbitrary generated code or that the proposed test-set hypotheses hold.

## Two starting points

Start from the verified fixed-grip program in slot 5 of [the grip experiment](HOUSING.md). It already measures the attachment with its wrist before placement. Keep its sensor interfaces, approach, grip height, twelve-command ramp and task horizon. Let `h` be the RGB-D estimate of peg half length. The two starting points are equally weighted.

| Start | Grip behind center | Stop short of the near face | Rationale |
|---|---:|---:|---|
| Forward | 0.30 h | 0 | Exact fixed slot 5. Entry checks on the search layouts already recommended a grip change. |
| Short | 0.70 h | 0.30 h | Give the camera more space and stop early. This control is intended to favor a placement change. |

The short controller's first diagnosis and success are unknown. Retain all outcomes even if the control does not behave as intended. No search starts with the 66 mm rule that worked in the earlier experiment.

## Local mutations

Use the existing ranking, archive with five distinct action histories, seeded rank-weighted parent selection, first failure counts, strict majority threshold and enforced function boundaries. After initialization every proposal changes exactly one numeric setting in the selected function. All conditions have the same choices.

| Function | Parameter | Values |
|---|---|---|
| `perceive` | Last initial hold tick | 1 through 9 |
| `grasp` | Rear offset divided by h | 0.20, 0.30, 0.40, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75 |
| `transport` | Last settling tick | 16 through 24 |
| `place` | Final shortfall divided by h | −0.15, −0.10, −0.05, 0, 0.05, 0.10, 0.15, 0.20, 0.30 |

A negative shortfall aims deeper. Both starts use initial hold tick 1 and settling tick 20. Shuffle the permitted parameter values deterministically by search seed, slot and phase. Use the first resulting program whose parameter tuple has not been proposed within this search. If there is no phase restriction, draw one of the four phases uniformly with a separate seeded draw. Use no prior scores to order values. Charge any invalid attempt. Preserve the full source, ancestry and parameters of each proposal.

## Comparisons

- **B, phase.** Change the earliest repeatedly failed function.
- **C, clearance.** On a placement decision, redirect to grasp only if the pre-placement camera check qualifies.
- **D, random.** On a placement decision, use an independent coin with probability 0.5 of switching to grasp. In the previous diagnostic 8 of 16 eligible programs were flagged. The coin is a sensitivity check on this family. Its rate does not estimate a population of independent language model searches.

Every method measures the same sensor evidence, receives the same initial program within a start, and uses the same sampling procedure for the same edit. A change to the chosen phase can lead to different descendants and later edit choices.

## Budget and analysis

Use search seeds 801–805 and the same eight search layouts as the timing audit. This asks what acting on an observed opportunity accomplishes. Score the best search-ranked program at slots 1, 3 and 6 on development layouts 36–39. Choose the most successful validation checkpoint, resolving ties by the earliest checkpoint. Score that selection once on development layouts 44–51. Keep both new scoring panels separate from all feedback and from the three local sweeps. Freeze both designs and code before running either search. No model calls, test episodes or between-run changes.

Each start costs at most 15 searches × (6 × 8 search + 3 × 4 validation + 8 research) = 1,020 episodes. Total budget across the two starts is **2,040 development episodes**.

Report mean native success on the research panel by method and start, including each seed. The primary comparison is C minus B, averaging the two starting points equally within a seed, then the five paired seeds. Also report C minus D, first-edit decisions, realized redirection rates, best-so-far validation curves by charged search evaluations, normalized area, solver calls, time and failure counts. Keep losses and ties visible. Variation across seeds measures only local parent and mutation choices on a fixed set of layouts. The two starts share one ancestor. Neither individual simulator episodes nor the 30 searches are independent replicates of a language model.
