# Checks on what the agent discovered

These are secondary diagnostics. We wrote this plan after reading the two independent initial peg replies and before the first physical training episode. One reply included an import and was rejected. The second mentioned a wrist measurement and varied both pickup position and the final movement. None of the following measurements go into a prompt, a controller, or a program selection. The [original pilot protocol](PROTOCOL.md) remains fixed.

## Did the agent run its proposed experiments?

For each accepted family, measure when each alternative first produces a different command or runs for a different length than the main version. Take the first of six training layouts where versions had different native success. If none differ, use the first layout on which at least one version ran without a fault. Otherwise take the first layout. Replay all available versions on that one layout. These are illustrative cases enriched for differences.

Verify the original state and action stream using the simulator. In parallel, instrument a separate isolated worker to observe calls to six public geometry estimators. Report which steps called each estimator and whether its last call on that step returned a value. Include a reading only when this copy reproduces the complete executed command sequence. The instrumentation only covers the documented robot helpers. Code may read camera pixels directly. Repeated calls establish that measurements were requested. They cannot establish whether a controller used the results correctly.

## Did the model's experimental choices help?

For each family that uses all three versions, select the version with most training wins, then fewest execution faults and then lowest index. Compare that fixed choice to V=0 on the 16 validation layouts the model never saw. Count the number of switches, gains and losses. Results are descriptive because programs share layouts and earlier code. The comparison uses already scheduled episodes. No further learning follows this analysis.

## Can we trace the origin of a strategy?

Record explicit experiment IDs in the transfer comments. Check each attribution against the peer programs and reports actually supplied. For each post-fork attempt also compare the source to the rotating example. For a local attempt use the example the transfer arm received at the same turn. Look for an identical sequence of at least four nonblank, noncomment lines, stripped of surrounding whitespace and containing at least 100 characters in total. Require the sequence to be absent in all earlier attempts on that task along the same branch. Report the longest qualifying example per source by line count, then character count. This deliberately conservative test detects literal reuse. A common mathematical routine can arise independently. Adaptation can happen without any shared text. Inspect an attributed example in context when available.

## How large is the remaining peg gap?

After the pilot test is closed, score the [unchanged engineering reference](../../engineering/joint/grip/README.md) once on the same 128 held-out peg starts. The original controller identity is `538e93ca3953388e4e6b5c2f1317f450f76c6c0c00e07c20f40b7e5f1410c5ee` after the `candidate:` prefix. Require a match to the original validated bytes before evaluating it. The original score of 1,982/2,048 stays attached to its own panel. The 128 additional assignments use no DeepSeek requests and give no controller access to any other controller's actions. Count them separately from the discovery budget. The reference had far more engineering and optimization effort. This comparison measures a performance gap only.
