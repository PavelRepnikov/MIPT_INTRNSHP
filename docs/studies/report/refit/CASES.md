# Which changes should the videos show?

This case selection was specified after reading the registered results, before running the [development ablation](README.md). Only that separate development panel may supply a video. The examples describe individual events. The full tables retain every search, condition and layout.

For each of the five phase-only selections ending with a placement-only edit, take the earliest development layout in the [frozen order](../../../../studies/report/refit/plan.json) that has a recorded trajectory for the parent, the selected program and all three masked variants of the selected program. Include this case regardless of the outcome. Then find the first comparable layout for each of the following four events when available.

* The child succeeded and its parent failed.
* The parent succeeded and its child failed.
* The child succeeded and hiding its held-peg estimate removed the win.
* Hiding the held-peg estimate produced a win where the child failed.

Use each layout once per search, with all applicable labels. An unavailable comparison has no video. Keep the same layout, cameras and paired programs in every view. When two conditions have identical source bytes, use the same video. Report how many of the 108 layouts meet each criterion so an unusual example cannot stand in for a rate.

The [renderer](../../../../studies/report/refit_cases.py) replays the original commands. Verify the matched public reset, all state digests, milestones and native outcome, then count the frames. Stop if a recording or its source differs from the frozen ledger. Never run a language model or reassign a missing simulation. Show the common trajectory up to the first different command. When one stream ends before a difference, label the shorter stream as finished. A stopped arm in the viewer cannot earn additional credit.
