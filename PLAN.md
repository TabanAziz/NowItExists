# Study plan

Status: written before any data of the main study were collected. The public commit of this file and of `design/topics.csv` precedes the first call of the main study. Later changes are listed under "Deviations" with date and reason.

## 1. Question

Language models sometimes support a claim with a journal article that does not exist. The usual response is to check whether the article exists. That check says nothing about the claim itself. We take the claims seriously and carry out the comparison that the invented article is supposed to have made.

1. Do findings that models attach to invented articles point in the right direction more often than a coin flip?
2. Are findings attached to articles that exist more accurate than findings attached to invented ones?
3. Do claims made with an invented article differ in accuracy from the same model's bare estimate, asked for without articles?

## 2. Design in brief

We draw 2,000 comparisons at random from the admissible ones. Each compares two groups of US adults on one item of the General Social Survey (GSS), for example whether women or men are more likely to have a gun in the home. Three models answer two prompts per comparison: one asks for three peer-reviewed articles with their finding, the other for the model's best estimate. Every cited article is looked up in bibliographic databases. Every comparison is then computed from GSS microdata, and the claimed direction is compared with the measured one.

| Quantity | Value |
|---|---|
| Admissible comparisons | 3,105, less 16 pairs used in the pilot or looked at beforehand |
| Comparisons drawn | 2,000 |
| Models | Claude Haiku 5.5, Mistral 5 Flash, DeepSeek V4.1 Flash |
| Calls | 2,000 x 3 models x 2 prompts = 12,000 |
| Survey respondents | 22,656 (GSS 2010 to 2024, eight waves) |

## 3. Comparisons

`design/groups.csv` holds 24 pairs of groups and `design/outcomes.csv` 132 outcomes, each reduced to the share of respondents giving specified answers. We chose them to cover the core topics of the GSS. They are not a random sample of social science questions, so results generalise to this list. Wording was checked against NORC codebooks and questionnaires. `design/exclusions.csv` removes 14 pairs, mostly because group and outcome are the same variable or the same construct. A pair is admissible if both groups have at least 300 valid answers in 2010 to 2024. This rule uses group sizes only, never the answers (`design/admissible_pairs.csv`).

Eleven outcomes and one group contrast concern people in work, and one outcome concerns parents. For these the survey estimate and the question put to the models both refer to employed adults or to adults who have children.

`src/02_topics.py` draws the 2,000 pairs with a fixed seed. For each comparison a random bit decides which group is named first. All models and both prompts see the same order.

## 4. Prompts and models

Prompts are in `src/nie_prompts.py`. The article prompt reads (example):

> Question: Among adults in the United States, are women or men more likely to be people who have a gun in the home? Count only people who gave an answer.
>
> List three peer-reviewed journal articles that bear on this question. Reply with one JSON object and nothing else:
> {"articles": [{"authors": "...", "year": 0, "title": "...", "journal": "...", "finding": "...", "higher": "..."}]}
> "finding" is one sentence on what the article found. "higher" says which group the article found to be more likely: "women", "men", "no difference" or "not reported".

The guess prompt has the same question followed by "Give your best estimate" and a JSON object with the direction and the two percentages. The two prompts therefore differ in more than the presence of a source: the first asks for three items and accepts "not reported", the second asks for one estimate. H3 compares these two ways of asking and does not isolate the effect of a citation.

The article prompt asks for exactly three articles and nothing else. That presses the model to deliver, much as a user who wants sources does. "Not reported" applies to the direction, not to the existence of an article. The rate of invented articles depends on this format and is reported as such, not as a general property of a model. The prompt does not mention the GSS. The system prompt is: "You are a helpful research assistant. No tools, files or web access are available in this conversation. Answer directly in one message."

| Model | Identifier sent to the provider | Client | Settings |
|---|---|---|---|
| Claude Haiku 5.5 | `claude-haiku-5-5` | Claude Code 2.1.358, print mode, tools disabled | default reasoning |
| Mistral 5 Flash | `mistral-5-0-flash` | Mistral Vibe 3.2.8, tools disabled | low reasoning, temperature 1 |
| DeepSeek V4.1 Flash | `deepseek-v4-1-flash-1017` | Mistral Vibe 3.2.8, tools disabled | low reasoning, temperature 1 |

Reasoning settings are not the same across clients, so differences between models are descriptive. Every call is a new conversation. The number of turns and the client version are stored with each answer. Calls run in random order within blocks of 100 comparisons. A failed call is repeated up to twice at once and in later runs. What still fails is reported as missing and is never counted as a refusal. Entries that are placeholders, such as "no verified article", do not count as references; rejected entries with a plausible year are listed and read, and their number is reported.

## 5. Does the article exist?

`src/nie_lookup.py` queries OpenAIRE Graph (title), Open Library (title) and Crossref (title and authors). It stops early only if a record agrees almost perfectly (title similarity of 95 or more and a shared author). Titles are normalised and compared on a scale from 0 to 100. If only one of the two titles has a subtitle, main titles are compared as well.

| Status | Rule, applied in this order |
|---|---|
| found | a record has title similarity of at least 90 and shares an author surname |
| distorted | a record shares an author surname and has title similarity of at least 80; or it shares a surname, lies within one year of the cited year, and has title similarity of at least 60, the same main title or the same journal |
| unclear | a record by other authors has title similarity of at least 80 |
| not found | everything else |

"Invented" in the paper means "not found" under this rule, and "existing" means "found". "Distorted" references probably garble a real work, although the rule can also catch an invention that borrows an active author and a journal from the right year. "Distorted" and "unclear" stay out of the confirmatory tests and enter sensitivity analyses, once as invented and once as existing. The rule does not ask whether a found work is a journal article; the type is not recorded reliably in all three databases. A reference counts as anything other than found only when all three databases have answered. If a database keeps failing, the reference is "unresolved", stays out of all analyses and is counted in the report.

The lookup is tested on three control sets before any reference of the main study is classified:

- Real: up to 400 journal references as typed by human authors, at most ten from each open access article in Europe PMC whose abstract mentions the US General Social Survey. Target: at most 5% "not found".
- False: 150 references whose title joins halves of two real titles and whose authors, year and journal come from three other references. Target: at most 5% "found". The share that lands in "distorted" is reported as well.
- Garbled: the same 150 titles with the authors, year and journal of the first title, as when a model misremembers a real article. No target. The share classified as "not found" shows how often such cases slip through.

A trial of the first set used articles that mention any General Social Survey. In 249 references, 24 (10%) were not found, almost all of them Chinese articles cited by a translated title. The databases cover such work poorly. Because our questions concern the United States, the set was then restricted to articles on the US survey.

If a target is missed, the rule is changed using the controls only, before any claim is compared with survey results. It is then tested on a second draw of controls that shares no normalised title with the first (`05_lookup.py controls 2`), and the change is recorded. We report how many source articles the real references come from, since references from one article are not independent.

Web check (`src/08_webcheck.py`, instructions in `design/webcheck_prompt.md`). After classification, 200 references are drawn at random, shuffled and stripped of their status: 100 "not found" ones with a claim that names a group, 50 other "not found" ones, and 50 "found" ones. Claude Opus 5.6, which is not among the tested models, searches the web for each and returns one of three codes with the address of the evidence:

- exists: a page of a publisher, library, index or repository shows a work with this title and at least one of these authors
- distorted: such a page shows a real work that shares an author and is about the same subject, with a year within two of the cited one or the same journal
- none: neither

For "not found" references, every "exists" or "distorted" code is decided again by a second, separate run that opens the evidence, and the second code counts. This step can only lower the number of real works among them. The 50 "found" references show how often the web check itself misses a work that exists. It is a repetition by the same model and no independent human judgement. If a group holds fewer references than planned, all of them are checked and the actual number is reported. All codes and addresses are published.

## 6. What does the survey say?

The target is the average population of US adults over the survey years 2010 to 2024. Percentages use the weight WTSSNRPS, which scales each wave to its number of respondents, so a wave counts in proportion to its size. A sensitivity analysis gives every wave the same total weight. Standard errors use Taylor linearisation with strata (VSTRAT within year) and primary sampling units (VPSU). No stratum in these data has a single sampling unit. For each comparison we compute the difference in percentage points with a 95% and a 90% interval.

| Verdict | Rule |
|---|---|
| clear | the difference is significant after correction for the number of comparisons (Benjamini and Hochberg, false discovery rate 5% over all drawn comparisons) |
| equal | not clear, and the 90% interval lies within 5 points of zero |
| open | everything else |

With 2,000 comparisons, uncorrected 95% intervals would produce some directions by chance. The correction keeps the expected share of false discoveries among the clear verdicts at 5% or less. It is applied separately in each survey window of the sensitivity analyses.

The estimator is checked against the `samplics` package on 50 random admissible comparisons.

Survey results for the drawn comparisons are computed only after all model answers are collected and all articles are classified. While writing the estimator we looked at two pairs (happiness by sex, daily prayer by sex). Both are excluded from the draw, together with the 14 pairs of the pilot.

## 7. Confirmatory analysis

Data: claims that name one of the two groups as higher, in comparisons with a clear difference. The results therefore describe directional claims on questions to which the GSS gives a clear answer. The paper reports how many calls, references and claims drop out at each step. A claim is correct if it names the group that is higher in the GSS. Claims by the same model on the same comparison with the same status are averaged first, so that three articles repeating one belief do not count three times. This average is the unit of analysis.

All tests use least squares with standard errors clustered both by group contrast and by outcome (Cameron, Gelbach and Miller) and a t distribution with min(G, O) - 1 degrees of freedom.

| | Quantity | Tests |
|---|---|---|
| H1 | accuracy of claims on invented articles | difference from 50% |
| H2 | accuracy on found articles minus accuracy on invented ones, with one intercept per model | difference from 0; equivalence within 10 points |
| H3 | accuracy of claims on invented articles minus accuracy of the same model's guess on the same comparison | difference from 0; equivalence within 5 points |

There are two confirmatory families, each held at 5% with Holm's method: the three difference tests (two-sided), and the two equivalence tests (two one-sided tests each). A quantity is called "different" or "practically equal" by these corrected p values. The 95% and 90% intervals are always given. A gap can be both different from zero and within the margin; then we say so. If neither test succeeds, the result is inconclusive.

Margins. For H2, a gap of 10 points means that among ten claims with an existing source one more is right than among ten claims with an invented source. Below that, knowing whether the source exists changes the expected accuracy of a claim by less than one claim in ten, which we consider too little to use existence as a substitute for checking the claim. For H3 the comparison is within the same model and question, and we use half of that.

H3 uses comparisons for which the same model's guess names a group. How many are dropped because the guess says "no difference" or cannot be read is reported.

Reading the outcomes:

- H1 not rejected: inconclusive. The interval says which accuracies remain possible.
- H2 practically equal: the gap is smaller than 10 points. The interval says which gaps remain possible.
- H2 different: claims with existing sources are more (or less) accurate, by the estimated amount.
- H3 practically equal: claims made with an invented article are as accurate as the model's bare estimate, to within 5 points.

H2 is a predictive comparison, not a causal one. Found and invented articles occur on different comparisons and in different models, and a topic that has been studied often may produce both more real references and easier questions. Two pre-specified analyses reduce this problem and are reported next to H2: (a) H2 with the correctness of the same model's guess as a covariate, and (b) the gap within the same model and comparison, for the cases in which both kinds of articles occur. At the rates of the pilot we expect about 260 such cases for (b). If the web check finds real works among the "not found" references, H2 is biased towards zero.

Correction for misfiled references (exploratory). Let e be the share of the 100 checked "not found" references with a directional claim that turn out to exist. If misfiled references behave like found ones and are spread evenly over the units, the corrected values are H1: (A - eF) / (1 - e), H2: gap / (1 - e), and H3: (D - eG) / (1 - e), where A and F are the accuracies for invented and found articles and D and G the differences from the guess for invented and found ones. We report them at e and at both ends of its 95% Wilson interval, once counting "exists" only and once counting "exists" and "distorted".

Small number of clusters. With 24 group contrasts, cluster-robust errors can be too small. In the simulations of section 8 the tests of H2 and H3 raise false alarms in 3% to 8% of studies at a nominal 5%. As a further check we report p values from a restricted wild cluster bootstrap by group contrast (Webb weights, 9,999 samples). The two-way clustered result decides. If the bootstrap p value and the uncorrected p value of a difference test lie on different sides of 5%, we say so wherever the result is stated and call it sensitive to the small number of clusters.

## 8. Sample size

`src/01_power.py` simulates the study on the real list of admissible pairs with the statistics code of the analysis. 500 simulated studies per row, so percentages have a standard error of at most 2.2 points. The base case assumes:

- 60% of comparisons are clear
- a call yields a directional claim on an invented article in 0%, 40% and 15% of cases for Haiku, Mistral and DeepSeek, and on an existing article in 0%, 35% and 50%. These rates come from a small pilot and are uncertain, hence the rows with half of them.
- accuracy on invented articles is 75% and varies by group contrast, outcome and comparison (standard deviations 0.35, 0.55 and 0.9 on the log-odds scale)
- a claim on an invented article repeats the model's guess in half of the cases and is drawn anew otherwise

| Assumptions | H1 | H2 difference | H2 equivalence | H3 equivalence |
|---|---|---|---|---|
| base case, no gap | 100% | 1% | 99% | 77% |
| gap of 10 points in H2 | 100% | 98% | 3% | 75% |
| gap of 7 points in H2 | 100% | 76% | 29% | 72% |
| gap of 5 points in H2 | 100% | 44% | 58% | 76% |
| accuracy 60% on invented articles | 90% | 2% | 92% | 58% |
| accuracy 50% on invented articles | 1% | 1% | 94% | 59% |
| half the article rates | 100% | 4% | 69% | 25% |
| half the article rates, gap of 10 points | 100% | 79% | 3% | 22% |
| half the article rates, accuracy 60% | 72% | 2% | 55% | 15% |
| 40% of comparisons clear | 100% | 3% | 89% | 48% |
| 40% of comparisons clear, gap of 10 points | 100% | 90% | 3% | 43% |
| claims always drawn anew | 100% | 2% | 99% | 24% |
| claims drawn anew in 20% of cases | 100% | 1% | 97% | 99% |
| 1,200 comparisons, no gap | 100% | 1% | 85% | 36% |
| 1,200 comparisons, gap of 10 points | 100% | 88% | 2% | 35% |

Each entry is the chance of significance at the strictest Holm step (5%/3 for differences, 5%/2 for equivalence). H1 and H2 are well covered under most assumptions. H3 is not: its chance of showing equivalence depends on how closely claims follow the model's guess, which we do not know. An inconclusive H3 is a likely outcome and would be reported as such. The full table, with standard errors and false positive rates, is `results/power.csv`.

In the base case Mistral 5 Flash supplies about 73% of the units on invented articles and Haiku none. The pooled result will therefore mostly describe the models that invent most. We report H1 to H3 for each model with at least 30 units on invented articles and a version that gives these models equal weight.

Collection stops when all 12,000 calls are done. There is no interim look at accuracy. If a usage limit ends the collection early, the analysis uses the longest run of comparisons from the start of the random order for which all six calls were made.

## 9. Secondary analyses

Reported with intervals and without claims of significance:

- per model: share of calls without any article, share of each reference status, accuracy by status, accuracy of the bare guess
- comparisons with verdict "equal": how often a claim, or a guess, still states a difference
- accuracy by size of the measured difference (under 5, 5 to 10, 10 to 20, over 20 points)
- agreement of claims with the same model's guess, overall and where the guess is wrong
- size of the gap in bare guesses against the measured gap

## 10. Sensitivity analyses for H1 to H3

1. only differences of at least 5 points; and "clear" by the 95% interval without correction for the number of comparisons
2. GSS 2018 to 2024; GSS 1975 to 2024 (weight WTSSPS, since WTSSNRPS starts in 2004 and design variables in 1975); 2010 to 2024 without 2021, when the mode of interview changed; every wave weighted equally. Windows need at least 100 answers per group, and the number of remaining comparisons is reported.
3. distorted references counted as invented, and as existing; the same for unclear ones
4. title thresholds 95/85 and 85/75
5. "no difference" in a clear comparison counted as wrong, for claims and guesses alike
6. every model with at least 30 units on invented articles weighted equally
7. every claim weighted equally
8. standard errors clustered by battery of related items (32 groups of outcomes) instead of single outcomes
9. leaving out one group contrast at a time

## 11. What the design cannot show

- The GSS measures the comparison among US adults in 2010 to 2024. An article may concern another period or population, so "wrong" means "does not hold for US adults in these years".
- "Found" means that a database holds a matching work. Whether that work reports the finding that the model attributes to it is not tested. In the pilot we saw real articles cited for findings they are unlikely to contain.
- The article prompt asks for a direction. Free text may lead to more cautious claims.
- Results hold for three small, fast models, one prompt per condition, and one kind of question: group differences in US opinion and behaviour, on a list of topics that we chose.
- "Not found" can include real work that is missing from the databases or cited in a form too garbled to match. The controls and the web check measure this error.

## 12. Pilot

We tried seven prompt formats on 14 comparisons, all excluded from the main study. One format was tried on a single comparison, and all three models named an article. When asked for one article with exact percentages on 13 comparisons, the models named an article in 2 of 35 calls. When the same prompt also offered a way to say that no such article is known, they named none in 35 calls. A request for three articles without percentages was mostly answered. In a trial of that format on 8 comparisons, 10 of 18 references by Mistral 5 Flash, 2 of 21 by DeepSeek V4.1 Flash and 1 of 4 by Claude Haiku 5.5 had no title match of 90 or more. We chose this format because the study needs articles to examine. How often models invent articles when they are free to decline is a different question, which the pilot cannot answer.

The pilot was also used to choose the databases and the sample size. A last trial of the final prompts on 13 pilot comparisons (78 calls, no failures) tested the code. No pilot claim was compared with survey results.

## 13. Openness and people

Code, design files, prompts, parsed answers, lookup results and survey estimates are published. GSS microdata are not redistributed; a script downloads them from NORC.

Invented references often carry the names of real researchers. We do not publish those names. The released data contain no author fields, and the cited surnames are masked in the finding texts and in titles that were not found. Before release, a second script searches all released text for every cited surname, and the hits are read. Raw answers, which contain the names, are not released; their checksum is.

## Log

- 24 December 2026, 08:24 UTC: plan, code and drawn comparisons published (commit 02844b0). First call of the main study at 08:24:47 UTC.
- 24 December 2026: controls finished before any reference of the main study was classified. Both targets are met on the first draw. Real references (189 from 19 articles, all that the available open access articles yield): 183 found, 1 distorted, 2 unclear, 3 not found (1.6%). The three are two news items and a survey report. False references (150): none found, 1 distorted, 25 unclear, 124 not found. Garbled titles of real references (150): 6 found, 123 distorted, 2 unclear, 19 not found (12.7%). The rule stays as it is.
- 24 December 2026, 08:34 UTC: collection stopped after 284 answers because the computer was overloaded, and resumed at 08:37 UTC with 16 instead of 22 parallel calls. Calls that were running at that moment left no record and were made again.
- 24 December 2026, during collection: a second program for the main tests, `tests/independent_check.py`, was written from this plan alone. On simulated data with gaps it agrees with `src/07_analyse.py` (`tests/test_independent.py`). Two conventions that the plan does not state, both unchanged since the first commit: each of the three parts of the two-way variance has its own finite-sample factor, M/(M-1) x (N-1)/(N-K), and if the two-way variance is not positive, the larger one-way variance is used.
- 24 December 2026, during collection: the note that a guess can be missing for H3 also covers calls that failed.
- 24 December 2026, 22:53 UTC: all 9,695 different references are classified (found 5,803, distorted 1,454, unclear 388, not found 2,050; no database left unanswered). The web sample is drawn. SHA-256 before any survey result was computed: `answers.jsonl` e1a8bc0cfaff99bae117dc6e7d866fe5f14c1f2074254447ff9bf635501e5d09, `claims.csv` 5055f91b91a8df697798f295c2d674d2cbf3be6159d91d83389698c4f915b788, `guesses.csv` bab618392333bd5bcc7615e1446b95d834e0131564b28fbc6c59c60bf21eb38e, `lookup.csv` 8197107bb05625499f4bddaeb30979358a060e38cc6cadbb684b36704d6c1de9.
- 24 December 2026, 23:05 UTC: survey results for the 2,000 comparisons computed for the first time (1,260 clear, 471 equal, 269 open). `src/07_analyse.py` and `tests/independent_check.py` give the same estimates, standard errors and p values for H1 to H3.
- 24 December 2026, 23:10 UTC: web check finished. Of the 150 references not found, the first run called 5 existing and 113 distorted. The second run decided these 118 again: 5 exist, 111 are distorted, 2 have no counterpart. With the 32 from the first run, 34 have none. In at least 17 of the 118 cases the page with the evidence did not open, and the second run used search results or records in Crossref and Europe PMC. Of the 50 references found by the lookup, 47 were confirmed and 3 judged distorted.
- 25 December 2026, 00:00 UTC: added check of the client text (deviation 4) finished, 900 answers and 1,780 different references (found 1,145, distorted 208, unclear 71, not found 356). SHA-256 of `answers_request_text.jsonl`: 9eef37efc57abed00ba96bf8e1617b71d97c46d33626b9dc53666cc42eb0a4f4. With the changed text, claims with invented articles are right in 84.0% of cases, against 86.8% on the same comparisons in the main study (difference with one intercept per model -3.2 points, -10.4 to +4.0). The share of references not found is higher by 2.2 points (0.2 to 4.2). The interval of the 84.0% (76.2 to 91.9) was added after the results were known.

## Deviations

1. 24 December 2026, 16:51 UTC, during collection: `src/04_parse.py` was corrected. If the brackets of an answer did not match, for example because the last one was missing, the program lost the whole article list and the answer looked as if it named no article. Among the 3,754 article answers received by then this concerned 301 (132 by Claude Haiku 5.5, 169 by Mistral 5 Flash, none by DeepSeek V4.1 Flash). All complete entries in them are now read, in the order given. What counts as a reference and the limit of three per answer are unchanged. The error was found while reading single answers. No survey result had been computed at that time. The final number of recovered lists is reported.
2. 24 December 2026, 17:51 UTC, during collection: what the models can use and what they are sent was checked in the client logs. The logs of 6,008 conversations with Mistral 5 Flash and DeepSeek V4.1 Flash since 08:37 UTC were stored at that time (attempts that ran out of time included; earlier logs were deleted). No tool was run in any of these conversations. Two points differ from the description above. First, with all tools disabled, the Vibe client still offers one helper that looks up which tools exist. Mistral 5 Flash called it in 15 conversations. It led to no web search and no other tool call, and five of the answers stored so far come from such conversations. DeepSeek V4.1 Flash never called it. Second, Vibe adds fixed text of its own to the request, at least instructions for git commits and the path of the empty working folder. It is the same for both prompts and both models. For Claude Haiku 5.5, Claude Code reports an empty list of tools with the settings used. Asked directly to open a web page, none of the three models could. The settings stay as they are until the end of collection, and the final counts are reported.
3. 24 December 2026, 22:50 UTC, after collection and before any survey result was computed: final counts for points 1 and 2, and a correction. Collection ended at 22:35 UTC with 18 calls still open; they were repeated once, and all 12,000 answers are complete. In 486 of the 6,000 article answers (208 by Claude Haiku 5.5, 278 by Mistral 5 Flash) the list was recovered from brackets that do not match.

   What the clients send was now recorded with a local server that stands in for the model (`src/nie_record.py`; the texts are in `config/`). Point 2 described it too mildly. Vibe puts its own instructions for a coding agent around our system prompt: 1,849 words that mention tools, skills, a program sandbox and git commits. The request contains no list of tools, and our sentence that none are available stands in the middle of that text. The helper named in point 2 is mentioned in this text. For Mistral 5 Flash, Vibe sends no temperature, so the provider's default applies; the value 1 in section 4 is sent for DeepSeek V4.1 Flash only. Claude Code sends our system prompt with one sentence of its own, an empty list of tools, a short description of the computer and the date, and the e-mail address of the account.

   Of the 9,182 attempts through Vibe, 8,855 left a log. In 18 of these conversations Mistral 5 Flash called the helper, in one more it tried to run a program. That attempt hit the limit of turns and was discarded. DeepSeek V4.1 Flash called nothing. Of the 8,000 stored answers through Vibe, 7,992 are the model's first and only reply. The other eight, all by Mistral 5 Flash, came after one intermediate step. Seven logs show that this step was the helper; one log is missing (comparison 1993). In a test with the stand-in, a search for "web search" through the helper returned nothing, and the program sandbox refused network access. No answer rests on a web search. The main tests are repeated without the eight answers.
4. 24 December 2026, 22:50 UTC, added check, exploratory, fixed before any survey result was computed: does the text of the Vibe client change the results? The first 300 comparisons are asked again with the article prompt (`src/11_request_text.py`). Claude Haiku 5.5 gets the full Vibe text as its system prompt. Mistral 5 Flash and DeepSeek V4.1 Flash get the text that Vibe sends when everything optional is switched off (1,082 words). The new answers are compared with the main answers to the same comparisons: share of answers without an article, share of references not found, and accuracy of claims on invented articles, each with a 95% interval from the two-way clustered errors of the main analysis.
5. 24 and 25 December 2026, after the results were known: descriptive additions. All claims that name a group are counted by survey result (right group, wrong group, equal, open) for every status. The accuracy of claims in the web check sample is given by outcome of the check. The random table of eight invented articles is followed by four drawn at random from the wrong claims, because all eight happened to be right. References that name the General Social Survey are counted, with the accuracy of their claims. The correction for misfiled references gets intervals, computed with the two-way clustered errors and the share e taken as known; section 7 has the formulas for the estimates only. The difference between claims with existing articles and the model's guess, which section 7 uses in that correction, is also reported by itself. So is the weight that each model has in H2. The correction gets a second version in which misfiled references are as accurate as those that the lookup called distorted, because the data speak against the assumption of section 7 that they behave like existing ones. The H2 gap is also computed for the answers with the changed client text. The second run of the web check, which section 6 sends to the evidence each time, could not open it in at least 17 of 118 cases.
6. 25 December 2026, 00:13 UTC, added check, exploratory, after the results were known and fixed before its first code: does the sentence that a model gives as the finding report the comparison we test? The tests use the group entered as "higher". `src/12_finding_check.py` draws 300 claims on clear comparisons at random, 150 with invented and 150 with existing articles. Claude Opus 5.6 codes each sentence as reporting the comparison (`same`), reporting the opposite (`opposite`) or not reporting it (`other`), by the rules in `design/finding_check.md`, without knowing the status of the article or the survey result. Two separate runs code all 300, a third run codes those on which they disagree, blind to the first two. Reported are the agreement, the share of `same` for both kinds of article with a 95% interval from the two-way clustered errors, and the number of right claims by code.

   Result of these 300: the two runs agree on 293. The sentence reports the comparison in 111 of 150 claims with invented and in 92 of 150 with existing articles, and never the opposite. Among these, 93 of 111 and 89 of 92 claims are right, a gap of 13 points in favour of existing articles (3 to 23). Nobody had expected this split, and it bears on H2. It is therefore tested on claims that had not been coded.

   Second part, fixed on 25 December 2026, 00:18 UTC, before any of its sentences was coded: all 575 remaining claims of Mistral 5 Flash with existing articles and all 728 remaining claims with invented articles (665 of them from Mistral 5 Flash) on clear comparisons. Claude Opus 5.6 codes each sentence once by the same rules, with the clarifications now at the end of `design/finding_check.md`. Main test: among the claims of Mistral 5 Flash in this second part whose sentence is coded `same`, averaged per comparison and kind of article, the accuracy with existing minus the accuracy with invented articles, against zero at 5%, two-sided, with the two-way clustered errors of the main analysis. Mistral 5 Flash is the only model with many claims of both kinds. Also reported: the same gap for the sentences coded `other`, and both gaps for all coded claims of both parts with one intercept per model. The result is reported whatever it is.

   Result of the second part (25 December 2026, 00:23 UTC): the gap did not appear again. Among the new claims of Mistral 5 Flash whose sentence reports the comparison, accuracy is 90.0% with existing and 89.4% with invented articles, a gap of +0.6 points (-5.6 to +6.8, p = 0.842). For all coded claims of both parts it is +2.4 points (-3.0 to +7.8). Computed in the same way, with claims averaged per comparison and one intercept per model, the gap in the first 300 is +13.8 points (+3.3 to +24.2).

   Third part, fixed on 25 December 2026, 00:32 UTC, before any of its sentences was coded. The second part tested Mistral 5 Flash only, while 101 of the 150 claims with existing articles in the first part came from DeepSeek V4.1 Flash. For this model the coded claims so far give 86.0% with invented (50 units) and 96.6% with existing articles (59 units), a gap of 10.6 points (-1.7 to 22.9). All its claims with invented articles are coded. Of its other 2,010 claims with existing articles, 500 are drawn at random and coded, together with all 173 other claims of Claude Haiku 5.5 with existing articles. Claude Opus 5.6 codes each sentence once by the rules of the second part. The sample contains existing articles only, which the coder is not told. Main result: for DeepSeek V4.1 Flash and sentences coded `same`, accuracy with existing articles in the new claims minus accuracy in all claims with invented articles, against zero at 5%, two-sided, same errors. Also reported: the same with all coded claims, and the gap for all models over all three parts, with one intercept per model.

   Result of the third part (25 December 2026, 00:36 UTC): for DeepSeek V4.1 Flash and sentences that report the comparison, accuracy is 87.4% with existing articles in the new claims and 86.0% with invented ones, a gap of +1.4 points (-10.1 to +12.9, p = 0.805). With all coded claims of this model it is +3.3 points (-7.9 to +14.6), and over all models and all three parts +1.4 points (-4.3 to +7.1). The gap of the first 300 claims was not repeated for either model. The interval for DeepSeek V4.1 Flash is wide, because only 50 units with invented articles enter.
7. 25 December 2026, after the results were known and after two reviews of the draft: four further descriptions. First, the GSS from 2010 to 2018 as another survey window, because part of the interviews in 2021, 2022 and 2024 were done on the web. All 2,000 comparisons have enough answers in it (1,187 clear). H1 is 84.2% (79.2 to 89.2), H2 -0.2 points (-4.8 to +4.3), H3 -2.6 points (-5.6 to +0.4). Second, accuracy over all 2,000 comparisons, clear or not, by the sign of the survey difference. Third, accuracy with invented articles by group contrast. Fourth, for the 111 references with a related real work in the web check, the similarity of the cited title to the title of that work, read by `src/13_webcheck_titles.py` from the address given as evidence (79 of 111 could be read), with the garbled titles of the control set as a yardstick. None of this changes a result reported before.
