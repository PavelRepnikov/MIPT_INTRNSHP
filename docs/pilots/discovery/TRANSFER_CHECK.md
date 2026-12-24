# Could the literal comparison miss an adaptation?

This is an exploratory follow-up. We wrote it after seeing the results, the [original attribution and literal checks](OBSERVATIONS.md) and examples of program revisions. It precedes the structural comparison below. No new searches, physical trials, controller edits or changes to the pilot criteria are involved.

## Why make another comparison?

A change in local names, layout or constants can defeat a text comparison. A shared routine for geometry can also appear independently. We want to see whether a new sequence of operations in a response is associated with the specific example that was in that request.

## Units and controls

For each of four tasks and turns 6 through 10, check the archived transfer request and the corresponding local response. Each transfer request contained a report from each of three peers and the complete code of one. Compare **both** responses with all three sources. The local arm saw none of the peers. In the transfer arm the two other peers were described but their full programs were absent in that request. A peer can rotate into view at another turn.

This gives 40 responses, 120 response–peer comparisons per rule, and 20 comparisons per arm with the example selected for that turn. Keep rejected replies in the ledger. Indicate syntax failures. As a sensitivity check, count unfiltered matches with the branch's **own** earlier training leader, when available. Do not interpret that comparison as transfer.

## Matching rules

1. Repeat the original literal check against all three candidate sources. Require four consecutive nonblank, noncomment lines, stripped of surrounding whitespace, and at least 100 characters. Exclude fragments present in the receiving branch's prior code for this task.
2. Within each function, take the entire body of each helper other than `act` and every window of four consecutive statements from a single statement list, including nested branches. Each statement includes its nested contents. Require at least four code lines and 100 characters in **both** sources, measured as for the literal check. Parse Python syntax in a bounded subprocess without executing it.
3. For the structural rule, ignore formatting, comments and locations. Canonicalize variable and user-defined function identifiers by first occurrence within the fragment. Preserve repeated-name relationships, Python built-ins, the provided global names, attribute names, keyword names, literal keys and constants. In a separate, less specific rule also replace numeric magnitudes, keeping their types, operators, strings and Boolean values.

In each structural comparison exclude fingerprints already present in an earlier program on this task along this branch, even if the earlier text was shorter. Record one representative new match per pair and rule, preferring the longest by number of syntax nodes. Mark matches unique to one of the three possible peer programs. Report the comparison even if there are no matches. Use all prior proposals along the branch, including rejected responses, for the exclusion.

Counts are descriptive. A short common computation, variable renaming, or a program proposed independently could give a match. A match does not establish that the matching code ran. A strategy may be transferred while changing syntax so much that none of these checks can detect it. Repeated turns use related prompts, code and layouts. Treating them as independent search repetitions would overstate the evidence.
