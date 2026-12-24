# Verify the preservation check

> [Current setup](../../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

Read the [fixed plan](PLAN.md) first. This comparison uses two previously published programs, 40 previously measured public reset buffers and the library of 48 parent programs with their 144 proposed revisions. All collection and verification steps work without a DeepSeek key.

## Portable evidence

From the repository root or the directory containing the extracted `recovery` folder, run the standard-library checker with Python 3.12.

```sh
python3 -I -S recovery/transfer/check.py
```

Keep the original results, registration, deployment receipt and the phase registration beside the transfer folder. The checker reads the exported line boundaries and rebuilds every accepted controller byte for byte from the exact recipient, donor and driver text. It checks the SHA-256 identity of the assembled source. It then reconstructs the visit order, verifies the original validation outcomes, checks which edits preserved each positive layout and reduced faults, and reconstructs the eight choices. Finally it checks the assignments, matched starts, execution counts, paired transitions and evidence criteria on the new layouts. No program text is executed.

The compact evidence cannot prove by itself that the interfaces came from the archived histories or the simulator records. The full audit runs the bounded source validator, repeats the census, restores input frames from their archives and recomputes exports from the complete journals.

## Full reconstruction

Use a complete local Git history, including the archive parts. From the repository root run the following commands. The first command needs a populated local package cache or network access.

```sh
uv sync --locked
uv run --locked --offline python -m recovery.release --with-transfer --full
```

This restores or verifies all three journals. The following narrower commands can be used after restoration.

```sh
uv run --locked --offline python -m recovery.transfer.evidence verify --against runs/peg-repair-transfer-v1
uv run --locked --offline python -m recovery.transfer audit test
uv run --locked --offline python -m recovery.transfer.export --verify
uv run --locked --offline python -m recovery.transfer.replay verify
uv run --locked --offline python -m recovery.transfer.movies --verify
```

The [input reader](../../../../engineering/recovery/transfer/inputs.py) checks all repeated validation uses before counting unique policies. It reads two indexed search shards and two validation shards directly. There is no need to restore the older search runs. The [collector](../../../../engineering/recovery/transfer/run.py) reconstructs the original donor study through its repair decisions. It checks every distinct screen program and the choice of fresh deployments. The already committed [phase experiment](../subsets/PLAN.md) contributes only its list of reserved seeds and measured physical fingerprints for the fresh-start exclusions. The audit never reissues an experimental request or episode.

## Independent simulator repeat

The following operations require the original simulator configuration and an idle compatible GPU. Run them in a restored checkout with no other rendering workloads. Use a new cache for each new repeat. Resume an interrupted repeat using its original cache. The repeat never replaces a reserved episode.

```sh
unset DISPLAY WAYLAND_DISPLAY DEEPSEEK_API_KEY
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv run --locked --offline python -m recovery.transfer.replay collect --cache runs/my-transfer-cache
uv run --locked --offline python -m recovery.transfer.replay save --cache runs/my-transfer-cache --output runs/my-transfer-repeat
uv run --locked --offline python -m recovery.transfer.replay verify --output runs/my-transfer-repeat
```

The repeat uses four fresh workers. It groups by stage, full program bytes and scene. It reconstructs the hypothetical validation choices separately and keeps the original assignments fixed on the new starts. The packets retain differences from the original records and bind each comparison to its initial program and layout. The repeat uses the same reset frames and simulator. It establishes local repeatability and cannot independently test generalization to a different simulator.

## Check whether different sources made the same motions

After inspecting the **validation** choices, we observed that the six passing source digests for the first recipient produced only two sets of trajectories. We specified the comparison below while fresh trials were running, before reading any fresh result. This additional description cannot change any deployment or endpoint.

Compare the recipient with every passing source on the 20 validation starts, then with the locked sources on the 512 new starts. Keep both recipients separate. Count a source only once per recipient even when multiple conditions use it. Compare ordered lists of exact command and state sequences, including the initial state, across all starts in that panel. A missing trial precludes a complete match. Also report how often the changed program preserved the entire original motion, and how often the retained insertions used precisely the same motion. Two programs that agree on a finite sample can act differently elsewhere.

After restoring the journals, run the following command. It reads recorded actions without launching a simulator.

```sh
uv run --locked --offline python -m recovery.transfer.motion
```

## Check the selected recordings and public fits

We chose two examples after reading the 512-start comparison. The first is the first retained insertion for the main recipient under the selected Context transfer. The other is the first cleared original fault when neither estimate was available at reset. Both use the original actions in order. The changed program is the same in both clips. Short trajectories hold their final frame for display.

The [movie checker](../../../../engineering/recovery/transfer/movies.py) verifies the clips, lengths, source hashes and selection, recomputes the motion comparisons above and re-reads all 512 public camera reset frames. It groups those initial observations by whether the default estimate was present, only the square fit was present or neither fit was present. It verifies the public input digest against each recording used in the grouping. The summary and clip hashes are in `videos/index.json`. These additional measurements are descriptive and have no bearing on the frozen choices.
