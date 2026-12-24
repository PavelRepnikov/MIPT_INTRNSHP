# Is a stronger program already in the search?

**Exploratory development experiment, 15 December 2026 UTC.** We designed this check after examining the [registered results](../../../PROTOCOL.md) and [leader comparison](../ranking/README.md). The latter tested another way of resolving a tie before validation. Only 32 of 130 decisions differed. One alternative win against three original wins leaves a different question open. Could a search contain valuable programs that neither leader rule recognizes? This experiment uses no new language model requests and no changes to any controller or registered score.

## Sample and question

Take every proposal with status `evaluated` in every phase-only (B) and fresh (E) job on the two primary tasks. Include all 30 repetitions of each task and method, all three founder slots when evaluated, repairs and programs that never entered the elite set. Each of the 120 jobs has between two and ten eligible sources. The 1,000 proposals represent 855 distinct task and source pairs. This targets the autonomous evolution comparison H4. No program can move across searches during selection. Do not select jobs based on their performance.

We predict that widening initial validation improves native success over the two checkpoints at the same **40 validation assignments per search**. A separate, more expensive rule asks whether extra evidence on every proposal would help. A retrospective maximum distinguishes a lack of observed solutions from a missed solution. It uses assessment outcomes and cannot be deployed.

## Fixed development panels

Use the [panel generator](../../../../studies/report/race_plan.py) with seed 2026121504. Draw 40 new reset IDs per task, excluding 0–127, the benchmark splits and every registered panel. Split each into halves X and Y. Both kit halves have one board for each shape in a random order. All 40 boards differ. To preserve boards for a future independent study, use existing development board identities with fresh resets, except for one additional shape 16 board. That shape occurs only once among the development boards. No board overlaps the main study. These are exploratory layouts. Reusing board identities limits claims about entirely new geometry.

Use X to select and Y to assess. Then reverse the roles. Every individual decision must depend only on its search history and the native successes of the allocated programs on the screening half. Do not use any of the original validation or test scores, their chosen slot, privileged milestones, other jobs' scores or shape identities. Use the same order within each half for every job. The folds share searches and are dependent.

## Four choices from exactly the same proposals

* **Two checkpoints.** Reconstruct the public search leaders at slots 5 and 10. Assign 20 layouts to each. Choose more native wins with ties going to the later leader. If both slots name one source, charge both allocations and reuse its outcomes. This evaluates the original selection procedure on a new panel. It can select a different program from the original study.
* **Race.** For `K` evaluated programs, assign the first four layouts to each. Advance the best two to another `20 − 2K` layouts each, in panel order. Select by the two finalists' combined native wins, including the first four. This costs `4K + 2(20 − 2K) = 40`. With ten programs, no further screening is possible. With two, both receive twenty layouts.
* **All.** Test each program on all 20 screening layouts. Select the program with the most native wins. The cost is `20K`.
* **Maximum.** Identify the program with most successes on the **assessment** half. Use it only to describe observed headroom. It is an optimistic, noisy upper bound for a single program on those particular layouts. Never take the best outcome separately on each layout.

For ties in Race, All and Maximum prefer the later checkpoint leader, then the earlier one. Next use the existing public [archive order](../../../../src/search/population.py) with arrivals on peg. Include any remaining equivalent behaviors in slot order. No new signal enters the controller. Log the screening allocations and the selected slot for every decision. The implementation separates access to the screening outcomes from scoring.

## Collection and analysis

The [collection code](../../../../studies/report/race_eval.py) assigns one execution per distinct task, source and reset. Group by task and shuffle source order within each task. Use the original worker isolation, eight simultaneous scenes of the same program, matched public resets, simulator settings, native reward and time limits. All 34,200 assignments belong to a separate development ledger. No model calls, selection changes to the main study or replacements for losses are allowed. Score any interrupted assignment as a failure, report it and keep all other assignments. Reconstruct the plan and all choices from the journals. Keep physical cost separate from simulated allocation budgets.

Average the two assessment rates per job. Compare Race minus Two, All minus Two and Maximum minus Two in percentage points within repetitions. Report both tasks separately by method. The primary development estimate averages both methods and tasks equally before averaging the 30 repetition differences. Show nominal paired intervals, win/tie/loss counts and leave-one-out ranges using the [same estimator](../../../../studies/report/rank_eval.py) and bounded constant-sample convention. The maximum is strictly descriptive. Retain every tie, unchanged decision and zero. Show differing choices and assessment gains and losses. Report how many archives have any successful program across all 40 layouts and how many have a single program solving at least eight of them, a descriptive 20% marker. Break down the best observed scores by method. A maximum over candidates benefits from more draws and is subject to selection bias.

This is a fixed-archive study. It isolates how the harness spends the validation budget and quantifies the remaining gap to its pool of sampled programs. It does not measure the effect of using wider evaluations during evolution. It offers no independent confirmation of the original hypotheses. Any future comparison of search procedures needs new independently generated programs and a reserved evaluation panel.
