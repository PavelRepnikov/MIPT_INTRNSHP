# Correction to the estimated historical population

**18 December 2026 UTC, before the second experiment's registration, resets, or calls.** The [plan](PLAN.md) requires at least one recorded native insertion for a distinct exact program. The exploratory estimate of 31 such programs in the original study was one too low. This note corrects the count and keeps the original eligibility rule. The separate fixed case is running with its outcomes still sealed. This correction uses only the older tables at `f2e247deee69`.

The first exploratory count kept the last status for each pair of source and seed. In [the original search trials](../../studies/report/results/diagnostics/search_trials.csv), job `PegInsertionSide-v1/202703/unrestricted`, slot 8 inserted on scene 2095632500. Slot 9 repeated the same program and was marked `unattempted`. That later row displaced the insertion. The exact policy digest begins `0289d0252dc3`. The [source inventory](../../../engineering/guard/catalogue.json) links the win to data row 2303. The bytes for slot 8 hash to the recorded identifier.

The [census reader](../../../engineering/guard/census.py) now records the first **success** for a program and layout regardless of later unattempted copies. An independent pass across the tables found 135 combinations of a miss and an unattempted slot, one combination of an insertion and an unattempted slot and eight combinations of a policy error and an unattempted slot. No two executed outcomes disagreed.

| Historical source | Distinct proposed digests | With a nonduplicate slot | With a recorded win | Reserved for the fixed case | To screen |
|---|---:|---:|---:|---:|---:|
| Original study | 644 | 627 | 32 | 0 | 32 |
| Wrist pilot | 643 | 641 | 59 | 0 | 59 |
| Allocation replication | 681 | 680 | 23 | 0 | 23 |
| Failure experiment | 617 | 617 | 11 | 2 | 9 |
| Total | 2,585 | 2,565 | 125 | 2 | 123 |

The two successful sources for draft 170 remain excluded. There are **123 screening candidates from 48 families** with 52 distinct nominated winning starts. Since the pilot's listed tables omit some originals, the census is limited to the specified evidence. A program's opportunity to record an insertion depends on its history. The data do not estimate the chance that an arbitrary generated program will succeed.

The [compressed source archive](../../../engineering/guard/parents.json.xz) contains all 123 original programs as text. The study checks their exact SHA-256 values against the historical records. The counts, the source list and this note are bound into the second registration. No program was added by judgment.
