# Evolutionary discovery of robot motion planners

> [Текущая инструкция](REPRODUCE.md) · [Карта папок](STRUCTURE.md) · [Результаты на русском](RESULTS_RU.md)
>
> Examples below use the original experiment paths. From the project root, run `python3 lab.py --prepare` and then `cd .git-local/lab` before using those commands. Return to the main checkout to edit files or commit changes.

**[All documentation](README.md)** · [Search and read offline](index.html) · [Compare two StackCube programs](stackcube.html)

**[Can a robot program check its own edit?](pilots/contrast/index.html)** · [По-русски](pilots/contrast/README.md) · [Watch the five pilots](START_HERE.md) · [Paper](pilots/contrast/contrast.pdf) · [Reproduce](pilots/contrast/REPRODUCTION.md) · [Installation](#install)

The [MIPT assignment](references/assignment.pdf) asks whether a coding agent can discover robot controllers that work on unseen layouts. DeepSeek writes a Python program, the simulator runs it in isolation and the next request can use the earlier code, outcomes and measurements. During a rollout the program controls a Panda arm from color, depth and joint measurements. No live model call occurs during a robot movement.

**Fifth pilot · [Do examples from the same scene help?](pilots/contrast/README.md)**

In [ten randomized pairs of searches](pilots/contrast/PROTOCOL.md), DeepSeek designed the controller, the change to test and a sensor check for its intended effect. One branch sampled each version's history separately. The other showed the parent and its revisions on the same initial layout. Both received the complete training summaries. The 60 calls produced 57 accepted responses with 171 variants.

**Both branches finished 0 of 1,280 held-out layouts.** The paired branch reached a first assembly placement on 254 of 640 layouts versus 77 for ordinary sampling. Of those 254 placements, 117 persisted without a loss, matching the fixed starting program's count. The new programs reached the peg opening on 31 and 20 of 640 layouts respectively, down from 116 for the archive. [See the breakdown by task and search](pilots/contrast/ANALYSIS_RU.md).

[Inspect one grasp at step 45](pilots/contrast/index.html?case=7&v=D.0&phase=fork&i=3#hand). The agent reported a grasp while the fingers were still closing. The next request included the timestamp but skipped the critical measurements. The same omission affected [all 142 eligible positive reports](pilots/contrast/TELEMETRY_RU.md) from the most recent programs in a history. A [dry run](pilots/contrast/INTERVALS_RU.md) of two ways to place the measurements fit the prompt limits in every case where they differed. Neither version was sent.

[Do these measurements transfer across tasks?](pilots/contrast/TRANSFER_RU.md) A separate classifier recognized lifts more accurately on the peg task after training on assembly. Reversing the direction increased its error. In 50 of 51 relevant assembly validation episodes with a hand hold but no insert lift, the robot was [holding a raised cap](pilots/contrast/index.html?case=7&v=D.0&phase=fork&i=3&step=174#goal). These checks did not change the search.

[Step through all five assembly conditions](pilots/contrast/index.html?case=6&v=G.0&phase=test&i=38&step=320#goal). One robot held the cap at an acceptable position for the last 681 steps without releasing it. The viewer connects each frame to the next gripper command and executed statements. [Check which camera calls returned a value](pilots/contrast/index.html?case=1&slot=47#sense) in the preceding program's training runs. In [one revision](pilots/contrast/index.html?case=1&v=E.0&phase=validation&i=10&step=37#goal), all 2,201 calls to the wrist tracker used a pose identical to the initial estimate. Every call found zero points inside its predicted region.

[Watch two programs on the same scene](pilots/contrast/index.html?pair=23&frame=77#film) · [Compare explicit checks](pilots/contrast/index.html#siblings) · [Read the exact prompts](pilots/contrast/index.html#evidence) · [Investigate a missed measurement](pilots/contrast/OBSERVATIONS_RU.md)

Run `python3 -IBS contrast/check.py` from the repository root with Python 3.12 or later to verify the decisions and primary result offline. Add `--raw --replays` to check original trajectories and the two independent repeats. No API key is needed.

**Fourth pilot · [Which program should DeepSeek revisit after a failure?](pilots/retention/README.md)**

We [registered](pilots/retention/PROTOCOL.md) a 60-call experiment starting from five disagreements in the archives. Both requests in a pair share the same history. One recommends the most recent tied controller. The other favors controllers whose gripper rose with a stable opening. DeepSeek decides which code to use and what to change.

The two branches each solved **0 of 1,280 held-out scenes**. The second branch brought the peg to the opening more often (202 vs 40 of 1,024) and seated the first assembly part less often (25 vs 84 of 256). The [requests to the selected programs](pilots/retention/results/winner_prompts.csv) were identical in five searches, including large contrasts in both directions. Both programs in [143 matched training comparisons](pilots/retention/results/direction.csv) lifted the target and only one reached the next stage. The gripper indicator was positive for both in every such comparison.

[Watch a lost placement](pilots/retention/index.html?clip=14&frame=164#films) · [Compare a repair with its parent](pilots/retention/index.html?case=3&repeat=2&letter=H&panel=validation&change=parent_next&scene=1&v=0#contrast) · [Trace evidence into the next request](pilots/retention/index.html#feedback) · [Inspect all replies](pilots/retention/index.html#programs) · [Review the analysis](pilots/retention/OBSERVATIONS_RU.md) · [Check the interrupted selection](pilots/retention/INTERRUPTION_RU.md)

Run `python3 -I -S retention/check.py --raw --replays` to verify the counts and archived recordings offline. The [reproduction guide](pilots/retention/REPRODUCTION.md) also shows how to run a published program on one new layout without contacting the model.

**Third pilot · [Can checking a motion forecast help the robot finish the task?](pilots/intent/README.md)**

DeepSeek wrote complete controllers and predicted how two versions of its own code would differ. In six paired searches, one branch received a check of its prediction and diagnostics about the last program. The other received a recap of equal token length. Across 60 requests, six predictions met their thresholds in training and again on selection layouts. Only one of the six changes increased target lifts. On the [256 held-out layouts](pilots/intent/index.html#results), **both branches scored 0/768** across three repeats. The experiment leaves differences between the methods unresolved.

[Watch one program on two layouts](pilots/intent/index.html?clip=7&frame=20#watch) · [Trace the next reply](pilots/intent/index.html?task=peg&repeat=1&arm=audit&turn=4#forecast) · [Inspect a failed retry](pilots/intent/index.html?clip=15&frame=45#watch) · [Follow all 143 variants](pilots/intent/index.html#liftHistory) · [Compare signals across tasks](pilots/intent/index.html#archives)

An [additional check](pilots/intent/SIGNALS_RU.md) used the robot's motion and finger opening to break ties among its own programs. It changed four of twelve training choices. The chosen variants lifted the target on 128 of 192 selection assignments versus 74 under the original rule. Both rules produced zero full solutions. Two branches picked a common starting program, accounting for 16 repeated assignments under the new rule. The search received none of these measurements as a new reward.

Run `python3 -I -S intent/check.py --replays --signals --runtime --archives --conditions` at the repository root for an offline recount. Use `python3 -I -S intent/sensitivity.py` to verify the additional selection and CPU comparisons. Read the [code tour](CODE_TOUR.md#11-check-the-motion-the-model-predicted) or the [case notes in Russian](pilots/intent/OBSERVATIONS_RU.md).

**Second pilot · [Can a reviewed hypothesis improve cross-task transfer?](pilots/lessons/README.md)**

We ran a new 60-request study. DeepSeek compared its earlier Procedural Kits programs, then wrote fresh controllers for peg insertion and three-piece assembly. Both search arms saw the same source observations. We matched a factual summary to the exact token count of a reviewed hypothesis. Three repeats used the same 128 held-out layouts per task.

The hypothesis arm solved **0/768** assignments and the factual arm **2/768**. The mean paired difference was **−0.26 percentage points**. Both wins came from one assembly program. This small pilot provides little evidence about which format will work better in future searches.

[Watch a test success](pilots/lessons/index.html?clip=4&frame=359#watch) · [Check a claimed change of grasp depth](pilots/lessons/index.html?clip=1&frame=10#watch) · [Read the code that actually ran](pilots/lessons/index.html?task=peg&repeat=2&arm=lesson&turn=4#program) · [Inspect all six comparisons](pilots/lessons/results/pairs.csv)

Replaying 4,052 archived action streams matched [every recorded state](pilots/lessons/replay/physics.json). Re-executing the model's original code preserved [all 1,415 success or failure decisions](pilots/lessons/replay/policy.csv). One assembly program ran longer on 51 starts and still missed each one.

Run `python3 -I -S lessons/check.py --replays` in the repository root for an offline recount. Use [the reproduction guide](pilots/lessons/REPRODUCTION.md) to restore the full logs and rerun the model's programs in isolation.

**First pilot · [Can DeepSeek discover the controller itself?](pilots/discovery/README.md)** · [Interactive search](pilots/discovery/index.html) · [Paper](pilots/discovery/discovery.pdf) · [Reproduce](pilots/discovery/REPRODUCTION.md)

In 60 requests DeepSeek wrote 48 accepted programs and designed 144 variants on four tasks. The model chose the phases, grasps, alternative parameters and measurements. We provided the calibrated vision tools, action interface, [worker isolation](#worker-boundary), selection rule and evaluation.

On the same 512 new starts, the branch with other tasks' examples solved **20** and the branch with its own history solved **4**. Three Piece Assembly D2 accounted for 14 versus 2, Procedural Kits for 6 versus 2. Both missed every peg insertion and ToolHang start. There was one fork per task and the archive provided more input tokens. We have no direct evidence that a specific strategy crossed tasks.

[Watch the first assembly](pilots/discovery/index.html?task=assembly&arm=transfer&turn=9&v=0&i=3&panel=train&scene=3&frame=791#replay) · [See the retry at line 147](pilots/discovery/index.html?task=kits&arm=local&turn=10&v=1&panel=retry&scene=53&frame=30#replay) · [Trace a missing measurement](pilots/discovery/index.html?task=peg&turn=5&v=0&i=0#signals) · [Compare proposed experiments](pilots/discovery/index.html#plan) · [Run the lab](pilots/discovery/LAB_RU.md)

To recount the pilot locally, run `python3 -I -S discovery/check.py`. It uses no model key, GPU or installed packages. To inspect the previous studies, follow the [code tour](CODE_TOUR.md), [results index](RESULTS.md), [original paper](studies/report/final.pdf), [study explorer](studies/report/results/index.html) and [original reproduction guide](studies/report/REPRODUCTION.md). The [original study](#what-transferred-to-unseen-layouts) tested a [clearance check](src/search/REPAIR.md) for placement failures.

> **Engineering reference · [When should the robot change its pickup?](engineering/joint/grip/README.md)**
>
> People chose the motion structure for this earlier experiment. Its code and parameters stayed outside the new discovery prompts. The selected program completed **1,982 of 2,048 insertions (96.8%)** in ManiSkill 3. The previous timing winner completed **1,951 (95.3%)** on the same starts. The pickup rule recovered 40 misses and lost nine successes. The paired improvement was **1.51 percentage points** with a 95% interval of +0.88 to +2.20.
>
> The search learned to grip 13 mm closer to the center on large pegs or long reaches. It kept the original pickup on the other 1,689 layouts. The [four setting comparisons](engineering/joint/grip/index.html#fields) point to the grip position as the main contributor. This stage used numerical search with no new model requests.
>
> [Follow the decision](CODE_TOUR.md#8-choose-where-to-grip) · [Watch a gain](engineering/joint/grip/index.html?mode=double&layout=163&movie=2&step=31#movies) · [Inspect a regression](engineering/joint/grip/index.html?mode=double&layout=188#caseDetail) · [Read the paper](engineering/joint/grip/grip.pdf) · [Run the program or verify the study](engineering/joint/grip/REPRODUCTION.md)

> **Earlier experiment · [What should the robot do before pushing?](engineering/joint/README.md)**
>
> On 1,024 unseen layouts in ManiSkill 3, the selected program inserted the peg **958 times (93.6%)**. Our previous strong controller managed **786 (76.8%)**. On the same starts the new program gained 179 wins and lost seven. The improvement was **16.8 percentage points** with a paired 95% interval of +14.4 to +19.2.
>
> DeepSeek proposed strategies. Numerical search changed the grip, approach and alignment together. We also tested a missing-target repair and searched for a way to delay the push when the tip looked off center. Each choice was fixed before its test. A simpler delay alone reached 943. The [matched search comparison](engineering/joint/README.md#which-search-should-we-use) favors editing the stages together. The advantage of including DeepSeek over numerical search alone remains uncertain.
>
> [Step through the push](engineering/joint/index.html#timing) · [Watch the grip comparison](engineering/joint/index.html?compare=no_refit&layout=2#featurePair) · [Read the paper](engineering/joint/joint.pdf) · [Run the controller](engineering/joint/REPRODUCTION.md#export-and-execute-the-chosen-controllers) · [Verify the counts without a GPU](engineering/joint/REPRODUCTION.md#recount-the-results-with-standard-python)

> **Previous experiment · [Can a stalled peg insertion recover?](engineering/rewind/rewind.pdf)**
>
> On ten held-back programs, **insertions rose from 3 to 64 in 640 attempts** on 64 fresh layouts. Seven of the ten programs improved. The robot used one camera warning to decide when to pull back, realign and advance again.
>
> We found the movement by trying 32 alternatives on each of 40 simulated stalls from ten other programs. A numerical search selected one setting inside a movement family we designed. It rescued 10 stalls. Across all alternatives, 16 stalls had a solution. We made no new model calls.
>
> When we [removed only the backward target](engineering/rewind/README.md#did-the-backward-target-matter), the routine still achieved 58 insertions on the held-back programs. The contribution of that one setting remains uncertain.
>
> [Watch the switch at command 44](engineering/rewind/index.html?case=2/319086487&move=22#examples), [inspect all 1,280 alternatives](engineering/rewind/index.html#branches), [read the results](engineering/rewind/README.md) or [run the chosen controller](engineering/rewind/REPRODUCTION.md#run-the-chosen-movement-on-a-robot-program).

> **Previous experiment · [Where should a robot repair run?](engineering/guard/branch.pdf)**
>
> On [14 programs and 680 new layouts](engineering/guard/README.md), we restricted DeepSeek's perception edits to starts missing a default estimate of the opening. The restricted repairs cleared **701 errors**, kept all **843 insertions** with identical motion and added none. Equally funded unrestricted repairs scored **844 insertions** and left 122 errors. The one extra insertion [came on the last command](engineering/guard/index.html?study=main&slot=21&layout=456&round=1&arm=open#examples).
>
> [One earlier edit](engineering/guard/case/README.md) did benefit from the restriction on a separate 8,192 layouts. The guard prevented two losses and kept both gains. [Compare the motions](engineering/guard/index.html?study=case&slot=170&layout=383&clip=2#examples), [inspect the new proposals](engineering/guard/index.html#edits) or [verify the experiments offline](engineering/guard/REPRODUCTION.md).

> **Earlier experiment · [Can a coding agent repair a failing robot program?](engineering/recovery/repair.pdf)**
>
> We gave DeepSeek three independent attempts to revise each of 48 failing programs, one per feedback condition. Adding camera availability and the failing expression to ordinary diagnostics reduced controller faults by **15.20 percentage points**. All conditions kept the same **3 insertions in 3,408 attempts**. All 725 original faults cleared by the context revisions still ended in a miss.
>
> In a [separate test of one selected edit](engineering/recovery/confirmation/README.md), replacing perception alone cleared 296 errors on 2,048 new layouts. It [recovered two insertions](engineering/recovery/index.html?case=754#case-events) and [lost one of 15 original wins](engineering/recovery/index.html?case=1002#case-events). That failed the requirement to keep every win. [Explore the code and videos](engineering/recovery/index.html) or [verify all four comparisons offline](engineering/recovery/REPRODUCTION.md).

> **Earlier experiment · [When should a robot coding agent keep editing?](engineering/quartet/quartets.pdf)**
>
> We tested a rule that offers edits when an early program reaches placement. In [12 new groups of four searches](engineering/quartet/README.md), it scored **0.775%** expected insertion success against **0.912%** for the same number of editing opportunities assigned at random. Ten groups tied and two favored random assignment. [Inspect the decisions and videos](engineering/quartet/index.html) or [recompute the estimates](engineering/quartet/REPRODUCTION.md).

## What transferred to unseen layouts?

The [registered exploratory study](PROTOCOL.md) ran 325 searches. Each method received ten proposal slots per search and the same simulator budget. The table gives native successes of the selected programs on 100 test layouts per repetition. The final column weights peg and kits equally. ToolHang is a separate replication in robosuite.

| Search method | Peg insertion / 3,000 | Procedural kits / 3,000 | ToolHang / 500 | ManiSkill mean |
|---|---:|---:|---:|---:|
| A · Unrestricted edits | 11 | 43 | 0 | 0.90% |
| B · Phase-only edits | 110 | 37 | 0 | 2.45% |
| C · Geometry-guided edits | 110 | 37 | 0 | 2.45% |
| D · Random redirection | 54 | 45 | 0 | 1.65% |
| E · Fresh samples | 28 | 56 | 0 | 1.40% |

**The geometry rule changed just one edit.** The resulting child won no search layout and did not survive selection. C and B tied on mean test success. Their paired 95% interval was [−0.07, +0.07] percentage points. The small difference reflects how often these methods made the same decisions.

**Autonomous placement edits sometimes worked.** In B, four independently generated placement changes accounted for 109 of 110 peg wins. The best solved 41 of 100 layouts. E did better on kits. B minus E averaged +1.05 points with a paired 95% interval of [−0.83, +2.93]. We cannot conclude that evolution reliably improves on spending those calls on independent programs. No selected program assembled the first frame in ToolHang.

![Native successes across all matched searches. Four repetitions account for almost all peg insertions in B and C, kit results are more diffuse, and ToolHang remains at zero.](studies/report/results/overview.png)

Each column is a matched repetition. Read [all 325 scores](studies/report/results/registered/searches.csv) or inspect the [individual searches](studies/report/results/index.html). A blank cell means the selected program solved none of its 100 assigned layouts.

Open the HTML viewers from a checkout. For a direct look, compare the [first successful peg trial](studies/report/results/videos/peg-B-success.mp4) with its [generated code](studies/report/results/videos/peg-B-success.py.txt), a [failed kit placement](studies/report/results/videos/kits-B-failure.mp4) and the [ToolHang failure](studies/report/results/videos/toolhang-B-failure.mp4). All videos use recorded actions.

## Evidence and limits

The [released data](studies/report/results/README.md) include all proposals, checkpoints, assignment rows, stage seals and the [pre-test choices](../studies/study/selection.json). There were 1,690 distinct model requests, 67,735 recorded simulator episodes and 15.46 active hours in the main study. Identical replies were charged to each participating arm. A [runtime amendment](src/collection/README.md) retained time-limited executions with differing lengths after verifying their common physical prefixes. [GPU interruptions](studies/study/DEVIATIONS.md) cost 32 assignments, including ten kit tests. Missing attempts were charged without replacement. See the [preflight review](PREFLIGHT.md), [power analysis](studies/study/POWER.md) and [sensitivity tables](../studies/report/results/interruptions/contrasts.csv).

An [independent repeat](studies/report/REPRODUCTION.md#check-every-distinct-recorded-input) of all 33,439 distinct stage, task, program and layout combinations reproduced every recorded native outcome. Of the 67,735 original records, 67,379 matched exactly and 356 had different stopping points consistent with the worker limits.

**What the robot measured mattered on peg insertion.** On [recorded approaches](studies/report/PEG_RESULTS.md), the wrist image reduced median peg-tip error relative to the opening from 6.47 to 1.52 mm across 259 measurable cases. On [108 development layouts](studies/report/refit/RESULTS.md) for all 30 phase-only selections, hiding the held-peg estimate during placement cut wins from 120 to 27. Four searches accounted for the difference. See [a trajectory where the estimate helped](studies/report/refit/index.html?run=17&layout=0&other=hide_peg) and [one where it hurt](studies/report/refit/index.html?run=17&layout=57&other=hide_peg).

In a [separate development experiment](studies/report/routing/RESULTS.md), switching to another program from the same search prevented 274 runtime errors when the camera could not locate a target. The backups lifted 150 pieces and seated none. In ToolHang the strict observer missed even sustained frame lifts. [Inspect the measured motion](studies/report/cues/index.html) alongside the recorded commands.

**A new peg experiment tested camera feedback during revision.** In [40 new matched groups](engineering/wrist/README.md), 17 reached a placement edit where DeepSeek could see the discrepancy between wrist and pickup estimates. Across all 40 groups this method won 18/1,800 positions, compared with 10/1,800 under phase-only editing and 20/1,800 under fresh sampling. One group supplied the entire advantage over phase-only editing. Both editing methods succeeded at least once in the same five groups. The [paired difference](engineering/wrist/RESULTS.md) was +0.44 percentage points with a 95% interval of [−0.70, +1.58]. See the [pilot paper](engineering/wrist/pilot.pdf), [generated code](engineering/wrist/index.html?rep=17&arm=wrist&slot=9#proposal), [paired videos](engineering/wrist/index.html?film=full-only#replay) and [audit guide](engineering/wrist/REPRODUCTION.md).

**Better selection helped a few of the earlier searches.** With 40 validation assignments per search, screening every program before narrowing to two increased success from 2.02% to 2.44% on [additional development starts](studies/report/portability/RESULTS.md). Two searches supplied 148 of 199 net gains. A separate [rule using the three initial programs](studies/report/branch/RESULTS.md) chose whether to spend the remaining slots on edits or fresh draws. It scored 3.16% against 2.48% expected for the same mix assigned at random. This reused complete, previously generated searches. See [the decision for each search](studies/report/race/index.html?branch=1#branch) and [the original pilot budget calculation](studies/report/next/results/index.html).

**Two programs drove the pilot's allocation result.** In the camera pilot, the [founder rule](engineering/wrist/RESULTS.md#decide-between-editing-and-fresh-generation) chose edits when an initial program reached placement on at least two of eight starts. Otherwise it chose fresh generation. Selecting one program from [four searches](engineering/wrist/index.html?k=4#budget) by validation gave **5.26%** expected success on [128 new layouts](engineering/wrist/index.html?spend=4#deployment), compared with **3.19%** for the same mix of methods allocated randomly. Two groups account for 91% of the difference. The [planned independent replication](engineering/wrist/planning/README.md) matched the edit count within each group. Its [newly generated programs](engineering/quartet/RESULTS.md) did not reproduce the advantage.

**Which failures can the agent diagnose?** A [fresh installation with four GPU workers](engineering/quartet/verification/README.md) reproduced every assessment decision. All 63 controller exceptions fell on [21 layouts with no initial target estimate](engineering/quartet/verification/inspection/README.md). Two of the six affected programs also produced five insertions. These observations motivated the [autonomous repair experiment](engineering/recovery/RESULTS.md), which tests whether feedback from public sensors helps DeepSeek revise its own programs.

**Can DeepSeek finish more of its drafts?** Of 480 requests for complete programs in the replication, 95 hit the output limit. In a [follow-up across all three studies](engineering/quartet/drafts/README.md), 12 of 16 drafts with a search win used more than 3,000 tokens. We propose testing a reminder to finish all four functions within the existing limit. Its effect on discovery is unknown.

[Install](#install) · [Audit offline](#inspect-the-registered-study) · [Replay an insertion](#replay-a-held-out-insertion) · [Run a development experiment](#run-a-development-experiment) · [Benchmarks](#selected-benchmarks) · [Plan](PLAN.md) · [Prior work](references/REVIEW.md)

<details>
<summary>Earlier development experiments and controls</summary>


**Autonomous peg insertion.** DeepSeek generated successful programs in **3 of 24 fresh searches**. In [one lineage](studies/experiments/MECHANISM.md#how-one-success-grew-to-four) three placement edits took a founder from 1/8 to 4/8 on the layouts used for evolution. On 104 other development layouts the same programs went from **6 to 65 wins**. [Compare their motions](studies/experiments/results/transfer/index.html#1116-16), [read the generated source](studies/experiments/results/discovery/insertions/1116-10.py.txt) or [run it locally](#run-an-autonomously-discovered-program).

**Transfer across all 24 searches.** The [frozen final leaders](studies/experiments/TRANSFER.md) kept all 20 founder wins and gained 64, moving from 20/2,496 to **84/2,496**. One search contributed 59 gains. These programs had seven more requests per search than the founding population. This comparison cannot determine whether seven more fresh proposals would have done as well.

**Step 8 selection.** All validation checkpoints tied at zero on four layouts. The earlier leader always advanced. The [selected programs](studies/experiments/MECHANISM.md#what-transferred-to-different-layouts) scored **2/96** on the separate development research panel. Both successes came from original founders on layout 11.

**Does the clearance rule choose a better edit?** We [compared two grasp edits and two placement edits](studies/experiments/MECHANISM.md#did-a-grasp-edit-help-when-recommended) from each of 18 independently selected programs. Neither edit type solved a layout for the four flagged parents. Every success in the other group repeated a parent’s success on layout 60. The estimated interaction was **−0.89 percentage points**, driven by one parent.

**Where the robot held the peg.** All 20 reachable alternatives in the flagged prompts pointed toward the white end. In [replays of the generated programs](studies/experiments/GRIP_AUDIT.md#what-the-robot-actually-did), five of eight grasp edits held the peg toward the orange tip. Only one shifted the median grip at least 40% of the half length toward the white end.

**Three Piece Assembly D2.** On the [MimicGen port](benchmarks/ASSEMBLY.md), a generated program [released the insert over the ring and lifted the cap](studies/experiments/results/discovery/assembly-801-5-23.mp4). On [one validation layout](studies/experiments/results/discovery/assembly-801-5-4.mp4) the insert foot [fit inside the opening and stayed below the rim](benchmarks/ASSEMBLY.md#did-the-insert-fit-inside-the-ring). No program completed the assembly. The [other benchmark pilots](studies/experiments/OBJECTS.md) also cover ProceduralKits and ToolHang.

**Controlled studies.** A [controlled comparison](studies/experiments/HOUSING.md#matched-results) combined a rear grip with a wrist measurement and completed **14/16 peg insertions**. The other three combinations each scored 0/16.

A [human-designed perception change](studies/experiments/SQUARE.md#matched-results) raised one selected controller from **83/112 to 93/112** on reused peg layouts. Inferring the opening from its visible lower edge recovered ten insertions with no losses. [Run the controller](#try-a-selected-peg-controller) or watch [the original failure](studies/experiments/results/peg-square-original-20.mp4) and [the successful repair](studies/experiments/results/peg-square-retry-20.mp4).

In [30 numerical searches](studies/experiments/NUMERIC.md#paired-results), geometry-guided edits averaged **77.5%** insertion success, phase-only edits **43.75%** and random redirection **90%**. A [follow-up with 48 searches](studies/experiments/EXPLORATION.md#paired-results) tested whether to vary grip more often after a first success. The revision tied random at **75.8%**. Strict clearance reached **79.7%**, with its entire advantage on one layout. Both studies use modified versions of one generated program. Their seeds and scoring panels differ. The [registered comparison](studies/report/results/README.md) starts each search from fresh programs and reports its own held-out evaluation.

</details>

## Development evidence and project guide

| Development material | What it covers |
|---|---|
| [Recovery during insertion](engineering/rewind/README.md) | [Follow the camera warning](CODE_TOUR.md#5-when-a-movement-takes-over), [change the progress deadline](engineering/rewind/index.html#patienceTest) or [verify the decision](engineering/rewind/REPRODUCTION.md) |
| [Branch-restricted repair](engineering/guard/README.md) | [Follow a perception edit](engineering/guard/index.html#edits), compare the [five deployments](engineering/guard/RESULTS.md) or [verify the saved evidence](engineering/guard/REPRODUCTION.md) |
| [Autonomous failure repair](engineering/recovery/README.md) | [Registered test](engineering/recovery/PROTOCOL.md), [results](engineering/recovery/RESULTS.md), [budgets](engineering/recovery/NOTES.md) and a [small local rehearsal](engineering/recovery/REPRODUCTION.md#try-the-repair-process-with-archived-responses) |
| [Autonomous search dashboard](studies/experiments/results/discovery/searches.html) | Open locally to inspect every proposal and the first eligible parent from each search. [Verify the journals offline](studies/report/README.md#autonomous-discovery-journals). |
| [Insertion viewer](studies/experiments/results/discovery/insertions/index.html) | Open from a checkout to step through matched recordings, compare sources and inspect each trajectory. [Reproduce a win without an API key](studies/report/README.md#successful-peg-programs). |
| [Transfer viewer](studies/experiments/results/transfer/index.html#1116-16) | Compare founders, validation selections and final leaders across 104 layouts. Follow the first change in each recorded pair. |
| [Three Piece Assembly D2 replays](studies/experiments/results/discovery/assembly.html) | Step through the four first placements and compare the camera views, check and actual height. |
| [Paired study](studies/experiments/MECHANISM.md) | [Compare grasp and placement edits](studies/experiments/results/discovery/paired/index.html) on 18 independent parents. [Read the prospective plan](studies/experiments/MECHANISM_PLAN.md). |
| [Development paper (PDF)](studies/report/development.pdf) | Method, figures, paired results, ablations, costs and limitations. [Rebuild the PDF](studies/report/README.md) |
| [Verify the evidence](studies/report/README.md#autonomous-discovery-journals) | Rebuild requests and scores without a key, [replay the paired programs](studies/report/README.md#matched-peg-edits) or [check the earlier 78 numerical searches](studies/report/README.md#verify-the-numbers-without-simulation). |
| [Partly hidden openings](studies/experiments/SQUARE.md) | [Camera measurements](studies/experiments/SQUARE.md#check-the-measurements-offline), [paired results](../studies/experiments/results/peg-square.json) and [what happened in each trial](../studies/experiments/results/peg-square-events.csv) |
| [Single edits](studies/experiments/EDITS.md#results-of-the-original-assignments) | Why the better first move differs from the better search strategy |
| [Experiment manager](studies/experiments/README.md) | Plan costs, resume runs, compare methods and [explore results offline](studies/experiments/README.md#interactive-dashboard) |
| [Earlier dashboard](studies/experiments/results/development.html) | Download and open locally to filter nine development runs, inspect decisions and export CSV |
| [Peg insertion experiments](studies/experiments/HOUSING.md) | [Successful insertion](studies/experiments/results/peg-housing-housing-96.mp4), [failure](studies/experiments/results/peg-housing-housing-97.mp4), four frozen programs and an audit of camera contacts |
| [Results by study](RESULTS.md) | The eleven assignment steps, follow-up experiments and the original development records |
| [Project plan](PLAN.md) | Research hypotheses, benchmark selection and the eleven steps |
| [Study protocol](PROTOCOL.md#step-9-preregistration) | [Check the registration](studies/study/README.md#check-the-registration), [inspect power and budgets](studies/study/POWER.md) or [rehearse all five methods locally](studies/study/README.md#rehearse-on-development-scenes) |
| [Literature review](references/REVIEW.md) | Prior work and the specific contribution under investigation |

## Selected benchmarks

The [hard-task pilot](benchmarks/PILOT.md) uses three tasks. [MimicGen Three Piece Assembly D2](benchmarks/ASSEMBLY.md) adds a fourth development benchmark for autonomous discovery. All run through the same isolated worker and replay system. See the [experiment plan](PLAN.md#benchmark-selection) for the selection rationale.

| Task | Simulator | Steps | Challenge |
|---|---|---:|---|
| `PegInsertionSide-v1` | ManiSkill | 100 | Insert an orange peg tip into a horizontal socket with 3 mm clearance per side. |
| `ProceduralKits-v1` | ManiSkill, modified task | 200 | Select the right recess among three openings and align one of 20 shapes. |
| `ToolHang` | robosuite | 1,000 | Assemble the hook frame, hang the wrench and let go without dislodging the frame. |
| `ThreePieceAssembly_D2` | MimicGen port to robosuite | 1,000 | Fit a finned insert into a moving ring and slot a second part over the fin with 3 mm clearance per side. [Research and evaluation use](../src/evaluator/mimicgen/LICENSE). |

**Kit assets.** The original `AssemblingKits-v1` archive was unavailable during the pilot. The [procedural variant](../src/evaluator/kits.py) generates separate pieces and boards using the same placement and success code. Its scores apply only to that variant. The original task has a separate CLI option and requires its [official archive](https://github.com/haosulab/ManiSkill/blob/v3.0.1/mani_skill/utils/assets/data.py). When the host is available, install it with `uv run --locked python -m mani_skill.utils.download_asset assembling_kits`. Missing assets stop the run.

## Install

Use Linux x86-64 with [uv](https://docs.astral.sh/uv/), Python 3.12 and a CUDA-capable NVIDIA driver with Vulkan and EGL support. The [ManiSkill installation guide](https://maniskill.readthedocs.io/en/latest/user_guide/getting_started/installation.html) covers Vulkan setup. The first sync downloads several GB of PyTorch and CUDA libraries.

```bash
uv sync --locked --python 3.12
uv run --locked python -c "import torch; print(torch.__version__, torch.cuda.get_device_name(0))"
vulkaninfo --summary
```

The warm-ups and all four selected tasks need no external mesh downloads. Evaluation, replay and the saved pilot require no DeepSeek credentials. The [standalone ToolHang check](../benchmarks/check_toolhang.py) remains available via `uv run --locked --script benchmarks/check_toolhang.py` for diagnosing EGL independently of the project environment.

For isolated candidates, install [Bubblewrap](https://github.com/containers/bubblewrap) and [libseccomp](https://github.com/seccomp/libseccomp) through the system package manager. The worker needs unprivileged user namespaces and `libseccomp.so.2`. Local checks used Bubblewrap 0.13.1 on Linux x86-64. The following test starts real workers without loading ManiSkill.

```bash
bwrap --version
uv run --locked python -m pytest -q tests/test_sandbox.py
```

## Inspect the registered study

Install the locked dependencies first. The offline checks require a full clone for the Git history and work without a model key or GPU. The first verifies the statistical results and archive hashes. The second restores the journals under `runs/` and audits every scored decision. Read the [verification guide](studies/report/REPRODUCTION.md) for storage, component checks, simulator replay and the report build.

```bash
uv run --locked --offline python -m report.release
uv run --locked --offline python -m report.release --full
```

To reproduce the original planning calculations separately, use the commands below. The [study runbook](studies/study/README.md) also documents the development rehearsal.

```bash
uv run --locked python -m study verify --history
uv run --locked python -m study plan
uv run --locked python -m study.power
```

## Replay a held-out insertion

The first published phase-only success came from [slot 7 of repetition 7](../studies/report/results/videos/peg-B-success.json). The evaluator accepts `.py` files inside a fresh isolated worker. Copy the archived text to a new directory, run the program on its recorded example and verify the resulting action stream. This demonstration needs the GPU and worker setup above. It needs no model key or journal restoration.

```bash
mkdir -p runs
mkdir runs/published-peg
cp report/results/videos/peg-B-success.py.txt runs/published-peg/program.py
uv run --locked python -m evaluator run --tasks PegInsertionSide-v1 \
  --candidate runs/published-peg/program.py --seeds 1524802586 \
  --video --output runs/published-peg/execution
uv run --locked python -m evaluator replay runs/published-peg/execution
```

The [original movie](studies/report/results/videos/peg-B-success.mp4) has 73 frames including reset. Native success occurred after 72 commands. Use a fresh directory for another run. A replay earns no study credit.

## Run a development experiment

The [experiment manager](studies/experiments/README.md) runs a matrix of tasks, methods and search seeds. It checks budget ceilings and separates search, checkpoint validation and research scenes. All three panels use development seeds. Only the separate study runner can use the official evaluation scenes.

Try a [recorded warm-up](../studies/experiments/configs/stack-replay.json) with no API key. The first command only prints the plan. The second runs the simulator, selects a program by validation success and writes a report with plots at `runs/experiments/stack-replay/report.md`. Use a fresh output directory for a new run.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m experiments plan experiments/configs/stack-replay.json
uv run --locked python -m experiments run experiments/configs/stack-replay.json
uv run --locked python -m experiments history
uv run --locked python -m experiments dashboard
```

Open `runs/experiments/index.html` in a browser to explore the results. See the [examples and cost ceilings](studies/experiments/README.md#design-an-iteration) for a three-method peg replay and live development designs. Live experiments require the explicit `--live` flag.

## Check the published numerical results

Run `uv run --locked python -m report.verify` to regenerate proposal hashes and recompute selection, paired scores and intervals from the published evidence. This [offline check](studies/report/README.md#verify-the-numbers-without-simulation) needs no GPU, model key or local experiment journals.

## Run an autonomously discovered program

The [final leader in search 1116](studies/experiments/results/discovery/insertions/1116-10.py.txt) combines DeepSeek’s original generated functions with the fixed phase driver. It needs no API key. The checkout stores it as text. Use a new directory and run the copy inside the isolated evaluator.

```bash
export OPENBLAS_NUM_THREADS=1
mkdir -p runs
mkdir runs/peg-demo
cp experiments/results/discovery/insertions/1116-10.py.txt runs/peg-demo/leader.py
uv run --locked python -m evaluator run --candidate runs/peg-demo/leader.py \
  --tasks PegInsertionSide-v1 --seeds 16 20 --video --output runs/peg-demo/evaluation
uv run --locked python -m evaluator replay runs/peg-demo/evaluation
```

On this stack, layout 16 succeeds at action 98. Layout 20 runs to the 100-command limit. These examples come from the [supplementary transfer check](studies/experiments/TRANSFER.md). [Compare the founder with the final program](studies/experiments/results/transfer/index.html#1116-16) or [rebuild the entire comparison](studies/report/README.md#transfer-to-the-other-development-layouts).

## Try a selected peg controller

The [published tables](studies/experiments/NUMERIC.md#forward-start) let you rebuild a selected controller without rerunning the optimization. Clearance seed 804 is a successful example. The example uses its original eight development scoring layouts. Restore the policy with the first command, then run it inside the isolated evaluator. The export needs no GPU. Evaluation and replay use the simulator.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m experiments export experiments/results/peg-forward-runs.csv \
  --job PegInsertionSide-v1/804/clearance --output runs/peg-controller.py
uv run --locked python -m evaluator run --candidate runs/peg-controller.py \
  --tasks PegInsertionSide-v1 --seeds 44 45 46 47 48 49 50 51 --output runs/peg-example
uv run --locked python -m evaluator replay runs/peg-example
```

The controller scored 8/8 on those layouts. The mean over the five clearance seeds was 80%. These numbers come from local numerical evolution of one modified controller.

For the [lower-edge estimate](studies/experiments/SQUARE.md), export the modified program and try layout 20 alongside three other development cases. The new estimate only runs when the standard measurement cannot locate the opening. The last command shows the estimates on all 17 difficult camera frames and works without simulation.

```bash
uv run --locked python -m benchmarks.peg_reobserve --square --export runs/peg-square.py
uv run --locked python -m evaluator run --candidate runs/peg-square.py \
  --tasks PegInsertionSide-v1 --seeds 20 44 81 111 --output runs/example-square
uv run --locked python -m evaluator replay runs/example-square
uv run --locked python -m report.occlusions
```

On the recorded machine this example solved layouts 20, 44 and 81. On layout 111 the camera provided too little information for the estimate and the controller timed out. The [full matched comparison](studies/experiments/SQUARE.md#reproduce-the-comparison) checks both controllers on the same 112 layouts.

## Reproduce a search

These commands use [recorded DeepSeek replies](benchmarks/search/stack.json) and need no key. They pause after three proposals, resume to eight, then verify the selected controller by action replay and by running its source in fresh workers. Use a new directory and video filename.

```bash
uv run --locked python -m search reproduce benchmarks/search/stack.json \
  --output runs/stack-search --stop-after 3
uv run --locked python -m search resume runs/stack-search
uv run --locked python -m search replay runs/stack-search
uv run --locked python -m search replay runs/stack-search --scene 3 --video runs/stack-search/scene-3.mp4
```

Inspect `runs/stack-search/slots/0005/program.py` for the first successful program. Treat generated source as untrusted and run it only through the isolated evaluator. Compare [its parent](benchmarks/search/stack-4-scene-3.mp4) with [its successful release](benchmarks/search/stack-5-scene-3.mp4) on the same scene. The [search guide](src/search/README.md) covers billed runs, the peg failure, the scoring rule, budgets and recovery.

## Check the repair rule

The [development controls](src/search/REPAIR.md#controlled-placement-failures) compare a forward grip, a lateral miss and an aligned insertion on the same scenes. The selector redirected the forward grip to `grasp` and kept the lateral miss at `place`. The controls are handwritten. The Step 6 search pilot compared three edit conditions. The [main study](#what-transferred-to-unseen-layouts) added [random redirection](studies/experiments/README.md#edit-methods) and fresh sampling.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m benchmarks.repair_pilot --output runs/repair-check \
  --video-scene 0 --reference benchmarks/repair/controls.json
```

The [matched DeepSeek pilot](src/search/REPAIR.md#matched-deepseek-pilot) produced a program that lifted the peg on all eight layouts. None of the three conditions solved insertion. The shared parent exhausted its horizon before calling `place`, so both restricted conditions targeted transport. The [replay commands](src/search/REPAIR.md#replay-all-three-conditions-without-a-key) reproduce the individual edits and verify the comparison without a key.

## Reproduce the hard-task pilot

Choose new output directories. Run the GPU checks sequentially. The [scene audit](../benchmarks/audit.py) measures depth support and robot calibration. The [split checker](../benchmarks/splits.py) reconstructs the frozen manifests without running any policies. The [pilot](../benchmarks/pilot.py) uses the [three saved model responses](../benchmarks/initial/) and a fixed [random action stream](../examples/random_control.py).

```bash
uv run --locked python -m benchmarks.audit
uv run --locked python -m benchmarks.splits
uv run --locked python -m benchmarks.pilot --output runs/pilot --reference benchmarks/pilot.json
uv run --locked python -m evaluator replay \
  runs/pilot/PegInsertionSide-v1/initial/PegInsertionSide-v1/17.json \
  --video runs/peg-replay.mp4
```

The runner writes `pilot.json` only after all 48 development episodes replay and every pair matches on simulator metadata, initial geometry, state and public sensor bytes. The optional `--reference` check then compares every field except timings with [the recorded results](../benchmarks/pilot.json). This includes exact hashes of images and actions, which can differ on other hardware. Omit the option for a new hardware baseline. See [the pilot report](benchmarks/PILOT.md) for the results and limitations. No held-out episodes are part of this check.

To sample fresh programs, set `DEEPSEEK_API_KEY` in the ignored `.env` file using [the example](../.env.example). Only the first command below calls [DeepSeek](https://api-docs.deepseek.com/). It makes one billed request per task, with no retries, and stores the public prompt, settings, model, usage, elapsed time and source as JSON. New samples can differ from the saved initial programs.

```bash
uv run --locked python -m benchmarks.generate --output runs/proposals
uv run --locked python -m benchmarks.pilot --proposals runs/proposals --output runs/fresh-pilot
```

## Isolated candidates

Use `--candidate` for generated Python. The [example](../examples/stack_cube.py) is a handwritten check of the public interface. Choose a fresh output directory for each run.

```bash
uv run --locked python -m evaluator prompt --task StackCube-v1
uv run --locked python -m evaluator run --candidate examples/stack_cube.py \
  --tasks StackCube-v1 --seeds 0 1 2 3 4 5 --output runs/isolated-multiview --video
uv run --locked python -m evaluator replay runs/isolated-multiview
```

Supply one UTF-8 Python file up to 64 KiB defining `act(obs)`. NumPy is available as `np` and the [robot API](../src/evaluator/robot.py) as `robot`. Module globals persist until the episode ends. RGB-D frames, calibration and joint arrays are read-only. The optional `--physics-only` mode sends joints and an empty camera mapping. The example requires both cameras.

| Helper | Result |
|---|---|
| `robot.point_cloud(camera, mask=None)` | N × 3 table coordinates from positive optical depth, optionally filtered by a boolean pixel mask |
| `robot.box_pose(camera, mask, size, support_z=0)` | 4 × 4 center pose of an upright box of known dimensions on a horizontal support, or `None` if the visible top is insufficient |
| `robot.landmarks(obs, name)` | [Measured geometry](../src/evaluator/vision/__init__.py) of a `peg`, `piece`, `frame`, `wrench`, `insert` or `cap` on its support. Returns a dictionary with `pose`, `half`, `target` and task-specific fields, or `None` if unseen. A visible object can still have `target=None`. |
| `robot.peg_opening(obs, face, half, *, square=False)` | [Measure the opening](../src/evaluator/vision/peg.py) from current base-camera depth, the earlier face pose and peg dimensions. Set `square=True` to try the [lower-edge estimate](studies/experiments/SQUARE.md). Either method can return a 4 × 4 target pose or `None`. |
| `robot.track_peg(obs, expected, half)`, `robot.track_piece(obs, expected, grid)` | Refit a raised object near a predicted 4 × 4 pose using the measured dimensions or outline. Weak evidence returns `None`. |
| `robot.hook(obs, rim_position)` | Two 3D endpoints of a visible arm over the measured stand, or `None` |
| `robot.fk(qpos)` | 4 × 4 tool pose from joint positions and fixed Panda geometry |
| `robot.ik(qpos, position, rotation=None)` | Seven joint angles or `None` from a local, joint-limited solver. Collision and path checks remain separate. |
| `robot.move(qpos, position, rotation=None, grip=robot.OPEN)` | One bounded Cartesian action. Omit the rotation to preserve orientation. |
| `robot.gripper(robot.OPEN)`, `robot.gripper(robot.CLOSE)` | One finger command with zero arm deltas |

Use meters and radians. Poses map local column vectors into the table frame. The worker selects the calibrated Panda profile for the task. ToolHang and Three Piece Assembly D2 use the raised pedestal, a different gripper transform and OSC scaling. In both profiles, positive commands open the gripper and both finger positions increase as it opens.

### Worker boundary

1. The [launcher](../src/evaluator/sandbox.py) starts a new process per episode with separate process, mount and network namespaces. It clears the environment, closes inherited descriptors, drops capabilities and mounts the runtime read-only. The project directory, `.env`, logs, host processes, GPU and simulator stay outside. Only the trusted bootstrap needs the random device during startup.
2. The [bootstrap](../src/evaluator/_worker.py) applies [resource limits](https://man7.org/linux/man-pages/man2/getrlimit.2.html) and a [seccomp](https://docs.kernel.org/userspace-api/seccomp_filter.html) system call allowlist. It verifies that opening a file and creating a socket are denied. The evaluator sends source only after this check. Setup failure stops the run. There is no in-process fallback.
3. The [wire format](../src/evaluator/protocol.py) contains only numeric fields. A two-camera frame uses 917,744 bytes and a joint-only frame uses 72 bytes. The parent accepts a fixed 29-byte reply, checks the status and independently validates all seven actions. In phase-guided searches the status also identifies the active function. The parent checks its sequence. The worker cannot invoke simulator methods through this channel.
4. The parent applies a five-second default deadline per call and a 30-second cumulative policy budget. The first call includes compilation. Worker limits include 10 CPU seconds per episode, 512 MiB of virtual address space, 16 file descriptors and no new processes. Errors, invalid replies and timeouts consume one attempt. A worker killed without a response is recorded as `CandidateExited`.
5. Logs identify the source by SHA-256. The worker discards print output and exception messages. For repair, two fields of an error reply can encode an exception category and source line. The parent checks both against fixed bounds. Evaluator replay uses only saved actions. The [task prompt](../src/evaluator/prompts.py) uses fixed public text. The [search prompt](../src/search/model.py) adds the previous proposal and bounded trial feedback.

This design assumes trusted host code, dependencies and Linux kernel. Python introspection is possible inside the worker. Isolation relies on the operating system and the limited protocol. It does not cover kernel vulnerabilities or timing side channels. Keep generated files separate from the evaluator package and its imports.

## Run and replay

From the repository root, choose a **new output directory** for each run. Default evaluation uses both warm-ups with seeds 0 and 1.

```bash
uv run --locked python -m evaluator run --output runs/warmup --video
uv run --locked python -m evaluator replay runs/warmup
uv run --locked python -m evaluator run --policy rgbd-check --seeds 0 1 2 3 4 5 \
  --output runs/rgbd-check --video
uv run --locked python -m evaluator replay runs/rgbd-check
uv run --locked python -m evaluator replay runs/rgbd-check/StackPyramid-v1/0.json \
  --video runs/replay.mp4
```

For a quick check without rendering, use the joint-only path. This mode cannot record video.

```bash
uv run --locked python -m evaluator run --tasks StackCube-v1 --seeds 42 \
  --policy hold --physics-only --max-steps 5 --output runs/physics
uv run --locked python -m evaluator replay runs/physics
```

- `smoke` moves the wrist sideways and back while exercising the fingers. `hold` issues zero arm deltas and opens the gripper. Expect these diagnostic policies to time out on an unstacked scene.
- [`rgbd-check`](../src/evaluator/diagnostic.py) is a handwritten positive control. It estimates the top of each cube from base-camera color and depth, then moves the gripper using wrist-camera calibration and fixed robot geometry. It can miss grasps or dislodge a cube. It stays out of program search and benchmark scores.
- `summary.json` reports successes, attempt counts, stopping reasons, simulator steps and unique layout counts per task. The total wall time includes simulator setup and any video encoding.
- `<task>/<seed>.json` records settings, package versions, seed, outcome, timings, actions and SHA-256 digests. Keep these records on the evaluator side. A failed policy still counts as one attempt.
- `<task>/<seed>.mp4` shows the scene on the left and the base and wrist views on the right. It includes the reset and every executed control step. The recorder verifies the frame count before renaming a `.partial.mp4` file.
- Replay resets the task and executes only saved actions. It checks the initial layout, the public reset frame, exact simulator state after reset and every action, private milestones, episode length and native termination flags. Earlier schema 1 logs lack the public frame digest. A mismatch fails the command. For policy errors it can check only the executed prefix. Exact matches across different hardware or library versions are not assumed.

## Local evaluator check

These are warm-up diagnostics on an RTX 3060 Ti. Each row used a fresh policy per seed. The two policies produced matching initial state digests on their shared seeds. Every action replayed exactly in a separate process.

| Policy | Seeds | StackCube successes | StackPyramid successes | Actions replayed |
|---|---|---:|---:|---:|
| `smoke` | 0, 1 | 0/2 | 0/2 | 600 |
| `rgbd-check` | 0 through 5 | 6/6 | 2/6 | 1,432 |

For examples, inspect StackPyramid seed 0 for a success and seed 1 for a failure where all three cubes finish on the table. The other unsuccessful episodes also reached their native horizons. The RGB-D run took 20.5 seconds including video recording on this machine.

One earlier batch stopped with Vulkan `ErrorDeviceLost`. Running evaluations one at a time completed the full batch and replay. If rendering fails, treat the batch as incomplete. A finished run has a `summary.json`. Individual completed episodes remain replayable, and a new output directory keeps the original evidence intact.

## Evaluation contract

| Setting | ManiSkill | ToolHang and Three Piece Assembly D2 |
|---|---|---|
| Engine | ManiSkill 3.0.1 with SAPIEN 3.0.3, PhysX CPU at 100 Hz | robosuite 1.5.2 with MuJoCo 3.3.7 at 500 Hz |
| Controller | `panda_wristcam`, `pd_ee_delta_pose` | Panda, `OSC_POSE` |
| Cameras | Base and wrist, Vulkan minimal shader | `agentview` and `robot0_eye_in_hand`, EGL with offscreen multisampling disabled |
| Reset | Reconfigure every time with enhanced determinism | New environment per seed, reuse its renderer on reset |

Both simulators use 20 Hz control, seven normalized actions in [−1, 1] and two calibrated 256 × 256 RGB-D views. The warm-up horizons are 50 steps for StackCube and 250 for StackPyramid. Native success scores one and ends the attempt, including on the last allowed step. All other outcomes score zero. The [ToolHang adapter](../src/evaluator/toolhang.py) checks joint assembly and hanging separately from the native timeout.

A shorter `--max-steps` cap produces `step_limit`. Native time limits produce `truncated`. The evaluator separately reports unsuccessful termination, malformed actions, callback exceptions and per-action timeouts. The default `--policy-timeout` is 5 seconds. Simulator and recording failures propagate so an infrastructure problem cannot silently lower a policy score.

The Python API is [run_episode](../src/evaluator/rollout.py). Construct a new trusted callable for each episode. It receives an [Observation](../src/evaluator/policy.py) with copied joint positions and velocities, RGB, metric depth and OpenCV intrinsics and extrinsics. Return three translation deltas, three rotation commands and one gripper target. Positive gripper commands open the fingers. The evaluator withholds raw task extras, segmentation, ground-truth object poses, rewards, seeds and simulator handles.

Reserve `run_episode` for trusted callbacks. It runs on the Linux main thread, where a blocked native call may delay the timer. Use [run_candidate](../src/evaluator/sandbox.py) for candidate bytes. It keeps candidate execution in the child process while the parent enforces the deadline.

## Offline geometry check

This check renders the warm-up scenes in ManiSkill, so it needs the simulator and GPU. It makes no model calls. For a CPU-only introduction, use the [saved examples](CODE_TOUR.md#offline-checks).

```bash
uv run --locked python -m tests.audit_geometry
```

The [offline check](../tests/audit_geometry.py) compares estimates to private simulator poses at reset on development seeds 0 through 15. It prints only aggregate errors. The base camera provided 74 of 80 estimates. The wrist camera recovered the other six when the base view was insufficient. Yaw error accounts for the square top's fourfold symmetry.

| Task | Estimates | Wrist retries | Median / max center error | Median / max yaw error |
|---|---:|---:|---:|---:|
| StackCube | 32/32 | 5 | 0.77 / 4.54 mm | 2.03° / 16.62° |
| StackPyramid | 48/48 | 1 | 0.79 / 2.48 mm | 0.93° / 6.99° |

On StackCube seeds 0 through 5, the isolated example succeeded on five layouts with the base camera alone. The target was partially occluded on seed 3. Trying the wrist view recovered that layout and left the other five action sequences unchanged. The resulting six episodes replayed exactly across 231 actions. These checks use colored boxes of known size on a flat table. They measure warm-up sensor and control behavior and provide no evidence of autonomous discovery or performance on harder tasks.

## Tests

```bash
uv run --locked python -m pytest -q
uv run --locked python -m pytest -q -m sim
uv run --locked ruff check .
uv run --locked ruff format --check .
```

The first suite checks scoring, worker isolation, resource limits, public prompts, exact sensor payloads, geometry, pilot records and replay corruption without opening the simulator. [Search tests](../tests/test_search.py) reconstruct the recorded requests, validate the programs, check ranking and simulate interruptions without any API calls. The second suite runs both warm-ups and all four [selected hard tasks](#selected-benchmarks), including [Three Piece Assembly D2](../tests/test_assembly.py). It checks camera calibration, randomized layouts, motion, replay, video length, native horizons and the search driver. It also checks a real stack and a peg lift from untouched resets. Separate scoring fixtures test all 20 kit shapes and both ToolHang stages. Those fixtures never contribute to a run's score.

To check the transition between Vulkan and EGL on a headless machine, run the simulation suite with `DISPLAY` and `WAYLAND_DISPLAY` unset. The [regression test](../tests/test_hard_tasks.py) compares reset frames and states before and after switching simulators.

ManiSkill 3.0.1 emits a warning about the initial articulation pose while constructing StackPyramid. The integration tests check that the reset places the Panda base at its expected table position before the first action.
