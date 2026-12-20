# Can repeated misses hide physical progress?

This is a secondary diagnostic of the feedback loop. It was specified after seeing the first two independent peg replies, before any physical pilot trials. It has no effect on generation, ranking, or the [primary transfer comparison](PROTOCOL.md). We will run it on the released data after the test closes.

## Question

A new controller can have exactly the same six failures as its predecessor and still lift an object that used to slip. Can such a difference persist on fresh layouts? Conversely, can a rewrite discard a previously reliable pickup while both programs still run to the end? We expect both kinds of change. If neither appears, we will report that too.

## A comparison

Take every accepted version after the two independent draws that has a recorded training leader. Compare it with the specific version of that leader used when constructing its request. The leader can be named in the prompt without its full code being present. Use each common turn once. Treat different versions and separate branches as separate comparisons.

The focus set consists of pairs in which **both controllers missed the full task on all six training starts without an execution fault or interruption**. Their success and fault counts tie. Only recency and version order can then separate their training ranks. Public measurements may still help the model reason about differences. Record all comparison rows so the exclusions are visible.

## Measurement

For the peg, kit piece, first assembly insert and hanging frame respectively, use the evaluator's existing grasp and lift events. The primary diagnostic is **ever lifted**. It requires the simulator's grasp check and height more than 30 mm above rest. Also report ever grasped as a secondary measurement. These are transient events. Neither implies a stable grasp or a solved task. Their private labels are unavailable to selection and to DeepSeek.

For each pair count gains and losses on identical starts and take the difference in event counts. Classify training differences by sign. For each nonzero difference ask whether it has the same sign, is zero or reverses on the 16 validation layouts. Count validation execution faults as no completion and keep events actually reached before faults. Interrupted trials have no events. Also record validation completion changes. No event is used to choose a policy for the held-out test.

This compares repeated physical behavior conditional on the observed search path. Versions often share code, leaders and layouts. Counts can characterize blind spots in the ranking rule. They cannot establish how another feedback rule would change the search. Testing that question requires a new randomized comparison with independent generation runs.
