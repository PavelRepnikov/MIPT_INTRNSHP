# Collection and analysis notes

The [registered comparison](PROTOCOL.md) ends at the original 5,400 assessment assignments. These notes describe observations and corrections made after that stage was sealed. The [archive](archive/PLAN.md), [founder rule](allocation/PLAN.md), [screening comparison](screening/PLAN.md), [multiple searches](pooling/PLAN.md) and [replays](replication/PLAN.md) are separate analyses.

## Which records were available?

All 764 model requests returned. The other 436 slots used shared replies. The registered rule charged each proposal, including 200 invalid, 46 failed and four duplicate proposals. An invalid reply and a duplicate receive no simulator calls. A failed program can consume all eight assignments. The search ran 7,968 episodes and produced 950 eligible proposals.

Four duplicates required the [pre-specified recovery for static counts](EXPORT.md). Recovery occurred only in a temporary directory. Each duplicate retained its original rejection, with no simulator executions. The audit found no differing shared executions requiring the duration exception. No primary simulator attempt was lost.

Two methods in repetition 38 had no eligible program. All ten replies in each were cut off at 4,096 generated tokens. Both validation leaders were empty in these searches, leaving 80 validation and 90 assessment positions empty. They cost the same as available choices and earned zero. The other 4,720 validation and 5,310 assessment positions ran. In total 17,998 episodes were recorded against 19,800 assigned positions. No earlier study or replay substituted for missing work.

## Ancestry assertion

After scoring, the first run of the supplementary [ancestry inspector](../../../engineering/wrist/detail.py) stopped because it treated every edit with an immutable anchor as restricted to one function. In the actual [search](../../../src/search/engine.py) an edit can have a reference program and permission to revise any function. The [parser](../../../src/search/program.py) checks a single change only when the permission names a function.

We compared parsed phase syntax with each declared change list. Of the 487 anchored sources with stored program text, 452 had a single-function restriction. All obeyed it. The other 35 were unrestricted. Of those, 24 changed placement and 11 preserved it. All 487 change lists matched the source trees. No unrestricted anchored source belonged to a selected ancestry.

The inspector now requires agreement with the complete list in both cases and enforces the named function when restricted. It keeps an available anchor in the ancestry, assigns authorship to a new source if and only if it changes placement, and labels an unrestricted placement revision as a rewrite. A new complete program without an anchor still starts its own lineage. [Tests](../../../tests/test_wrist_tables.py) cover undeclared edits, violations of a restriction, preservation and replacement of placement, and repairs. This correction was confined to the supplementary inspector. No request, program, simulator trial, selection or registered estimate changed.
