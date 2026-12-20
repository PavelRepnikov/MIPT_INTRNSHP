# Robot motion planning

**[Search offline](index.html)** · [Full catalog](CATALOG.md) · [Project overview](PROJECT.md) · [Assignment PDF](test_task_evolve%20%283%29.pdf) · [Plan](PLAN.md)

DeepSeek proposes a program or its settings. The simulator tests the compiled program and the search chooses what to try next. To see the loop in action, [step through two StackCube attempts](stackcube.html). At command 44, the edited program opens its fingers. The parent is still positioning the cube.

**[Current research · Autonomous discovery](discovery/README.md).** DeepSeek writes its own controller, invents experiments and decides what to change after seeing the results. The [Russian guide](discovery/START_RU.md) explains what comes from the model and what we supply.

The [engineering reference for peg insertion](joint/grip/README.md) completed **1,982 of 2,048** fresh layouts. The previous timing winner solved 1,951 on the same starts. The new rule changes pickup only for large pegs or long reaches. [Walk through a gain](CODE_TOUR.md#8-choose-where-to-grip), [inspect a loss](joint/grip/index.html?mode=double&layout=188#caseDetail), [check the four pickup settings](joint/grip/index.html#fields) or [run the selected controller](joint/grip/REPRODUCTION.md#run-the-validation-choice-on-example-layouts).

In the [preceding experiment](rewind/README.md), numerical search found one movement that helped other programs insert a peg. On fresh layouts they went from **3 to 64 insertions in 640 attempts**. [Watch the recovery](rewind/index.html#examples) or [compare two programs on the same layout](rewind/index.html#contrast).

## Understand the code

1. **[Follow one edit from Python to motion](CODE_TOUR.md).** See what the robot observes, which function runs on each command and who decides whether the stack succeeded.
2. **[Read the evaluator contract](PROJECT.md#evaluation-contract)** and the [worker boundary](PROJECT.md#worker-boundary). See what a generated program can access and how the evaluator treats failures.
3. **[Trace a search](search/README.md).** Follow parent selection, feedback and ranking. The [repair rule](search/REPAIR.md) explains how the search chooses which function to change.
4. **[Compare studies](RESULTS.md).** Separate the early tests, the registered study and the follow-up experiments. The [matched search](joint/README.md#which-search-should-we-use) compares three ways of spending the same budget.
5. **[Follow the camera warning](CODE_TOUR.md#5-when-a-movement-takes-over).** Watch the arm pull back at command 44 and finish the insertion at command 60. [Try a case where it misses](rewind/index.html?case=2/334221528&move=22#examples).
6. **[Trace the peg search](CODE_TOUR.md#6-change-the-grip-and-alignment-together).** Follow 13 numbers from a model response to a robot motion. Then [see why the arm waited three commands](CODE_TOUR.md#7-follow-a-correction-before-the-push).
7. **[Choose a pickup](CODE_TOUR.md#8-choose-where-to-grip).** See how the search learned two cutoffs. The [calibration table](joint/grip/index.html#calibration) lets you compare all seven pickups.

## Explore the experiments

| Study | Findings | Interactive replay or analysis | Paper | Verification |
|---|---|---|---|---|
| Pickup selection | [The 2,048-layout test](joint/grip/README.md) | [Explore grips and matched replays](joint/grip/index.html) | [PDF](joint/grip/grip.pdf) | [Steps](joint/grip/REPRODUCTION.md) |
| Grip, alignment and timing | [Earlier studies](joint/README.md) | [Follow a search and watch the push](joint/index.html) | [PDF](joint/joint.pdf) | [Steps](joint/REPRODUCTION.md) |
| Recovery during insertion | [Which stalls were recoverable](rewind/README.md) | [Compare 32 movements on 40 stalls](rewind/index.html#branches) | [PDF](rewind/rewind.pdf) | [Steps](rewind/REPRODUCTION.md) |
| Branch-restricted repair | [When to apply a fix](guard/README.md) | [Compare guarded and unrestricted edits](guard/index.html) | [PDF](guard/branch.pdf) | [Steps](guard/REPRODUCTION.md) |
| Autonomous failure repair | [Which errors cleared](recovery/README.md) | [Inspect edits and motions](recovery/index.html) | [PDF](recovery/repair.pdf) | [Steps](recovery/REPRODUCTION.md) |
| Search allocation | [When to keep editing](quartet/README.md) | [Compare groups of four](quartet/index.html) | [PDF](quartet/quartets.pdf) | [Steps](quartet/REPRODUCTION.md) |
| Wrist camera feedback | [Peg insertion pilot](wrist/README.md) | [Inspect the camera readings](wrist/index.html) | [PDF](wrist/pilot.pdf) | [Steps](wrist/REPRODUCTION.md) |
| Main study | [Transfer to new layouts](report/README.md) | [Browse 325 searches](report/results/index.html) | [PDF](report/final.pdf) | [Steps](report/REPRODUCTION.md) |
| Development | [Changing the grasp](experiments/MECHANISM.md) | [Compare paired edits](experiments/results/discovery/paired/index.html) | [PDF](report/development.pdf) | [Manager](experiments/README.md) |

The [full catalog](CATALOG.md) also lists the individual diagnostics, study plans, review instructions, paper sources and remaining viewers.

## Run or review the project

- **Get started** with [installation](PROJECT.md#install), the [local evaluator check](PROJECT.md#local-evaluator-check) and [tests](PROJECT.md#tests).
- **Run a search** using the [experiment manager](experiments/README.md). Read about [parallel scene collection](collection/README.md) and [the registered study runner](study/README.md).
- **Check the design** against the [protocol](PROTOCOL.md), [power analysis](study/POWER.md), [preflight review](PREFLIGHT.md) and [deviations](study/DEVIATIONS.md).
- **Read the background** in the [literature review](references/REVIEW.md), [bibliography](references/README.md), [hard-task pilot](benchmarks/PILOT.md) and [assembly benchmark](benchmarks/ASSEMBLY.md).

## Use this folder offline

Open `docs/index.html` in a browser from your checkout. Press `/` to search the text of the guides or look up a paper or viewer by title or file name. Press `Esc` to clear the search. You can also open any Markdown file directly.

The reader and recorded examples work without a server, GPU or model key. The [references folder](references/) holds any papers downloaded locally. Git excludes those third-party PDFs. The bibliography links to their public sources.

Run example commands from the **repository root**. Links to source code, raw data and experiment archives can point outside `docs/`. The copies preserve the original command paths. Build the papers using the verification instructions for each study, which also generate the figures and data used by the TeX files.

## Keep the copies current

Edit the original document beside its code. For example, edit `guard/RESULTS.md` to update `docs/guard/RESULTS.md`. The root `README.md` appears here as `PROJECT.md`. This guide, the code tour, the study protocol, the preflight review, the results overview and the StackCube comparison live directly in `docs/`. The registered protocol must retain its original bytes.

The [sync script](../scripts/sync_docs.py) uses Python 3, Git and `cmark-gfm` with its GitHub Markdown extensions. These tools are only needed to rebuild or check the library. Stage new documents with `git add` so the script can discover them. After editing a guide or [downloading the papers](references/README.md), run these commands from the repository root.

```sh
python3 scripts/sync_docs.py
python3 scripts/sync_docs.py --check
```

The first command updates the copies, catalog and browser reader. The second reports missing, changed or obsolete copies without writing files. Review obsolete paths before removing them. The script leaves the originals and the experiment records in place.
