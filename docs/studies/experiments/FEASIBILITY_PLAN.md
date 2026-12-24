# Step 7 sampling plan

## Question

How often does an autonomous phase-only search reach a parent where a placement edit is warranted? Among these decisions, how often does the camera-aware clearance rule instead propose changing the grasp? This is a feasibility study on development layouts. A high flag rate would support collecting a cohort. It would not by itself show that grasp edits work.

## Sampling and stopping

Run [peg-entry](../../../studies/experiments/configs/peg-entry.json) once in live mode, in the declared order. The model is DeepSeek Flash with thinking disabled, temperature 0.5 and a maximum of 4,096 generated tokens per reply. Use the existing structured Python driver, isolated worker, 100-action horizon, phase-only editing and pre-placement observer. Use no manual founder, solved trajectory, tuned parameters, archived response or numerical controller.

- Start three independent searches with seeds 701, 702 and 703. Use ten proposal slots each. The seeds control the search process. The model service need not reproduce a reply.
- Use two fresh founders per search. The [versioned prompts](../../../src/search/population.py) ask for a balanced grip, a grip toward the white end or an independently chosen grip. They vary the emphasis on wrist orientation and time allocation. The fixed rotation pairs free choice with balance, balance with tail, then tail with free choice. Each instruction occurs twice. All proposals get the same sensor API including the optional [square opening fit](SQUARE.md). The [model prompt](../../../src/search/model.py) gives no action sequence or target parameters.
- Rank on layouts 0, 1, 2, 3, 17, 23, 42 and 43. Evaluate the archive leader after slots 5 and 10 on layouts 4–7. Choose by validation successes with earlier checkpoint breaking ties. Measure that selection once on 8–11. The report shows all searches, including empty archives. Prior work inspected these development layouts.
- Keep 12–15 and 60–63 outside both model prompts and selection for a possible paired experiment. The development controls used these layouts in other work. No official panels enter this study.
- Stop at 30 requests or fewer if interrupted, with at most 122,880 output tokens and 276 assigned episodes (240 search, 24 validation, 12 research). Use the existing durable journal to resume. Never reissue a lost request. Invalid or repeated proposals consume their slots and receive no successes.

## Analysis fixed before sampling

Follow the [Step 7 protocol](../../PROTOCOL.md#step-7-feasibility). Every fresh mutation is a decision, including repeated selections of a parent. Repairs of rejected proposals retain the same permission and are excluded from this count. An eligible decision selects `place` as the earliest phase failing at least twice. A flag needs at least two votes, comprising a strict majority of all placement failures. A vote requires a stable entry measurement and the existing blockage and alternative grasp checks. Ambiguous views give no vote.

Report the decision fraction eligible, the fraction flagged among eligible decisions, and the number of unique parents. The second fraction estimates the random baseline probability. With no eligible decisions leave it undefined. Count the first eligible decision in each search separately and retain zero-yield searches in costs. Report native successes, phase failures, abstentions, request and token counts, assigned and executed episodes, solver calls and elapsed time.

Before any paired edits, use the pilot yield to commit the Step 8 collection size, maximum cost, minimum distinct sources per group, scoring layouts, branch size and analysis. Proceed directly to a two-group pilot only if the first eligible parents include a distinct source in each group. Otherwise investigate failure causes on development data and record any revised sampling procedure separately. Never pool revised and original pilots for calibration. A missing group precludes the H3 contrast.

```bash
uv run --locked python -m experiments plan experiments/configs/peg-entry.json
```

The first command below can incur provider charges. The other two commands read the existing journals.

```bash
uv run --locked python -m experiments run experiments/configs/peg-entry.json --live
uv run --locked python -m experiments verify runs/experiments/peg-entry --audit
uv run --locked python -m experiments parents runs/experiments/peg-entry
```
