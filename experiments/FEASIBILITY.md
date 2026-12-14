# Step 7 · Can autonomous searches supply parents for paired edits?

[Per-search counts](results/discovery/searches.csv) · [Offline analysis](../report/discovery.py) · [Sampling and stopping](FEASIBILITY_PLAN.md)

The [sampling plan](FEASIBILITY_PLAN.md) defines an opportunity as a fresh mutation where the phase-only rule B selects `place`. A flagged opportunity is one for which geometry-aware rule C would choose `grasp` instead. B controls the experiments. C is observed on the same evidence. A failed trial with a vote is only one part of a decision.

## First pilot

**No eligible parents in 17 fresh mutation decisions.** None of the three independent searches supplied a parent for Step 8. The flag fraction and cost per eligible parent are undefined. In particular, assigning the random baseline a probability of zero would be unjustified.

At commit `b9a7b6c`, `deepseek-flash` generated six new founders and 24 further proposals in [peg-entry](configs/peg-entry.json). Each search had ten slots. Eight rejected responses cost 64 assignments. All 176 executed search episodes failed. Checkpoints 5 and 10 scored zero on validation and the first checkpoint won every tie. The three selected programs, slots 1, 3 and 5 respectively, scored **0/12** on the research layouts.

| Search seed | Executed / assigned search trials | Lifted | Called `place` | Reached target region | Fresh decisions | Eligible | Flagged | IK calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 701 | 64/80 | 59 | 48 | 12 | 6 | 0 | 0 | 102 |
| 702 | 48/80 | 6 | 32 | 0 | 5 | 0 | 0 | 0 |
| 703 | 64/80 | 9 | 32 | 0 | 6 | 0 | 0 | 0 |
| Total | 176/240 | 74 | 112 | 12 | 17 | 0 | 0 | 102 |

Lift is a private evaluator diagnostic. Calls come from the driver. Target arrival comes from the independent sensor observer. None of these counts can substitute for successes. The 17 fresh decisions requested one perception, eleven grasp and five transport edits. The other seven non-founder requests were retries and retain their original permission.

### What prevented branching

- The first founder of search 701 computed an object-to-tool transform using the reset peg and the already raised hand. The closest recorded tip positions were 108–117 mm too high across the eight search layouts. Its high carry score kept it in the archive. A later proposal in the same search could also carry the peg to all eight layouts, so the carry score alone gave little information about aiming.
- In search 701, slots 7 and 8 each reached the target region on six layouts and failed earlier at transport on two. The earlier repeated failure takes priority. Each also had three votes in six placement failures, short of a strict majority. Across the 12 trials, six checks recommended a change, four were inconclusive for inverse kinematics, one lacked a view and one fell outside the approach region. No controller qualified even before parent selection.
- Eight rejected replies comprised three single-function replies when all four were required, three edits that also changed a locked phase and two unchanged proposals. These include retries. The executable proposals in 702 and 703 rarely lifted the peg.

### Cost and verification

The first pilot used 30 requests, 128,697 input tokens and 50,641 output tokens in 393.8 s of active time. The observer used 10.3 s and 102 IK calls. A journal audit counted 212 executed episodes out of 276 assigned, including 24 validation and 12 research episodes, 21,200 actions and 21,412 state hashes. The [archive](results/discovery/peg-entry.tar.xz) retains every proposal and the reset frames. The small [D2 probe](../benchmarks/ASSEMBLY.md#autonomous-integration-trial) was a separate integration test.

```bash
uv run --locked python -m report.evidence verify experiments/results/discovery/peg-entry.tar.xz --extract runs/check-entry
uv run --locked python -m experiments parents runs/check-entry
uv run --locked python -m experiments report runs/check-entry
```

The last command regenerates the per-decision, run, checkpoint and episode CSVs. The [journal instructions](../report/README.md#autonomous-discovery-journals) explain how to repeat the search without paying for the same replies.

## Second pilot plan

The first pilot identified a cost of requiring the model to copy locked phases. In [peg-patch](configs/peg-patch.json) change only the response format for restricted edits. Request a single function, assemble it with the original parent, then [validate the whole program](../search/program.py). The semantic edit must change exactly the permitted phase. The system preserves the locked code byte for byte. The same format applies to both paired branches if this version qualifies.

Use new independent seeds 710, 711 and 712. The six founder requests are identical in content and order to those in the first pilot, with fresh responses. Use the same three panels, eligibility test, voting thresholds, selection, costs and stopping rule. Reserve at most 30 requests, 122,880 output tokens and 276 assigned episodes. Compare rejected replies, fresh mutations and eligible groups descriptively. A change in the realized founder programs can also affect the outcome. Keep the two sets of decisions separate. The [original gate](FEASIBILITY_PLAN.md#analysis-fixed-before-sampling) still applies.

### Second pilot result

At `16858de` all **23/23 restricted replies** passed, compared with 16/24 in the first pilot. One founder added a forbidden top-level statement and needed an unrestricted repair. The six founder requests matched the earlier pilot, with six different responses. There were 23 fresh decisions, including five perception, sixteen grasp and two transport edits. **None was eligible.** The flag probability and cost per eligible parent again remain undefined.

| Search seed | Executed / assigned search trials | Lifted | Called `place` | Reached target region | Fresh decisions | Eligible | Flagged | IK calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 710 | 80/80 | 42 | 72 | 3 | 8 | 0 | 0 | 0 |
| 711 | 72/80 | 30 | 72 | 0 | 7 | 0 | 0 | 0 |
| 712 | 80/80 | 7 | 80 | 0 | 8 | 0 | 0 | 0 |
| Total | 232/240 | 79 | 224 | 3 | 23 | 0 | 0 | 0 |

Two placement failures lacked an entry view and one fell outside the approach region. No stable entry check produced a vote. All 232 search trials, 24 validation trials and 12 research trials failed. Slot 5 won for 710 and 711, and slot 3 for 712. The earlier checkpoint won every tie.

The [verified journal](results/discovery/peg-patch.tar.xz) records 268 executed episodes out of 276 assigned, 26,800 actions, 126,176 input tokens and 27,590 output tokens for 30 requests in 430.4 s. The observer used 10.7 s. The smaller format generated fewer tokens while more proposals reached simulation. Differences in physical outcomes cannot be attributed to the format alone.

## Third pilot plan

The first two pilots exposed a repeated inconsistency between object and hand observations. In search 710, slot 7 initialized a grasp transform using the raised tool and the original table estimate. Later wrist refits relied on a prediction from that same transform. Search 711, slot 5 also paired a lifted tool with the table estimate. Changing only which function the model returns cannot prevent this mistake.

The [third pilot](configs/peg-frames.json) changes the prompt to ask the model to check the observation times, transform direction, jaw symmetry, rotation budget and difference between the tip and center. It asks for an explanation of the attachment in a code comment. It supplies no motion plan, numerical grip offsets, action timing or example program.

Use seeds 719, 720 and 721 with fresh model replies. The version is `peg-frames-v3`. Keep the same founder rotation, single-function edits, ten slots per search, sensor helpers, search panels, ranking, eligibility and voting thresholds. The cap remains 30 requests, 122,880 output tokens and 276 assigned episodes. Check physical progress and the first eligible parent in each search under the [same gate](FEASIBILITY_PLAN.md#analysis-fixed-before-sampling). Analyze this version separately.
