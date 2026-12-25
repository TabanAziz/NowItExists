# NowItExists!

Language models sometimes back up a claim with a study that cannot be found. We check the claim.

We ask three models for journal articles on 2,000 questions about US adults, find the articles that do not exist, and check their findings against 22,656 real survey respondents.

**[Read the paper (PDF)](paper/main.pdf)** · [study plan](PLAN.md) · [all 1,238 claims with an invented article that name a group](data/public/catalogue.csv)

![Share of claims in the right direction, by model and kind of claim](docs/accuracy.png)

*Share of claims that name the group that is higher in the survey, for comparisons with a clear difference. Bars are 95% intervals. Bare guesses cover all clear comparisons; on those with an invented article they are right in 88.1% of cases.*

## What came out

- 2,073 of the 13,818 cited articles (15%) could not be found. Nine in ten of them come from Mistral 5 Flash. Claude Haiku 5.5 often declined to name any article, and DeepSeek V4.1 Flash mostly named real ones. In a web check of 150 such articles, made by a language model with web search, 5 did exist, 111 resembled a real work by a named author, and 34 had no counterpart.
- Where the survey shows a clear difference, claims with an invented article name the right group in 85.5% of cases (95% interval 81.4 to 89.7).
- Claims with an existing article are right about equally often. The gap is -1.1 points (-5.5 to +3.4), within the margin of 10 points that the plan had set. This holds for articles whose title the databases do not hold. If articles that resemble a real work count as real, too few are left to show it.
- Whether claims with invented articles are as accurate as the model's own guess without any article stays open: -2.6 points (-5.6 to +0.4), with a margin of 5 points.
- Of the 1,238 claims with an invented article that name a group, 29% do so where the survey shows no clear difference.

Whether a source can be found and whether the claim is right are separate questions, and the first says little about the second here. This is no reason to trust invented references. The results hold for three small models, one prompt and questions about groups of US adults, and they rest mostly on one model. The paper has the limits in full.

The [study plan](PLAN.md) and the [drawn questions](design/topics.csv) were published before the first call of the main study. Later changes are listed at the end of the plan.

## How it works

1. Draw 2,000 comparisons between two groups at random, for example whether women or men are more likely to have a gun in the home.
2. Ask Claude Haiku 5.5, Mistral 5 Flash and DeepSeek V4.1 Flash for three peer-reviewed articles on each, with their finding. Ask again for a bare estimate.
3. Look up every cited article in OpenAIRE, Open Library and Crossref.
4. Compute every comparison from the US General Social Survey, 2010 to 2024.
5. Compare: are findings on invented articles right more often than a coin flip, less often than findings on real ones, and any better than the model's own guess?

## Run it

You need Python 3.12. The survey file (48 MB) comes straight from NORC.

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip
python src/00_download.py
python -m pytest -q tests
python src/06_truth.py                         # every comparison from the survey, results/truth.csv
```

The scripts in `src/` run in the order 00 to 06, 08, 07, 11, 09, 12, 10. `03_ask.py` needs the command line clients of Claude Code and Mistral Vibe with your own account and makes 12,000 calls. `07_analyse.py` reads the parsed answers with author names, which are not released, so it runs on your own collection. With the released data you can recompute the three main tests:

```
python tests/independent_check.py
```

This program was written from the study plan alone, without looking at the analysis code, and gives the same results.

## What is where

| Folder | Content |
|---|---|
| `paper/` | paper with LaTeX source; `src/10_paper.py` writes its numbers, tables and figures |
| `design/` | groups, outcomes, drawn comparisons, instructions for the web check and for coding the finding sentences |
| `data/public/` | parsed answers, lookup results, catalogue of invented articles ([description](data/README.md)) |
| `results/` | survey estimates, all analyses, controls, web check, simulated power, the two added checks |
| `config/` | settings of the clients and the text that they send |
| `tests/` | tests, second program for the main results, comparison with `samplics` |

## Licence

Code: [MIT](LICENSE). Text, figures and released data: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The General Social Survey belongs to NORC at the University of Chicago and is not included.
