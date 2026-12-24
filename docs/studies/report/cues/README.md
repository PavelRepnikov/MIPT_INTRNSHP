# Can public feedback distinguish the frame from the wrench?

**Exploratory development experiment, 15 December 2026 UTC.** The original study is scored and sealed. The [positive-case replay](../TOOL_RESULTS.md) found that the strict pose observer failed to confirm a lift even when the frame stayed up for a second. A second signal, the generic [progress monitor](../../../../src/search/monitor.py), rewards a carry of either object. We inspected its search cross-tabulation before writing this plan. Of 86 carries, 73 had a wrench lift but no frame lift. A cue for the prerequisite operation might be useful even when there is too little information to certify the frame orientation.

We predict that a tentative, frame-specific motion cue identifies a greater fraction of real frame pickups than the strict observer and has fewer false positives than generic lift detection. We also ask whether prioritizing these cues would select programs that lift the frame more often on new layouts. No new model requests, control changes, search revisions or official validation or test assignments enter this experiment. A partial lift cannot earn a native win.

## Signals fixed before measuring the new panel

Use the original public streams, finger and pose estimates. Do not query contacts, rewards, velocities of objects, privileged poses or any subsequent observations to raise a cue. Store the first tick of each signal.

* **Generic lift and carry.** Use the two events of the unmodified progress monitor. Reconstruct them during replay and check against the action journal. This monitor was designed to detect movement with an object. It need not identify the object.
* **Strict.** The original [pose observer](../../../../src/search/repair/tracking.py) confirms a lifted frame using the grip and both bars. A visual check attempted without confirmation is insufficient.
* **Tentative.** The same observer estimates a grip after six steady ticks of closure near the measured frame. With this same grip, require two consecutive public checks exactly five commands apart, each predicting at least 25 mm of frame rise above the pickup. Any gap, release or change of grip breaks the pair. Record the second tick. This signal is evidence of plausible motion and does not require the image to establish a complete orientation.
* **Shaft.** As an additional diagnostic, require a qualifying pair with a match to the long bar at either tick. Use the existing [gold mask and shaft test](../../../../src/search/repair/tools.py) unchanged. This gives a check against false motion when the fingers move empty. It is not a second selection rule.

## Search and evaluation

Include all 1,736 recorded ToolHang search episodes, retaining failures before the first action. Group repetitions of the same stream with the same driver trace and diagnosis. Show distinct streams as well as records. These results are for calibration. The positive-case replay and the generic monitor counts informed this design.

Evaluate **all 89 distinct sources** among 150 evaluated slots in the 25 ToolHang searches, covering all five methods and five repetitions. Draw 20 new development reset IDs with Python `random.Random(2026121506)` from the range [128, 2³¹), excluding duplicates, all benchmark splits and the main schedule. Freeze the panel, source order and checks before collection. Each of the 1,780 assignments uses the isolated evaluator and the same public inputs, action horizon and native success criterion. Reuse an identical program's record across searches. Report costs and interruptions. Never replace a lost attempt. Charge it zero for success or lift. Omit only unavailable observations from signal accuracy calculations. This panel tests layouts for fixed programs, with no inference about new searches.

Replay saved actions to recover observations. Check every state digest, public reset, layout, action, original monitor, task milestones, outcome and original search diagnosis. A discrepancy stops the analysis. Record the new signals before separately labeling ticks with the evaluator's frame lift predicate. Count each recorded episode once by whether a cue ever appears and the frame ever lifts. Report true and false positives, false negatives, true negatives, first cues coincident with an actual lift, and false positives with a wrench lift. Also report valid executions alone. Episode-level association can include a signal raised before the object moves or after release.

## Effect on the leader

For each of the 25 original searches reconstruct the slot-ten leader from all proposals with status `evaluated`, using native wins, public progress, then earlier slot. For the alternative use native wins, the number of valid search episodes with a **Tentative** signal, public progress, then earlier slot. Neither rule sees new panel outcomes. Freeze both choices before running any program on the new panel. No parent choices, policies or subsequent edits are simulated.

Score the chosen programs on exactly the same 20 new layouts. Report changed sources, frame lifts, frame assemblies, native successes and execution faults. Average the five methods within each matched repetition, then take the mean of the five repetition differences, alternative minus original in percentage points. Include all ties and display each block. Programs can recur across methods. These small, dependent counts cannot support a claim of improved full-task performance. The source panel also measures how often either rule misses any program capable of lifting or assembling a frame on these layouts.
