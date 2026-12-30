# Simulation results

Run on 30 Dec 2026: 2000 simulated agencies (seeds 1000 to 2999), 24000 shifts, 648176 timeline events, in 1079 seconds.

Everything here is simulated. The caregivers are made up, their habits are drawn from
a seed, and no model read any message. The numbers show how the system behaves under
its own rules, not how real caregivers behave.

| Measure | Result |
|---|---|
| Runs that broke a rule (spec 002, section 3.5) | 0 of 2000 |
| Shifts that needed cover | 10778 |
| ... that ended with a caregiver | 8098 (75.1%) |
| ... where, in the last search, someone askable would have said yes | 8352 |
| ... and of those, how many were covered | 8047 (96.3%) |
| Time from search start to confirmation, median | 7 min |
| Time to confirmation, 90th percentile | 14 min |
| Duplicate deliveries injected and ignored | 15917 |
| Offers a simulated caregiver answered | 23650 |
| ... of those, replies made late on purpose (six times that person's usual) | 2394 |
| Agencies with two caregivers confirmed for one visit (rule I1) | 0 of 2000 |
| Batches of replies to an offer that were read | 23475 |

What became of each late reply:

| A late reply that was | Replies |
|---|---|
| a yes while the offer was still open: confirmed (some lost the visit again later) | 215 |
| a yes after the offer was withdrawn (the visit was filled, or they now had a clash): nobody confirmed | 963 |
| a yes after the search had ended with nobody: nobody confirmed | 270 |
| a no | 676 |
| a "yes, but" | 270 |

Why each of the 305 visits that someone would have said yes to ended without a caregiver. Each is in exactly one row; a visit goes in the first row only if that is its whole story:

| Why | Visits |
|---|---|
| Everyone willing was asked, and each one's yes was a reply the simulator made late on purpose | 241 |
| Someone willing was asked and their yes came too late by their own habit: the search was shorter than their usual time to answer | 60 |
| Someone willing was never asked in the last search | 4 |
| Anything else | 0 |

Final state of every shift: 21320 completed, 2680 escalated.

## Earlier runs

**24 Dec 2026**, before the rulebook, the limit on offers and a family's
approval (specs 013 and 014): 2000 agencies, seeds 1000 to 2999, 0 runs broke
a rule, in 612 seconds. Every measure that run had is the same to the number
in the run above (10778 needed cover, 8098 covered, 8352 fillable, 8047 of
those covered, 648176 timeline events): the three specs changed nothing for
an agency that turns none of them on. That run did not count late replies,
readings or why a visit was missed.

**14 Dec 2026**, before the agent asked anyone a second time (spec 002): 2000
agencies, seeds 1000 to 2999, 0 runs broke a rule.

| Measure | Result |
|---|---|
| Shifts that needed cover | 10778 |
| ... that ended with a caregiver | 7965 (73.9%) |
| ... where someone askable would have said yes, in any search | 8534 |
| ... and of those, how many were covered | 7913 (92.7%) |
| Time from search start to confirmation, median | 7 min |
| Time to confirmation, 90th percentile | 14 min |

Two things changed on 22 Dec 2026 (spec 004), and they must not be confused:

- **What the agent does.** When a replacement is lost, people who never got to
  answer the first time are asked again. Only the "ended with a caregiver" row
  measures this fairly, because its meaning has not changed.
- **How "fillable" is counted.** It used to count a shift if someone in any of
  its searches would have said yes. That counted the replacement who said yes
  and was then lost. It now looks only at the shift's last search. The two
  "askable" rows above are therefore not comparable with the new ones.
