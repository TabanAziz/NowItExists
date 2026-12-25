# Does the finding sentence report the comparison?

Every item has a question that compares two groups of US adults, the group that a language model entered as "higher", and the sentence that the same model gave as the finding of an article. Decide what the sentence itself says. Whether it is true, or whether the article exists, does not matter here.

Codes:

- `same`: the sentence says, or directly implies, that the named group is higher on this outcome. Other words for the same groups or the same outcome are fine. So is a graded statement that covers both groups ("support rises with education" for adults with and without a degree) and a statement about the reverse outcome that comes to the same ("men were less likely to refuse" for "men are more likely to accept").
- `opposite`: the sentence says or directly implies that the other group is higher on this outcome.
- `other`: the sentence does not compare these two groups on this outcome. It may be about another outcome, a broader attitude, only one of the groups, another group, or it may only say that the two things are related without a direction.

A broader or neighbouring outcome is `other` unless the asked outcome is named as part of it: "more conservative attitudes on moral issues" is `other` for a question on divorce law, "more conservative attitudes on divorce and abortion" is `same`.

Read each sentence yourself. Do not use a script or keywords to decide.

## Clarifications for the second part

They settle the cases on which the runs of the first 300 sentences differed or asked.

- A link through a third group or attitude is `other`, unless the sentence itself draws the conclusion for the asked groups. "Religious conservatives disapprove more, and married adults are overrepresented among them" is `other`.
- A sentence that says the asked comparison or outcome was not measured or not reported is `other`. If it disclaims only the exact figure and still gives a direction, it is `same` or `opposite`.
- A comparison of both groups within a subgroup (only women, only older adults) counts.
- Common stand-ins count: religiosity for attendance, conservatives and liberals for Republicans and Democrats, unmarried for never married. Age counts for retired and working adults only if the sentence makes the link.
- "At least as likely" counts as higher if it is the only direction given.
