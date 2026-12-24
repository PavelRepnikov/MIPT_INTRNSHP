# Which readings did the model lose?

[Original pilot](PROTOCOL.md) · [Earlier camera sample](OBSERVATIONS.md) · [New experiments](LAB_RU.md)

We designed this exploratory measurement **after** the pilot, after reading the model's mistaken diagnoses for peg and assembly, and before remeasuring simultaneous writes. It cannot change a score, supply data to a pilot prompt or justify a claim of improved search.

The model can call `trace` repeatedly in one action. Its contract says that the last write wins. A tag missing from the journal could have been overwritten, skipped altogether or lost when the observer failed. In particular, `peg-prefix-05` writes the peg and the hole on successive lines. `assembly-transfer-08` requests three pose logs at initialization. The next proposal interprets a tool coordinate as evidence about the insert. We want to see what the logging rule hid.

Use the same 144 training examples as the camera audit, one matched start per admitted family and every version. Do not select by the result of this new measurement. Follow the saved actions in a new simulation. An isolated copy of the generated program receives only the corresponding public observations. Mark the return line and the direct calls to `trace` in that copy. Record the six camera helper outcomes separately. On each step keep the first three writes and the final one when there are more than four. Cap the count at 127. Mark any omitted entries. A write through an alias has an unknown line. Zero-pad values to the six fields in the original protocol.

Discard all measurements on any mismatch in the step count, actions or packet checks. Where the original diagnostic stream was verified, require every final write to reproduce it exactly. Compare camera call steps and non-null results to the independent camera audit where both records are usable. The replay cannot determine whether a number is a valid measurement or a claim based on stale data.

Report the following over episodes with a verified original diagnostic stream, at least one executed action and a matching new replay.

- Episodes with more than one write at a step.
- Episodes with a tag that was written but **never** retained by the original last-write rule during that episode.
- Counts of captured writes, earlier writes replaced by another on the same step, and distinct pairs of episode and recovered tag.
- Separate counts of empty, unverified, clipped and usable examples by task.

These frequencies are descriptive. The sample favors cases with divergent outcomes. A cap can make the loss counts lower bounds. No new DeepSeek requests are involved. A future paired comparison can ask whether showing this additional evidence changes the next programs and their success on new layouts.
