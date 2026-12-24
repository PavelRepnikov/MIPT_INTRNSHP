# Can a coding agent fix missing targets without disturbing working insertions?

**Prospective development study on ManiSkill PegInsertionSide-v1.** At the time of this plan no new layout has been reset, no new model reply has been requested and no guarded controller has been evaluated. The prior [failure experiment](../recovery/RESULTS.md), [fixed case](../recovery/confirmation/README.md) and a scan of historical programs inform this design. Prior results, including assessments, are development data for this question. The new experiments leave every earlier result unchanged.

## Why restrict an edit?

On 2,048 layouts, replacing perception in draft 170 cleared all 296 observed exceptions and added two insertions, but lost one of the original 15. Both gains occurred without a default opening estimate. The loss occurred with both estimates available. There were other changes to the perception function, including grasp initialization. This observation motivates a testable restriction. It does not show that a difference between the estimates caused the loss.

We ask two separate questions.

1. Can an episode-level check protect the original motions and still let the **old fixed change** recover insertions on new layouts? This isolates the implementation and one selected case.
2. On **other programs**, does restricting new autonomous edits to episodes that initially lack a default target improve native success over equally funded edits to perception everywhere? This is the primary comparison of repair methods.

We will freeze the code and inputs of each experiment in Git before its first collection step. We may build the second while the first runs. We will not open either assessment for analysis until both the first assessment and the second experiment's design and registration have been committed. No results of either assessment will inform the other's prompts, admission, selection or sample size.

## What the restriction does

The original four functions were written by DeepSeek. A valid proposal replaces only `perceive(obs, mem, tick, cycle)`. Preserve every byte of the other three functions. On a guarded program the host includes both perception definitions. Before the very first action inside the sandbox it asks the standard public `robot.landmarks(obs, 'peg')` routine for a default opening estimate. If the result or its target is absent, use the new perception function. Otherwise keep the original. Make this decision once and keep it through all retries. Never use a seed, a trial index, a later failure, the accuracy of an estimate, the alternate fit or a simulator pose for routing.

This is an episode-level branch. The model controls the entire perception function on a missing-target episode. It can change initialization and its subsequent behavior on that branch. No person supplies a fallback pose, a waypoint, a new motion, an alternative controller or a corrected model reply. The standard validator checks each candidate as a single-phase replacement. The trusted assembler adds only dispatch. Run the actual assembled programs in the ordinary isolated evaluator, with the original 100-command horizon and the same public observations. Count the cost of the extra perception call. Never select whole episodes retrospectively to simulate routing.

Check the branch on new layouts by comparing **all commands and state hashes plus the terminal outcome** on each paired start. A class or line number can change when source lines move. Report those separately. A difference on an input that should have retained its original behavior is a discrepancy even when both programs succeed. Compare the initial public sensor bytes before making this claim.

## Experiment 1 · One fixed repair

Use the exact original and perception-only programs from the previous [registered case](../../../engineering/recovery/confirmation/registration.json). Construct the third by placing that same perception change behind the guard. Use no new model call. Run all three on the same **8,192** fresh unfiltered starts, in a seeded permutation of the three blocks. This costs 24,576 simulator episodes. We chose four times the previous sample because the earlier panel had only three changes in success. The earlier 64 and 2,048 starts are excluded. Freeze the three program hashes and full seed sequence before resetting any of them.

An observed **skill-preserving recovery** requires all of the following.

* Complete observations, at least one original insertion and one matching original `KeyError` on line 151. Otherwise mark the decision unassessable.
* The guarded program has zero controller faults and keeps every original insertion on its own start with identical motion.
* At least one original controller fault becomes an insertion.
* The guarded run matches the assigned branch on every start. Compare with the unmodified program when the default is present and the unguarded perception change otherwise.

Report both components separately, including the previous, weaker requirement of zero faults and no lost wins. Report how many losses the guard prevented and how many new unguarded wins it blocked. Split results by presence of default and square fits at reset. For the unguarded and guarded programs give nominal 95% Wilson intervals for retention, fault rate and conversion conditional on the fixed programs and observed opportunities. This case has a pass condition and no significance test. Its layout count cannot substitute for a sample of independently generated programs.

## Experiment 2 · New proposals on other programs

### Historical source census

The census is fixed at commit `f2e247deee69d028f40345b85f1d35be5cce67ce`. Use the four existing sources of DeepSeek proposals listed below. Historical opportunity to demonstrate a skill differs substantially across studies and programs. Include a program if it has **at least one recorded native insertion** on any of the following tables. Count distinct exact policy digests once. Earlier trials can identify candidates and furnish one challenge. They never enter either new assessment.

* Original three-task study, peg only. Use registered panels, diagnostic search trials joined to proposal slots, plus the race, portability, ranking and cue trial tables for the same original sources.
* Wrist pilot. Use its trial and validation tables joined to slots, plus deployment, archive and probe trials whose digest occurs among original model programs.
* Allocation replication. Use all search, validation and assessment rows in the episode table.
* Failure experiment. Use all drafts and direct revisions on the diagnostic and assessment tables. Include their exact bytes if encountered again in the 64-start phase table. Exclude new hybrids, transferred functions and the fixed-case replication.

Our exploratory scan found 31, 59, 23 and 11 unique winners respectively. Store their validated source bytes, provenance and digest. Require the total to match. Reserve the entire family of draft 170 for Experiment 1, leaving 122 potential parents. A pre-collection address check corrected the initial count of 123. Both the original and its direct context revision had a win in the 64-start table. A family is a single originating study and search seed, or one original draft slot in the failure experiment. Copies across methods and different revisions of the same draft can be related. Report family sensitivity.

### Challenges and eligibility

Take the first recorded winning start for each remaining program in the listed study and table order, with rows in file order. Reproduce that start with new measurements. Also draw 256 fresh survey resets. Use only initial public camera availability to construct up to four disjoint seven-start panels. Each contains one start with only the default estimate, one with both estimates, three with only the square fit and two with neither, taken in survey order within each stratum. Stop if none fits. Randomize program order and allocate panels in shuffled cycles. Add the program's historical win to its seven starts and shuffle the eight. Challenge panels deliberately oversample missing targets. The new assessments are unfiltered.

Admit a parent only after all eight trials were observed, its nominated insertion was reproduced, and an exception with an allowed class and generated source line occurred on at least one start lacking a default estimate. No assumption that the missing estimate caused the exception. Other failures do not disqualify a parent. Use all eligible parents up to 24 by fixed random priority, without ranking observed strength or looking at a proposal. If none qualify, stop the live comparison and report that fact. Commit the sample, request hashes and realized allocation before any calls.

### Matched autonomous proposals

For each selected parent make four pairs of calls, eight opportunities in total. Each pair starts from the same immutable parent and evidence. Randomize which request goes first in each pair with an independent fair draw. No sibling reply or result enters a prompt. Interleave parents in shuffled rounds. Use the same DeepSeek Flash model, disabled thinking, temperature 0.5, 4,096-token completion limit, 65,536-byte request body limit, peg prompt, eight public outcomes, exception class and line, failing expression and public availability flags. The only prompt difference describes where the proposed perception function will execute.

* **Open** asks for a replacement used on every start.
* **Focused** tells the model it can change perception only on the missing-target branch. Enforce that restriction in the assembled program.

A truncated reply, invalid edit, unchanged syntax, missing reply or oversized request consumes its position. Preserve original bytes and record charges. No retries or human intervention. Each arm gets four chances. The limit is 192 calls, no prompt search. Report actual calls, tokens, simulator executions, actions, time, interruptions and unavailable positions.

### Which program is used?

Run each valid Open candidate on the eight starts both as supplied and behind the guard. Run each valid Focused candidate behind the guard. This yields three independently scored selection rules with four attempts each. For each rule require complete observation, strictly fewer controller faults than the original and retention of **every individual original challenge insertion**. Choose more insertions, then fewer faults, then earlier round. Reuse the parent if no change qualifies. Commit the result before opening any assessment layout.

1. **Open** selects unguarded Open candidates.
2. **Wrapped** selects guarded versions of those exact same replies. It uses no additional model calls.
3. **Focused** selects guarded Focused replies.

Include the **original** and the **post-selection guard** as two references. The latter wraps the particular Open choice after ordinary selection, with no second selection. If Open retained the parent this reference also uses the parent. Thus the post-selection comparison isolates applying the guard to the same code. Wrapped versus post-selection tests the effect of using the guard during selection. Focused versus Wrapped contrasts the two generation instructions under the same restriction. These descriptive comparisons share the same sample.

### Unseen starts and inference

For `n` selected programs use the first `m = min(1536, 8 × floor(48000 / (40 × n)))` of a registered independent list of 1,536 layouts. This assigns five policies to each parent and start, capped at 48,000 positions. Execute each distinct byte sequence once per parent and start, with policy order independently shuffled within parent. All methods use the same layouts. Identical policies share one observed result. No unused positions buy more attempts or starts.

The **primary endpoint** is Focused minus Open native insertion rate in percentage points on all common assessment starts, averaged equally across selected parents. Gains and losses across layouts both count. Report whether the observed effect reaches +0.50 percentage points. For the sharp null of no assignment effect, use the exact two-sided randomization test at 0.05, swapping all four pairs together within any subset of parents, conditional on their relative order pattern. Randomization justifies these swaps under no interference. Timing, drift, caching or request order effects could weaken this assumption. Count absolute ties. This is the only confirmatory significance test. If all parents tie, report that the sample cannot establish equivalence.

Give descriptive 95% intervals from 10,000 paired resamples of whole source families crossed with common layouts, weighting selected parents equally within the resulting draw. Also report equal family weighting, omission of individual parents and families, and the strongest family's contribution. Intervals describe this finite set of challenges, model replies and decisions. They do not measure replication across providers. Preserve every selected parent. For the primary estimate count incomplete slots as zero wins, give bounds for every unknown outcome and report paired transition counts only where both runs completed. A missing result on a reused policy contributes zero difference when the paired programs are identical.

For each rule count adoption, faults, new and cleared faults, retained and lost wins, conversions of original faults into wins, gains from completed misses, exact preserved wins, continuations after an exception and changed motions. Count programs with an original win and fault on assessment that clear all faults and retain all wins, separately requiring an actual conversion. Split by the four public availability strata. Check every guarded selection against the original on default-present starts and the post-selection guard against Open on missing starts. Report prevented regressions and forgone gains separately. A mechanical match on protected starts is expected by construction. The empirical question is whether the unprotected starts improve enough to matter.

## Controls and verification

Use independent random streams for experiment and stage. Exclude all earlier reserved seeds, the historical study layouts and the other experiment's layouts from the new panels. Publish the exact sequences. Check distinct physical layout hashes. Stop on a collision. Do not redraw. Keep matched public reset images using the original tolerance for at most eight one-level RGB channel roundings. No private state enters a prompt or program. Only native success counts. Controller faults are policy errors, invalid actions or policy timeouts. Reaching 100 actions without inserting is a miss.

Use the existing eight-worker evaluator, reserve attempts before dispatch, and commit and reconstruct each stage before opening the next. Seal assessment logs before inspecting any comparison. Report charges for incomplete attempts. Independent four-worker reruns use a new offline checkout and the stored public reset frames. Check every distinct within-stage program and start against all its original executions, including those from screening. Repetitions, rehearsals, video playback and geometry checks have separate costs. They cannot change any decision.

For videos take the first eligible start in frozen order in each of the following categories when present. For the fixed case, take a fault converted by the guard, an original win lost by the unguarded edit and kept by the guard, a new unguarded win suppressed by the guard, and a fault cleared without insertion. For new proposals take the first Focused conversion, first lost original insertion under Focused, first original insertion lost by Open and retained by Focused, and first new Open insertion missed by Focused. Deduplicate identical examples within experiment. Publish the missing categories too. Check the original actions and states during playback.
