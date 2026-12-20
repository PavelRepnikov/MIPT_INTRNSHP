# What changes when one pickup setting returns to its original value?

We registered this diagnostic during the [pickup search](../PLAN.md), after seeing a few training results. One early edit kept the original grip distance and improved on the matched screen. Its pinch height, lift height and duration changed together. We have yet to choose the pickup programs or evaluate them on the new 2,048 layouts.

## Fixed question and sample

Use the learned two-test program regardless of which program wins validation. It is the only one that explicitly checks both measurements. Use **every** test layout where the rule calls an edited pickup. Determine this from the first camera measurement, before observing the outcome of the trial. Use first-match order even if both measurements exceed their cutoffs or the two branches call the same edit. Report the two branches separately as well as together.

Wait for the registered pickup test to finish and its results to be committed. Copy the original start frames and require matching physical and image fingerprints. Reuse the two-test program's recorded performance on these layouts. No new choices, training, model requests or replacements for the selected controller follow from this check.

## Four paired comparisons

Apply one change at a time to both branches. Keep the tests, their order, all other pickup settings, camera code, transport, timing, recovery and 100-command limit fixed. Each row starts again from the complete program.

| Setting restored | Original value |
|---|---:|
| Distance behind center | 58 mm |
| Pinch height relative to center | +0.8 mm |
| Lift height above pinch | 100 mm |
| Commands to request the full lift | 1 |

Run all four assignments per eligible layout, up to 8,192. Randomize program order within a layout with the existing journal and order seed 2026122053. Identical source and layout pairs run once within this check. Count faults as misses. Restart only interrupted attempts. Report interruptions, commands and active time separately.

For each comparison count gains and losses of the complete program over the restored version and show the difference in native completion rates. Use the same 10,000 paired layout resamples as in the main pickup study. The denominator for the overall comparison includes eligible starts where that setting already had its original value. Report how many starts actually change the requested setting. Compare trajectories on the unchanged subset to check reproducibility. A branch without cases has no estimate.

These four comparisons and their branch breakdowns are exploratory. Intervals have no adjustment for multiple tests. A small or zero effect can reflect clipping, interactions or limited coverage. The results apply to the observed settings on the activated layouts and cannot rank the importance of these quantities in general.
