# Coordinate correction to the offline camera check

**15 December 2026 UTC.** Commit `1699c83` specified the [diagnostic](KIT_DIAGNOSIS.md). Its first implementation incorrectly compared a row and column bitmap with an array indexed by increasing table X and Y. In the first pass through the routing frames it reported 60 incorrect masks among 68 returned estimates despite all 68 having the correct center. The original unit test used a symmetric square, which could not distinguish the representations. We reject those mask counts. The worker's original measurements, selected programs, routing outcomes and all study scores are unchanged.

The simulator [builds the socket](../../../src/evaluator/kits.py) by traversing rows toward negative Y and columns toward positive X. The [public vision code](../../../src/evaluator/vision/kits.py) bins increasing X on the first axis and increasing Y on the second. Convert the generated socket to that order by reversing the rows and transposing. Apply the conversion only to evaluator truth. We changed no matching threshold or observation. The [regression test](../../../tests/test_target_check.py) failed with the old code on a rectangular bar. With the correction it checks the actual collision rectangles against the public grid convention for all 20 shapes in all four orientations. The second development panel had not yet run.

This is an implementation correction to a post hoc diagnostic. Recompute the routing breakdown and use the same [code](../../../studies/report/target_check.py) for the later archive panel. The SHA-256 digest below pins the corrected file.

6d46790bc01ab99f0edf958478c33f51325efb6de4a80bea20198e4ff91939d0
