# Do the same exceptions recur?

This is an exploratory follow-up to the [repair study](PROTOCOL.md). It was specified after reading the [sealed parent selection](../../../engineering/recovery/pairs.json), during revision collection, before reading any revision outcomes or resetting assessment scenes. There are no additional model calls or gates.

The 48 sampled parents raised 236 challenge exceptions. Each parent reported just one combination of exception class and line number across all its challenge exceptions. This makes it possible to measure how often that exact location recurs in the **unchanged parent**. The declarations containing those lines were perception for 2 parents, grasp for 17, transport for 23 and placement for 6. A declaration identifies the calling code. The underlying mistake can occur earlier.

* For each parent, record the exception class, line and enclosing top-level function using the accepted source. Report the number of held-out parent exceptions from that same (class, line) pair and the number from previously unseen pairs. Keep other faults distinct.
* For every runnable revision, report whether the faulting function changed in syntax, how many other functions changed and whether the same stripped source line still occurs within the function. Moving a line number alone does not count as a new statement. Identical text can execute under different conditions, for example after adding a guard.
* On starts with a repeated original exception, count what the proposed revision actually does. Distinguish another fault, a completed miss and insertion. Count continuation through the original commands and state hashes as defined in the [motion checks](DIAGNOSTICS.md). On recurring policy exceptions in the revision, separately count matching class, function and stripped line text.
* Report these counts for all runnable revisions and for adopted revisions. Show what happened on originally non-faulting starts as well. This is a description of observed behavior. It cannot show that a particular edit caused an improvement or that a guard covers all possible states.

No new significance tests or cutoffs enter the interpretation. The primary evidence still comes from the registered matched comparison on all assignments.
