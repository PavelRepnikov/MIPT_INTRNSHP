# Каталог документации

[С чего начать](README.md) · [Поиск по тексту без сети](index.html)

Здесь собраны руководства, журналы экспериментов, статьи и исходники TeX. Ссылки на внешние публикации есть в [библиографии](references/README.md).

[Как читать результаты](#как-читать-результаты) · [Автономные пилоты](#автономные-пилоты) · [01 · Самостоятельный поиск](#01--самостоятельный-поиск) · [02 · Перенос гипотез](#02--перенос-гипотез) · [03 · Прогноз движения](#03--прогноз-движения) · [04 · Сохранение навыка](#04--сохранение-навыка) · [05 · Самопроверка и парные примеры](#05--самопроверка-и-парные-примеры) · [Инженерные эксперименты](#инженерные-эксперименты) · [Основное исследование](#основное-исследование) · [Код и инфраструктура](#код-и-инфраструктура) · [Примеры программ](#примеры-программ) · [Тесты](#тесты) · [Инструменты проекта](#инструменты-проекта) · [Поиск программ](#поиск-программ) · [Задачи](#задачи) · [Разработка и сравнения](#разработка-и-сравнения) · [Параллельное исполнение](#параллельное-исполнение) · [План и регистрация](#план-и-регистрация) · [Основное исследование и анализ](#основное-исследование-и-анализ) · [Камера на кисти](#камера-на-кисти) · [Распределение бюджета](#распределение-бюджета) · [Самостоятельное исправление](#самостоятельное-исправление) · [Правка одной ветки](#правка-одной-ветки) · [Восстановление при вставке](#восстановление-при-вставке) · [Захват и выравнивание](#захват-и-выравнивание) · [Перенос между задачами](#перенос-между-задачами) · [Литература](#литература)

## Как читать результаты

- [Документация проекта](README.md) · `README.md`
- [Результаты простыми словами](RESULTS_RU.md) · `RESULTS_RU.md`
- [Сравнить методы на одних сценах](results.html) · `results.html`
- [Один пример по шагам](START_HERE.md) · `START_HERE.md`
- [Как проверить и воспроизвести результат](REPRODUCE.md) · `REPRODUCE.md`
- [Карта проекта](STRUCTURE.md) · `STRUCTURE.md`
- [Как отправить полную историю на GitHub](GITHUB.md) · `GITHUB.md`
- [О проекте](PROJECT.md) · `PROJECT.md`
- [Как программа управляет роботом (EN)](CODE_TOUR.md) · `CODE_TOUR.md`
- [Полное техническое руководство](DEVELOPMENT.md) · `DEVELOPMENT.md`
- [План и ход исследования](PLAN.md) · `PLAN.md`
- [Проверка окружения (EN)](PREFLIGHT.md) · `PREFLIGHT.md`
- [Протокол исследования (EN)](PROTOCOL.md) · `PROTOCOL.md`
- [Подробные результаты (EN)](RESULTS.md) · `RESULTS.md`
- [StackCube · Two programs on layout 3](stackcube.html) · `stackcube.html`

## Автономные пилоты

- [Пять автономных пилотов](pilots/README.md) · `pilots/README.md`

## 01 · Самостоятельный поиск

- [Can DeepSeek discover a robot controller from scratch?](pilots/discovery/README.md) · `pilots/discovery/README.md`
- [Does the assembly stay together?](pilots/discovery/ASSEMBLY_CHECK.md) · `pilots/discovery/ASSEMBLY_CHECK.md`
- [Can repeated misses hide physical progress?](pilots/discovery/BLIND_SPOTS.md) · `pilots/discovery/BLIND_SPOTS.md`
- [Can the saved controllers produce the same motions again?](pilots/discovery/CLOSED_LOOP.md) · `pilots/discovery/CLOSED_LOOP.md`
- [Какая строка программы управляла рукой](pilots/discovery/EXECUTION_RU.md) · `pilots/discovery/EXECUTION_RU.md`
- [Как запустить самостоятельный поиск](pilots/discovery/LAB_RU.md) · `pilots/discovery/LAB_RU.md`
- [Can a controller use code from a different task?](pilots/discovery/LIBRARY.md) · `pilots/discovery/LIBRARY.md`
- [Checks on what the agent discovered](pilots/discovery/OBSERVATIONS.md) · `pilots/discovery/OBSERVATIONS.md`
- [Protocol for the first autonomous controller pilot](pilots/discovery/PROTOCOL.md) · `pilots/discovery/PROTOCOL.md`
- [Does the program obtain a target after the first image?](pilots/discovery/REMEASURE.md) · `pilots/discovery/REMEASURE.md`
- [Reproduce the autonomous discovery pilot](pilots/discovery/REPRODUCTION.md) · `pilots/discovery/REPRODUCTION.md`
- [Which public estimates are available at reset?](pilots/discovery/SENSOR_CHECK.md) · `pilots/discovery/SENSOR_CHECK.md`
- [Как DeepSeek искала программу управления роботом](pilots/discovery/START_RU.md) · `pilots/discovery/START_RU.md`
- [Which readings did the model lose?](pilots/discovery/TRACE_CHECK.md) · `pilots/discovery/TRACE_CHECK.md`
- [Could the literal comparison miss an adaptation?](pilots/discovery/TRANSFER_CHECK.md) · `pilots/discovery/TRANSFER_CHECK.md`
- [Does Seeing Other Tasks Help a Robot Coding Agent?](pilots/discovery/discovery.pdf) · `pilots/discovery/discovery.pdf`
- [Paper source](pilots/discovery/discovery.tex) · `pilots/discovery/discovery.tex`
- [Как DeepSeek ищет программу для робота](pilots/discovery/index.html) · `pilots/discovery/index.html`

## 02 · Перенос гипотез

- [Помогает ли перенос гипотез между задачами?](pilots/lessons/README.md) · `pilots/lessons/README.md`
- [Что DeepSeek придумала сама и где разошлись слова и действия](pilots/lessons/OBSERVATIONS_RU.md) · `pilots/lessons/OBSERVATIONS_RU.md`
- [Пилот по переносу проверяемых гипотез между задачами](pilots/lessons/PROTOCOL.md) · `pilots/lessons/PROTOCOL.md`
- [Как проверяются повторы в симуляторе](pilots/lessons/REPLAY_RU.md) · `pilots/lessons/REPLAY_RU.md`
- [Как воспроизвести исследование переноса из Kits](pilots/lessons/REPRODUCTION.md) · `pilots/lessons/REPRODUCTION.md`
- [Проверка внезапных остановок программ сборки](pilots/lessons/RUNTIME_RU.md) · `pilots/lessons/RUNTIME_RU.md`
- [Какая альтернатива остаётся при нулевом счёте](pilots/lessons/TIES_RU.md) · `pilots/lessons/TIES_RU.md`
- [Чужие гипотезы · Как DeepSeek учится управлять роботом](pilots/lessons/index.html) · `pilots/lessons/index.html`
- [Can a Robot Coding Agent Transfer a Hypothesis?](pilots/lessons/lessons.pdf) · `pilots/lessons/lessons.pdf`
- [Paper source](pilots/lessons/lessons.tex) · `pilots/lessons/lessons.tex`

## 03 · Прогноз движения

- [Стал ли робот чаще решать задачу после проверки прогноза DeepSeek?](pilots/intent/README.md) · `pilots/intent/README.md`
- [Влияет ли выбор ядра на остановку программы?](pilots/intent/AFFINITY_RU.md) · `pilots/intent/AFFINITY_RU.md`
- [Перенос правила выбора на четыре задачи из двух архивов](pilots/intent/ARCHIVES_RU.md) · `pilots/intent/ARCHIVES_RU.md`
- [Какие условия успеха оставались невыполненными?](pilots/intent/CONDITIONS_RU.md) · `pilots/intent/CONDITIONS_RU.md`
- [Когда робот опровергает комментарий DeepSeek](pilots/intent/OBSERVATIONS_RU.md) · `pilots/intent/OBSERVATIONS_RU.md`
- [Предварительный план третьего пилота](pilots/intent/PROTOCOL.md) · `pilots/intent/PROTOCOL.md`
- [Как проверим движение и воспроизводимость](pilots/intent/REPLAY_RU.md) · `pilots/intent/REPLAY_RU.md`
- [Как перепроверить опыт с прогнозом движения](pilots/intent/REPRODUCTION.md) · `pilots/intent/REPRODUCTION.md`
- [Проверка остановок изолированного процесса](pilots/intent/RUNTIME_RU.md) · `pilots/intent/RUNTIME_RU.md`
- [Можно ли узнать о подъёме предмета по движению руки?](pilots/intent/SIGNALS_RU.md) · `pilots/intent/SIGNALS_RU.md`
- [Прогноз и движение · DeepSeek в симуляторе](pilots/intent/index.html) · `pilots/intent/index.html`
- [Does Checking a Robot Program’s Motion Forecast Help It Solve the Task?](pilots/intent/intent.pdf) · `pilots/intent/intent.pdf`
- [Paper source](pilots/intent/intent.tex) · `pilots/intent/intent.tex`

## 04 · Сохранение навыка

- [Какую программу стоит дорабатывать после неудачи?](pilots/retention/README.md) · `pilots/retention/README.md`
- [Как проверять влияние рекомендации](pilots/retention/ANALYSIS_RU.md) · `pilots/retention/ANALYSIS_RU.md`
- [Что меняется, если показывать родителя со всеми вариантами?](pilots/retention/FAMILY_RU.md) · `pilots/retention/FAMILY_RU.md`
- [Что из опыта действительно дошло до следующего запроса?](pilots/retention/FEEDBACK_RU.md) · `pilots/retention/FEEDBACK_RU.md`
- [Как на отбор могла повлиять остановка процесса](pilots/retention/INTERRUPTION_RU.md) · `pilots/retention/INTERRUPTION_RU.md`
- [Проверка сбоя при отсутствии цели](pilots/retention/MISSING_RU.md) · `pilots/retention/MISSING_RU.md`
- [Что придумала DeepSeek и что получилось у робота](pilots/retention/OBSERVATIONS_RU.md) · `pilots/retention/OBSERVATIONS_RU.md`
- [Четвёртый пилот. Что даёт рекомендация сохранить навык](pilots/retention/PROTOCOL.md) · `pilots/retention/PROTOCOL.md`
- [Можно ли показать парные примеры в том же бюджете?](pilots/retention/REPACK_RU.md) · `pilots/retention/REPACK_RU.md`
- [Проверка воспроизводимости программ](pilots/retention/REPLAY_RU.md) · `pilots/retention/REPLAY_RU.md`
- [Как воспроизвести четвёртый пилот](pilots/retention/REPRODUCTION.md) · `pilots/retention/REPRODUCTION.md`
- [Работает ли предложенная DeepSeek повторная попытка?](pilots/retention/RETRY_RU.md) · `pilots/retention/RETRY_RU.md`
- [Может ли модель отличить полезное изменение V?](pilots/retention/VARIANTS_RU.md) · `pilots/retention/VARIANTS_RU.md`
- [Удержание навыка · Четвёртый пилот DeepSeek](pilots/retention/index.html) · `pilots/retention/index.html`
- [Which Failed Robot Program Should an Agent Revise?](pilots/retention/retention.pdf) · `pilots/retention/retention.pdf`
- [Paper source](pilots/retention/retention.tex) · `pilots/retention/retention.tex`

## 05 · Самопроверка и парные примеры

- [Может ли DeepSeek понять, сработала ли её правка?](pilots/contrast/README.md) · `pilots/contrast/README.md`
- [Что показал пятый пилот](pilots/contrast/ANALYSIS_RU.md) · `pilots/contrast/ANALYSIS_RU.md`
- [Проверка переноса сведений о подъёме между задачами](pilots/contrast/DECODE_RU.md) · `pilots/contrast/DECODE_RU.md`
- [Что было видно через десять команд после отметки](pilots/contrast/DELAY_RU.md) · `pilots/contrast/DELAY_RU.md`
- [Заметит ли самопроверка различие между двумя вариантами одной программы?](pilots/contrast/DISCRIMINATION_RU.md) · `pilots/contrast/DISCRIMINATION_RU.md`
- [Как честно сравнить показания в разные моменты](pilots/contrast/INTERVALS_RU.md) · `pilots/contrast/INTERVALS_RU.md`
- [Что DeepSeek поняла правильно и в чём ошиблась](pilots/contrast/OBSERVATIONS_RU.md) · `pilots/contrast/OBSERVATIONS_RU.md`
- [Можно ли доверить модели выбор V при ничьей?](pilots/contrast/PREFERENCE_RU.md) · `pilots/contrast/PREFERENCE_RU.md`
- [Пилот 5 · Сравнение примеров на общей сцене](pilots/contrast/PROTOCOL.md) · `pilots/contrast/PROTOCOL.md`
- [Почему повторное измерение штифта возвращает пустой ответ?](pilots/contrast/REFIT_RU.md) · `pilots/contrast/REFIT_RU.md`
- [Как проверяем, что случилось с программой](pilots/contrast/REPLAY_RU.md) · `pilots/contrast/REPLAY_RU.md`
- [Как воспроизвести пятый пилот](pilots/contrast/REPRODUCTION.md) · `pilots/contrast/REPRODUCTION.md`
- [Что следующая версия агента могла бы узнать об исполнении кода](pilots/contrast/TELEMETRY_RU.md) · `pilots/contrast/TELEMETRY_RU.md`
- [Можно ли узнать по движению кисти, что поднялась нужная деталь?](pilots/contrast/TRANSFER_RU.md) · `pilots/contrast/TRANSFER_RU.md`
- [Can a Robot Program Tell When Its Own Edit Worked?](pilots/contrast/contrast.pdf) · `pilots/contrast/contrast.pdf`
- [Paper source](pilots/contrast/contrast.tex) · `pilots/contrast/contrast.tex`
- [Что меняют парные примеры? · Пилот 05](pilots/contrast/index.html) · `pilots/contrast/index.html`

## Инженерные эксперименты

- [Инженерные эксперименты](engineering/README.md) · `engineering/README.md`

## Основное исследование

- [Первоначальное исследование и его продолжение](studies/README.md) · `studies/README.md`

## Код и инфраструктура

- [Как исполняется программа робота](src/README.md) · `src/README.md`

## Примеры программ

- [Три примера программы управления](examples/README.md) · `examples/README.md`

## Тесты

- [Что проверяют тесты](tests/README.md) · `tests/README.md`

## Инструменты проекта

- [Инструменты проекта](scripts/README.md) · `scripts/README.md`

## Поиск программ

- [Evolving robot programs with DeepSeek](src/search/README.md) · `src/search/README.md`
- [Which function should change after a failed placement?](src/search/REPAIR.md) · `src/search/REPAIR.md`

## Задачи

- [Какие задачи решает робот](benchmarks/README.md) · `benchmarks/README.md`
- [MimicGen Three Piece Assembly D2](benchmarks/ASSEMBLY.md) · `benchmarks/ASSEMBLY.md`
- [Hard-task development pilot](benchmarks/PILOT.md) · `benchmarks/PILOT.md`

## Разработка и сравнения

- [Research experiment manager](studies/experiments/README.md) · `studies/experiments/README.md`
- [Measuring a grip before the object moves](studies/experiments/ATTACHMENT.md) · `studies/experiments/ATTACHMENT.md`
- [Which single change helps?](studies/experiments/EDITS.md) · `studies/experiments/EDITS.md`
- [When to measure peg clearance](studies/experiments/ENTRY.md) · `studies/experiments/ENTRY.md`
- [When should a search reconsider the grip?](studies/experiments/EXPLORATION.md) · `studies/experiments/EXPLORATION.md`
- [Step 7 · Can autonomous searches supply parents for paired edits?](studies/experiments/FEASIBILITY.md) · `studies/experiments/FEASIBILITY.md`
- [Step 7 sampling plan](studies/experiments/FEASIBILITY_PLAN.md) · `studies/experiments/FEASIBILITY_PLAN.md`
- [Which grip did the model execute?](studies/experiments/GRIP_AUDIT.md) · `studies/experiments/GRIP_AUDIT.md`
- [A grip that leaves room for the wrist camera](studies/experiments/HOUSING.md) · `studies/experiments/HOUSING.md`
- [Can sensor evidence choose the right edit?](studies/experiments/MECHANISM.md) · `studies/experiments/MECHANISM.md`
- [Step 8 · Testing whether a grasp edit helps](studies/experiments/MECHANISM_PLAN.md) · `studies/experiments/MECHANISM_PLAN.md`
- [Do the recommended edits help a local search?](studies/experiments/NUMERIC.md) · `studies/experiments/NUMERIC.md`
- [Step 7 on kits and the two assembly tasks](studies/experiments/OBJECTS.md) · `studies/experiments/OBJECTS.md`
- [Measuring the opening again after pickup](studies/experiments/REOBSERVATION.md) · `studies/experiments/REOBSERVATION.md`
- [Estimating a partially hidden square opening](studies/experiments/SQUARE.md) · `studies/experiments/SQUARE.md`
- [Do the gains from autonomous search transfer?](studies/experiments/TRANSFER.md) · `studies/experiments/TRANSFER.md`
- [Do changes in the search leader carry over to other layouts?](studies/experiments/TRANSFER_PLAN.md) · `studies/experiments/TRANSFER_PLAN.md`
- [Development runs](studies/experiments/results/development.html) · `studies/experiments/results/development.html`
- [Did the insert fit? · Three Piece Assembly D2](studies/experiments/results/discovery/assembly.html) · `studies/experiments/results/discovery/assembly.html`
- [Autonomous discovery runs](studies/experiments/results/discovery/searches.html) · `studies/experiments/results/discovery/searches.html`
- [Peg insertion · Transfer across layouts](studies/experiments/results/transfer/index.html) · `studies/experiments/results/transfer/index.html`
- [Peg insertion · Discovery replay](studies/experiments/results/discovery/insertions/index.html) · `studies/experiments/results/discovery/insertions/index.html`
- [Grasp or placement? · Paired peg edits](studies/experiments/results/discovery/paired/index.html) · `studies/experiments/results/discovery/paired/index.html`

## Параллельное исполнение

- [Collect independent scenes in parallel](src/collection/README.md) · `src/collection/README.md`

## План и регистрация

- [Running the registered autonomous study](studies/study/README.md) · `studies/study/README.md`
- [Deviations from the registered study](studies/study/DEVIATIONS.md) · `studies/study/DEVIATIONS.md`
- [Decisions before the Step 9 power calculation](studies/study/PLANNING.md) · `studies/study/PLANNING.md`
- [How much can the study tell us?](studies/study/POWER.md) · `studies/study/POWER.md`

## Основное исследование и анализ

- [Which Robot Programs Transfer?](studies/report/README.md) · `studies/report/README.md`
- [After three programs, should the agent edit or keep sampling?](studies/report/branch/README.md) · `studies/report/branch/README.md`
- [Can public feedback distinguish the frame from the wrench?](studies/report/cues/README.md) · `studies/report/cues/README.md`
- [Is one correction per program enough?](studies/report/feedback/README.md) · `studies/report/feedback/README.md`
- [How many searches and how many starts?](studies/report/next/README.md) · `studies/report/next/README.md`
- [Do the selected programs transfer to new starts?](studies/report/portability/README.md) · `studies/report/portability/README.md`
- [Is a stronger program already in the search?](studies/report/race/README.md) · `studies/report/race/README.md`
- [Can sensor evidence pick a better program from the same search?](studies/report/ranking/README.md) · `studies/report/ranking/README.md`
- [Which camera measurement matters at insertion?](studies/report/refit/README.md) · `studies/report/refit/README.md`
- [Registered results and original evidence](studies/report/results/README.md) · `studies/report/results/README.md`
- [Can an autonomous search supply its own backup?](studies/report/routing/README.md) · `studies/report/routing/README.md`
- [Which generated programs benefit from measuring the held peg?](studies/report/uptake/README.md) · `studies/report/uptake/README.md`
- [Which selected programs could fail before moving?](studies/report/FRAMES.md) · `studies/report/FRAMES.md`
- [What to change in the next autonomous search](studies/report/IMPROVEMENTS.md) · `studies/report/IMPROVEMENTS.md`
- [Coordinate correction to the offline camera check](studies/report/KIT_AXES.md) · `studies/report/KIT_AXES.md`
- [Is the missing socket present in the measured geometry?](studies/report/KIT_DIAGNOSIS.md) · `studies/report/KIT_DIAGNOSIS.md`
- [What the wrist image adds at placement](studies/report/PEG_RESULTS.md) · `studies/report/PEG_RESULTS.md`
- [Would a coding agent get useful evidence about the peg at placement?](studies/report/PEG_SIGNAL.md) · `studies/report/PEG_SIGNAL.md`
- [How often does a search get stuck on one proposal?](studies/report/REPAIRS.md) · `studies/report/REPAIRS.md`
- [Verify the autonomous study](studies/report/REPRODUCTION.md) · `studies/report/REPRODUCTION.md`
- [Does the frame stay in the gripper?](studies/report/TOOL_LIFTS.md) · `studies/report/TOOL_LIFTS.md`
- [ToolHang has two separate gaps before assembly](studies/report/TOOL_RESULTS.md) · `studies/report/TOOL_RESULTS.md`
- [When Should a Robot Planner Change Its Grasp?](studies/report/development.pdf) · `studies/report/development.pdf`
- [Which Robot Programs Transfer?](studies/report/final.pdf) · `studies/report/final.pdf`
- [Paper source](studies/report/final.tex) · `studies/report/final.tex`
- [Paper source](studies/report/study.tex) · `studies/report/study.tex`
- [Which searches should get seven more edits?](studies/report/branch/RESULTS.md) · `studies/report/branch/RESULTS.md`
- [Which ToolHang search trajectories are shown?](studies/report/cues/CASES.md) · `studies/report/cues/CASES.md`
- [Can the agent tell when it is carrying the frame?](studies/report/cues/RESULTS.md) · `studies/report/cues/RESULTS.md`
- [Can the robot see what it lifted?](studies/report/cues/index.html) · `studies/report/cues/index.html`
- [Give the agent evidence of changing grip error](studies/report/feedback/RESULTS.md) · `studies/report/feedback/RESULTS.md`
- [More independent searches or more starts per selection?](studies/report/next/RESULTS.md) · `studies/report/next/RESULTS.md`
- [Do wider validation choices work on new starts?](studies/report/portability/RESULTS.md) · `studies/report/portability/RESULTS.md`
- [Does the validation result depend on which layouts come first?](studies/report/race/ORDER.md) · `studies/report/race/ORDER.md`
- [Which generated programs did validation miss?](studies/report/race/RESULTS.md) · `studies/report/race/RESULTS.md`
- [Which robot programs did validation miss?](studies/report/race/index.html) · `studies/report/race/index.html`
- [Which changes should the videos show?](studies/report/refit/CASES.md) · `studies/report/refit/CASES.md`
- [Which observation changed the insertion?](studies/report/refit/RESULTS.md) · `studies/report/refit/RESULTS.md`
- [Peg insertion · A measured pose in the hand](studies/report/refit/index.html) · `studies/report/refit/index.html`
- [Which robot programs transfer? · Paired search results](studies/report/results/index.html) · `studies/report/results/index.html`
- [Avoiding a first-command error did not produce a new kit solution](studies/report/routing/RESULTS.md) · `studies/report/routing/RESULTS.md`
- [Which generated programs used a new estimate of the peg?](studies/report/uptake/RESULTS.md) · `studies/report/uptake/RESULTS.md`
- [How many robot searches and how many starts?](studies/report/next/results/index.html) · `studies/report/next/results/index.html`

## Камера на кисти

- [Can camera feedback improve autonomous peg insertion?](engineering/wrist/README.md) · `engineering/wrist/README.md`
- [How often would we deploy a useful program?](engineering/wrist/planning/README.md) · `engineering/wrist/planning/README.md`
- [Which repair attempts were worth another slot?](engineering/wrist/retries/README.md) · `engineering/wrist/retries/README.md`
- [Which runs will be shown?](engineering/wrist/EXAMPLES.md) · `engineering/wrist/EXAMPLES.md`
- [Recovering a rejected duplicate for the static code count](engineering/wrist/EXPORT.md) · `engineering/wrist/EXPORT.md`
- [Collection and analysis notes](engineering/wrist/NOTES.md) · `engineering/wrist/NOTES.md`
- [Can a coding agent discover a correction from its own wrist camera?](engineering/wrist/PROTOCOL.md) · `engineering/wrist/PROTOCOL.md`
- [Verify the peg feedback pilot](engineering/wrist/REPRODUCTION.md) · `engineering/wrist/REPRODUCTION.md`
- [What the peg experiments tell us](engineering/wrist/RESULTS.md) · `engineering/wrist/RESULTS.md`
- [From camera feedback to code · Peg insertion study](engineering/wrist/index.html) · `engineering/wrist/index.html`
- [Can a Coding Agent Use Camera Feedback to Improve Peg Insertion?](engineering/wrist/pilot.pdf) · `engineering/wrist/pilot.pdf`
- [Paper source](engineering/wrist/pilot.tex) · `engineering/wrist/pilot.tex`
- [Does the founder rule work in new searches?](engineering/wrist/allocation/PLAN.md) · `engineering/wrist/allocation/PLAN.md`
- [Which searches discovered useful corrections before selection?](engineering/wrist/archive/PLAN.md) · `engineering/wrist/archive/PLAN.md`
- [Selecting one program from several searches](engineering/wrist/deployment/METHOD.md) · `engineering/wrist/deployment/METHOD.md`
- [Can an editing decision and a validation score work together?](engineering/wrist/deployment/PLAN.md) · `engineering/wrist/deployment/PLAN.md`
- [Which placement decisions can we attribute to a changed request?](engineering/wrist/detail/PLAN.md) · `engineering/wrist/detail/PLAN.md`
- [Where did the peg stop?](engineering/wrist/geometry/PLAN.md) · `engineering/wrist/geometry/PLAN.md`
- [Would the coding agent ever see a useful warning?](engineering/wrist/opportunity/PLAN.md) · `engineering/wrist/opportunity/PLAN.md`
- [Can validation identify a useful program among independent searches?](engineering/wrist/pooling/PLAN.md) · `engineering/wrist/pooling/PLAN.md`
- [Can public observations distinguish attempted advance from actual progress?](engineering/wrist/progress/PLAN.md) · `engineering/wrist/progress/PLAN.md`
- [When an insertion reaches the opening and stops](engineering/wrist/progress/RESULTS.md) · `engineering/wrist/progress/RESULTS.md`
- [Reconstruct the camera reading, then rerun the programs](engineering/wrist/replication/PLAN.md) · `engineering/wrist/replication/PLAN.md`
- [Does the same validation budget recognize more discoveries?](engineering/wrist/screening/PLAN.md) · `engineering/wrist/screening/PLAN.md`
- [Can repeated tip measurements recover movement the tool center misses?](engineering/wrist/trajectory/PLAN.md) · `engineering/wrist/trajectory/PLAN.md`

## Распределение бюджета

- [When should a robot coding agent keep editing?](engineering/quartet/README.md) · `engineering/quartet/README.md`
- [Can a narrow interval miss a rare discovery?](engineering/quartet/calibration/README.md) · `engineering/quartet/calibration/README.md`
- [Which complete programs would a shorter target put at risk?](engineering/quartet/drafts/README.md) · `engineering/quartet/drafts/README.md`
- [Can a clean installation reproduce the held-out results?](engineering/quartet/verification/README.md) · `engineering/quartet/verification/README.md`
- [Which selected programs raise exceptions?](engineering/quartet/verification/inspection/README.md) · `engineering/quartet/verification/inspection/README.md`
- [Which decisions account for the difference?](engineering/quartet/DIAGNOSTICS.md) · `engineering/quartet/DIAGNOSTICS.md`
- [Two checks after the replication](engineering/quartet/FOLLOWUP.md) · `engineering/quartet/FOLLOWUP.md`
- [Can a drafting instruction recover lost proposals?](engineering/quartet/NEXT.md) · `engineering/quartet/NEXT.md`
- [Collection and verification record](engineering/quartet/NOTES.md) · `engineering/quartet/NOTES.md`
- [Which starting programs should receive more edits?](engineering/quartet/PROTOCOL.md) · `engineering/quartet/PROTOCOL.md`
- [Which observations and decisions reproduce?](engineering/quartet/REPLAY.md) · `engineering/quartet/REPLAY.md`
- [Verify the independent peg allocation experiment](engineering/quartet/REPRODUCTION.md) · `engineering/quartet/REPRODUCTION.md`
- [When should the coding agent keep editing?](engineering/quartet/RESULTS.md) · `engineering/quartet/RESULTS.md`
- [How to read the quartet data](engineering/quartet/TABLES.md) · `engineering/quartet/TABLES.md`
- [Which searches should get edits? · Peg insertion](engineering/quartet/index.html) · `engineering/quartet/index.html`
- [When Should a Robot Coding Agent Keep Editing?](engineering/quartet/quartets.pdf) · `engineering/quartet/quartets.pdf`
- [Paper source](engineering/quartet/quartets.tex) · `engineering/quartet/quartets.tex`
- [Which completed drafts would a shorter target put at risk?](engineering/quartet/drafts/PLAN.md) · `engineering/quartet/drafts/PLAN.md`
- [When validation ties, can the search scores help?](engineering/quartet/ties/PLAN.md) · `engineering/quartet/ties/PLAN.md`
- [Can a clean installation reproduce all the held-out decisions?](engineering/quartet/verification/PLAN.md) · `engineering/quartet/verification/PLAN.md`
- [Which selected programs raise exceptions?](engineering/quartet/verification/inspection/PLAN.md) · `engineering/quartet/verification/inspection/PLAN.md`

## Самостоятельное исправление

- [Can DeepSeek repair a failing robot program?](engineering/recovery/README.md) · `engineering/recovery/README.md`
- [Could the repair keep a successful motion?](engineering/recovery/confirmation/README.md) · `engineering/recovery/confirmation/README.md`
- [Which generated changes repaired an error?](engineering/recovery/subsets/README.md) · `engineering/recovery/subsets/README.md`
- [Can a change protect an existing insertion?](engineering/recovery/transfer/README.md) · `engineering/recovery/transfer/README.md`
- [What happened after a repair?](engineering/recovery/DIAGNOSTICS.md) · `engineering/recovery/DIAGNOSTICS.md`
- [How close did a repaired program get?](engineering/recovery/GEOMETRY.md) · `engineering/recovery/GEOMETRY.md`
- [Do the same exceptions recur?](engineering/recovery/LOCATIONS.md) · `engineering/recovery/LOCATIONS.md`
- [Collection record](engineering/recovery/NOTES.md) · `engineering/recovery/NOTES.md`
- [Can a coding agent repair robot programs from its own camera observations?](engineering/recovery/PROTOCOL.md) · `engineering/recovery/PROTOCOL.md`
- [Independent execution check](engineering/recovery/REPLAY.md) · `engineering/recovery/REPLAY.md`
- [Reproduce the autonomous repair test](engineering/recovery/REPRODUCTION.md) · `engineering/recovery/REPRODUCTION.md`
- [Which failures did the coding agent repair?](engineering/recovery/RESULTS.md) · `engineering/recovery/RESULTS.md`
- [Review the autonomous repair archive](engineering/recovery/REVIEW.txt) · `engineering/recovery/REVIEW.txt`
- [Read the repair data](engineering/recovery/TABLES.md) · `engineering/recovery/TABLES.md`
- [After the exception · Autonomous robot repair](engineering/recovery/index.html) · `engineering/recovery/index.html`
- [Can a Coding Agent Repair a Failing Robot Program?](engineering/recovery/repair.pdf) · `engineering/recovery/repair.pdf`
- [Paper source](engineering/recovery/repair.tex) · `engineering/recovery/repair.tex`
- [How close were the repaired motions to inserting?](engineering/recovery/confirmation/APPROACH.md) · `engineering/recovery/confirmation/APPROACH.md`
- [Does the apparent repair on draft 170 repeat on unseen layouts?](engineering/recovery/confirmation/PLAN.md) · `engineering/recovery/confirmation/PLAN.md`
- [Verify the fixed-program replication](engineering/recovery/confirmation/REPRODUCTION.md) · `engineering/recovery/confirmation/REPRODUCTION.md`
- [Which target estimates changed?](engineering/recovery/confirmation/SENSORS.md) · `engineering/recovery/confirmation/SENSORS.md`
- [Which generated changes repair a failing program?](engineering/recovery/subsets/PLAN.md) · `engineering/recovery/subsets/PLAN.md`
- [Reproduce the phase experiment](engineering/recovery/subsets/REPRODUCTION.md) · `engineering/recovery/subsets/REPRODUCTION.md`
- [Can an autonomous repair keep a demonstrated skill?](engineering/recovery/transfer/PLAN.md) · `engineering/recovery/transfer/PLAN.md`
- [Verify the preservation check](engineering/recovery/transfer/REPRODUCTION.md) · `engineering/recovery/transfer/REPRODUCTION.md`

## Правка одной ветки

- [Where should a robot repair run?](engineering/guard/README.md) · `engineering/guard/README.md`
- [A guard protected two insertions in one previously generated program](engineering/guard/case/README.md) · `engineering/guard/case/README.md`
- [Correction to the estimated historical population](engineering/guard/CENSUS.md) · `engineering/guard/CENSUS.md`
- [Collection and verification costs](engineering/guard/COSTS.md) · `engineering/guard/COSTS.md`
- [How much of the repair is mechanical?](engineering/guard/DIAGNOSTICS.md) · `engineering/guard/DIAGNOSTICS.md`
- [Which changes did the agent actually find?](engineering/guard/GENERATION.md) · `engineering/guard/GENERATION.md`
- [How to interpret the repair comparison](engineering/guard/INFERENCE.md) · `engineering/guard/INFERENCE.md`
- [Did the repair change the approach or simply run longer?](engineering/guard/MOTION.md) · `engineering/guard/MOTION.md`
- [Can a coding agent fix missing targets without disturbing working insertions?](engineering/guard/PLAN.md) · `engineering/guard/PLAN.md`
- [Reproduce branch-restricted autonomous repair](engineering/guard/REPRODUCTION.md) · `engineering/guard/REPRODUCTION.md`
- [Branch-restricted repair on 14 other programs](engineering/guard/RESULTS.md) · `engineering/guard/RESULTS.md`
- [Review the branch restriction archive](engineering/guard/REVIEW.txt) · `engineering/guard/REVIEW.txt`
- [Which programs entered the paired comparison?](engineering/guard/SAMPLE.md) · `engineering/guard/SAMPLE.md`
- [Where Should a Robot Repair Run?](engineering/guard/branch.pdf) · `engineering/guard/branch.pdf`
- [Paper source](engineering/guard/branch.tex) · `engineering/guard/branch.tex`
- [Where should a robot repair run?](engineering/guard/index.html) · `engineering/guard/index.html`

## Восстановление при вставке

- [Can another movement rescue a stalled peg?](engineering/rewind/README.md) · `engineering/rewind/README.md`
- [What touches the fixture during the selected movement?](engineering/rewind/CONTACTS.md) · `engineering/rewind/CONTACTS.md`
- [Can the robot switch in one uninterrupted run?](engineering/rewind/FORWARD.md) · `engineering/rewind/FORWARD.md`
- [Can another movement rescue a stalled peg?](engineering/rewind/PLAN.md) · `engineering/rewind/PLAN.md`
- [Reproduce the rewind experiment](engineering/rewind/REPRODUCTION.md) · `engineering/rewind/REPRODUCTION.md`
- [Does the backward target contribute to the selected movement?](engineering/rewind/RETREAT.md) · `engineering/rewind/RETREAT.md`
- [Can a stalled peg recover? · Rewind study](engineering/rewind/index.html) · `engineering/rewind/index.html`
- [Can a Stalled Peg Insertion Recover?](engineering/rewind/rewind.pdf) · `engineering/rewind/rewind.pdf`
- [Paper source](engineering/rewind/rewind.tex) · `engineering/rewind/rewind.tex`

## Захват и выравнивание

- [Before the push](engineering/joint/README.md) · `engineering/joint/README.md`
- [Finding the opening during pickup](engineering/joint/aperture/README.md) · `engineering/joint/aperture/README.md`
- [When should the robot change its pickup?](engineering/joint/grip/README.md) · `engineering/joint/grip/README.md`
- [Can the robot tell when it is ready to push?](engineering/joint/pace/README.md) · `engineering/joint/pace/README.md`
- [Can the first camera view tell the robot which grip to use?](engineering/joint/route/README.md) · `engineering/joint/route/README.md`
- [Can joint search discover a better grasp and approach?](engineering/joint/PLAN.md) · `engineering/joint/PLAN.md`
- [Verify the peg searches or try a new one](engineering/joint/REPRODUCTION.md) · `engineering/joint/REPRODUCTION.md`
- [REVIEW.txt](engineering/joint/REVIEW.txt) · `engineering/joint/REVIEW.txt`
- [Before the push · A peg insertion experiment](engineering/joint/index.html) · `engineering/joint/index.html`
- [Searching Grasp and Alignment Together for Robotic Insertion](engineering/joint/joint.pdf) · `engineering/joint/joint.pdf`
- [Paper source](engineering/joint/joint.tex) · `engineering/joint/joint.tex`
- [Can a robot find an opening it initially missed?](engineering/joint/aperture/PLAN.md) · `engineering/joint/aperture/PLAN.md`
- [Can the search learn when to change the pickup?](engineering/joint/grip/PLAN.md) · `engineering/joint/grip/PLAN.md`
- [Reproduce the pickup experiment](engineering/joint/grip/REPRODUCTION.md) · `engineering/joint/grip/REPRODUCTION.md`
- [Learning When to Change the Grip for Peg Insertion](engineering/joint/grip/grip.pdf) · `engineering/joint/grip/grip.pdf`
- [Paper source](engineering/joint/grip/grip.tex) · `engineering/joint/grip/grip.tex`
- [Where to grip · Peg insertion](engineering/joint/grip/index.html) · `engineering/joint/grip/index.html`
- [Can the robot learn when it is ready to push?](engineering/joint/pace/PLAN.md) · `engineering/joint/pace/PLAN.md`
- [Can an initial camera view select a better insertion strategy?](engineering/joint/route/PLAN.md) · `engineering/joint/route/PLAN.md`
- [Can we use just the first image to repair a missing target?](engineering/joint/aperture/schedule/PLAN.md) · `engineering/joint/aperture/schedule/PLAN.md`
- [What changes when one pickup setting returns to its original value?](engineering/joint/grip/ablation/PLAN.md) · `engineering/joint/grip/ablation/PLAN.md`

## Перенос между задачами

- [Can one controller reach all three tasks?](engineering/cross/PILOT.md) · `engineering/cross/PILOT.md`

## Литература

- [Assignment bibliography](references/README.md) · `references/README.md`
- [Как передать другой задаче опыт, который можно проверить](references/DISCOVERY_RU.md) · `references/DISCOVERY_RU.md`
- [Which part of a robot program should evolution repair?](references/REVIEW.md) · `references/REVIEW.md`
- [Исходное задание МФТИ](references/assignment.pdf) · `references/assignment.pdf`
