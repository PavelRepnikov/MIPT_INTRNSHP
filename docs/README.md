# Robot motion planning

**[Search offline](index.html)** · [Full catalog](CATALOG.md) · [Project overview](PROJECT.md) · [Assignment PDF](test_task_evolve%20%283%29.pdf) · [Plan](PLAN.md)

**[С чего начать](START_HERE.md)** · [Пятый пилот](contrast/README.md) · [Код и видео](contrast/index.html) · [Разбор действий](contrast/OBSERVATIONS_RU.md) · [Проверка результатов](contrast/ANALYSIS_RU.md) · [Перенос между задачами](contrast/TRANSFER_RU.md) · [Воспроизведение](contrast/REPRODUCTION.md)

The [fifth pilot](contrast/contrast.pdf) let DeepSeek decide how to measure its own edits. Both sampling rules scored **0/1,280** on two tasks. [Follow a mistaken grasp](contrast/index.html?case=7&v=D.0&phase=fork&i=3#hand) from the fingers to the next model input. [Compare two variants](contrast/index.html?pair=23&frame=77#film) and [repeat on the next scene](contrast/index.html?pair=24&frame=58#film). Their reports stay the same while physical progress switches sides.

[Что захватили на шаге 174](contrast/index.html?case=7&v=D.0&phase=fork&i=3&step=174#goal) · [Сравнение задач](contrast/index.html#transfer) · [Почему робот не отпустил крышку](contrast/index.html?case=6&v=G.0&phase=test&i=38&step=320#goal) · [Что вернула камера](contrast/index.html?case=1&slot=47#sense) · [Три варианта обратной связи](contrast/TELEMETRY_RU.md)

[Четвёртый пилот](retention/README.md) · [Код и видео](retention/index.html) · [Опыт для DeepSeek](retention/index.html#feedback) · [Разбор действий](retention/OBSERVATIONS_RU.md) · [Повторить измерения](retention/REPRODUCTION.md)

The [fourth pilot](retention/retention.pdf) tests which earlier program to recommend when the robot has learned to lift a part. Ten paired searches and 60 model calls gave **0/1,280 completions for both rules**. [Watch the robot lose an earlier placement](retention/index.html?clip=14&frame=164#films), [see a prediction that failed](retention/index.html?case=3&repeat=2&letter=F#programs) or [compare the two test winners](retention/index.html?case=5&repeat=2&metric=next#test). Both winners in that example had the same prompt.

The [third pilot](intent/intent.pdf) compared checking a motion forecast against an equally long recap. DeepSeek wrote the controller and predicted the change. Six forecasts held again on selection layouts. Only one variant increased target lifts compared with its control. Both arms finished **0/768** test assignments. [Compare two runs of the same program](intent/index.html?clip=7&frame=20#watch), [inspect a missed correction](intent/index.html?clip=15&frame=45#watch) or [check the distances to the goal](intent/index.html#conditions).

[Помогают ли гипотезы](lessons/README.md) · [Интерактивная проверка](lessons/index.html) · [Разбор действий](lessons/OBSERVATIONS_RU.md) · [Что взять из новых статей](references/DISCOVERY_RU.md)

The [second pilot](lessons/lessons.pdf) repeated the search three times on peg insertion and three-piece assembly. Both arms received the same Kits observations. The reviewed hypotheses yielded 0 of 768 held-out assignments. A factual summary of identical token length yielded 2 of 768. Both wins came from a single assembly program. [Watch the first test success](lessons/index.html?clip=4&frame=359#watch), [inspect a proposed change that affected the wrong action](lessons/index.html?clip=1&frame=10#watch) or [verify the results](lessons/REPRODUCTION.md).

**[Open the first discovery pilot](discovery/index.html)** · [Три примера](START_HERE.md) · [Объяснение на русском](discovery/START_RU.md) · [Research paper](discovery/discovery.pdf) · [Verify the pilot](discovery/REPRODUCTION.md)

DeepSeek chose the whole algorithm, designed variants and rewrote its own code after simulation. With access to other tasks' experiments, its programs solved **20 of 512 new starts**. With only local experience they solved **4**. Most of the difference came from assembly. One search fork per task leaves open whether the model actually transferred an idea.

Follow the [first assembly](discovery/index.html?task=assembly&arm=transfer&turn=9&v=0&i=3&panel=train&scene=3&frame=791#replay), inspect [a recovery attempt](discovery/index.html?task=kits&arm=local&turn=10&v=1&panel=retry&scene=53&frame=30#replay) or trace the [full loop in code](CODE_TOUR.md#9-let-the-model-choose-the-whole-algorithm). For a short example from the original warm-ups, [step through two StackCube attempts](stackcube.html).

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
8. **[Test a claim against actions](CODE_TOUR.md#10-follow-one-claim-into-a-robot-command).** Read the source, the model's experiment and the commands that reached the arm.

## Explore the experiments

| Study | Findings | Interactive replay or analysis | Paper | Verification |
|---|---|---|---|---|
| Cross-task hypotheses | [Three pairs per task](lessons/README.md) | [Follow the model from claim to action](lessons/index.html) | [PDF](lessons/lessons.pdf) | [Steps](lessons/REPRODUCTION.md) |
| Autonomous discovery | [Four tasks, 60 requests](discovery/README.md) | [Read the code and watch matched attempts](discovery/index.html) | [PDF](discovery/discovery.pdf) | [Steps](discovery/REPRODUCTION.md) |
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
- **Plan another search** in the [offline planner](discovery/index.html#plan) and [compare repetitions](discovery/LAB_RU.md) with one overall request limit.
- **Run a structured search** using the [experiment manager](experiments/README.md). Read about [parallel scene collection](collection/README.md) and [the registered study runner](study/README.md).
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
