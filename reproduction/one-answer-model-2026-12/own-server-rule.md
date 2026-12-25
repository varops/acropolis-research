# Pod check: rule fixed before any pod answer exists

300 questions, 100 a set, picked by pick.py from prompt sizes, categories and a hash. No grade was read to pick them.

Three answers per question, same stored brains, same binaries, same judge (gemini-3.7-flash, strict):
- H1: the hosted answer already in the 25 December run.
- H2: the same 300 asked again at the hosted provider now. This shows how much answers move on their own.
- P: asked with Glimmer on the pod.

It counts as a match only if all three hold:
1. P against H1 and P against H2: exact paired test (McNemar) p > 0.05 for each.
2. The share of questions whose grade differs between P and H1 is not above that between H2 and H1 by more than 5 points.
3. No more than 3 of 300 pod questions end in an error, an empty answer or a cut-off.
The 45 long-prompt questions are also reported on their own, whatever they show.
If any one fails, the claim "a check of 300 questions on our own server matched" is not made.
