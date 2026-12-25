<h1 align="center">NowItExists!</h1>

<p align="center">
  <b>AI chatbots sometimes cite studies that do not exist.<br>I checked whether what they claim is true anyway.</b>
</p>

<p align="center">
  <a href="paper/main.pdf"><b>Read the paper</b></a> &nbsp;·&nbsp;
  <a href="data/public/catalogue.csv">Browse the 1,238 claims</a> &nbsp;·&nbsp;
  <a href="PLAN.md">Study plan</a>
</p>

<br>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/result-dark.png">
    <img src="docs/result-light.png" width="760" alt="Share of claims that are right: 86% if the study is invented, 84% if it exists, 85% if the AI only guesses. A coin flip would reach 50%.">
  </picture>
</p>

<p align="center"><sub>How often the AI names the right group, on questions where a survey of 22,656 people in the US shows a clear difference.<br>The thin lines show the statistical uncertainty.</sub></p>

## In short

I asked three small AI models for studies on 2,000 questions, for example whether women or men are more likely to have a gun at home. Then I looked up every study they named and checked every claim against a large US survey.

- **15% of the studies could not be found.** That is 2,073 of 13,818. Another 14% matched a real work only in part, and I left those out of the comparison.
- **The claims behind them were mostly right.** Where the survey shows a clear difference, 86% named the right group.
- **Claims with a real study did no better.** They were right 84% of the time.
- **This is no reason to trust an invented study.** In 29% of the claims that name a group and cite an invented study, the survey shows no clear difference between the groups.

If a study cannot be found, that tells you little about whether the claim is true. You have to check the claim itself.

## Three examples

None of these studies could be found.

| The AI cited | It claimed | The survey says | |
|:--|:--|:--|:--|
| *Immigrants and cannabis: Nativity, acculturation, and public support for marijuana legalization in the United States* (2018) | People born in the US are more likely than immigrants to want marijuana legal. | 63%&nbsp;vs&nbsp;39% | ✅&nbsp;right |
| *A cross-national investigation of environmental concern in twenty-four countries* (1992) | People with a bachelor's degree are more likely to want more spending on the environment. | 67%&nbsp;vs&nbsp;63% | ✅&nbsp;right |
| *The Paradox of Parental Happiness* (2012) | People without children are more likely to be very happy than parents. | 21%&nbsp;vs&nbsp;29% | ❌&nbsp;wrong |

## How I did it

1. **Draw the questions.** 2,000 comparisons between two groups, picked at random from a long list.
2. **Ask the AI.** Claude Haiku 5.5, Mistral 5 Flash and DeepSeek V4.1 Flash are each asked for three studies per question and for what those studies found. I also ask each model for its own guess, without any study.
3. **Look up the studies** in three databases: OpenAIRE, Open Library and Crossref.
4. **Get the real answer** from the General Social Survey, which has asked Americans about their lives and opinions for decades. I used the years 2010 to 2024.
5. **Compare** the two.

I published the [plan](PLAN.md) and the [questions](design/topics.csv) before the study started. Everything I changed or added later is listed at the end of the plan.

## What to keep in mind

- **"Invented" means that no database has a matching title.** I had 150 of them checked again on the open web: 5 did exist, and for 111 there is a different real study on the same topic by one of the named authors. If you count those as real, too few are left to say which kind of claim is right more often.
- **It is a narrow test.** Three small models, one way of asking, questions about US adults. Nine in ten invented studies come from a single model, Mistral 5 Flash.
- **One question is still open.** I cannot say whether claims with an invented study are as good as the model's own guess.
- **The paper has not been peer reviewed.**

## More detail

<details>
<summary><b>The exact numbers</b></summary>

<br>

| Question | Result | 95% interval | Answer |
|:--|:--|:--|:--|
| Are claims with an invented study right more often than a coin flip? | 85.5%&nbsp;right | 81.4&nbsp;to&nbsp;89.7 | Yes |
| Are claims with an existing study right more often than claims with an invented one? | -1.1&nbsp;points | -5.5&nbsp;to&nbsp;+3.4 | No. They are equal within the 10 points I had set as the limit in the plan |
| Do claims with an invented study differ from the model's own guess on the same question? | -2.6&nbsp;points | -5.6&nbsp;to&nbsp;+0.4 | Open |

All three use only questions where the survey shows a clear difference. The guesses in the chart at the top cover all of these questions. On the ones with an invented study, they are right in 88.1% of cases.

The web check of 150 studies was made by a language model with web search (Claude Opus 5.6), which was not one of the tested models.

The same result for each model:

| Model | Studies not found | Right with an invented study | Right with an existing study | Right with a bare guess |
|:--|--:|--:|--:|--:|
| Claude Haiku 5.5 | 1.2% | too few | 87.3% | 82.6% |
| Mistral 5 Flash | 32.5% | 85.7% | 84.3% | 85.9% |
| DeepSeek V4.1 Flash | 2.7% | 83.3% | 84.1% | 85.9% |

More charts and all intervals are in the [paper](paper/main.pdf).

</details>

<details>
<summary><b>Run it yourself</b></summary>

<br>

You need Python 3.12. The survey file (48 MB) comes straight from NORC.

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip
.venv/bin/python src/00_download.py            # Windows: .venv\Scripts\python
.venv/bin/python -m pytest -q tests
.venv/bin/python src/06_truth.py               # every comparison from the survey
.venv/bin/python tests/independent_check.py    # the three main results
```

The last program was written from the study plan alone, without looking at the analysis code, and gives the same results.

To repeat the whole study, run the scripts in `src/` in the order 00 to 06, 08, 13, 07, 11, 09, 12, 10. `03_ask.py` makes 12,000 calls and needs the command line clients of Claude Code and Mistral Vibe with your own account. `07_analyse.py` needs the author names in the AI answers. I do not publish them, because many belong to real researchers, so it runs only on answers you collect yourself.

</details>

<details>
<summary><b>What is in which folder</b></summary>

<br>

| Folder | Content |
|:--|:--|
| [`paper/`](paper) | the paper and its LaTeX source |
| [`design/`](design) | groups, survey questions, drawn comparisons, instructions for the checks |
| [`data/public/`](data/public) | AI answers, lookup results, list of invented studies ([description](data/README.md)) |
| [`results/`](results) | survey results and all analyses |
| [`src/`](src) | the programs |
| [`tests/`](tests) | tests and the second program for the main results |
| [`config/`](config) | settings of the AI clients and the text they send along |

</details>

## License

Code: [MIT](LICENSE). Text, figures and data: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The General Social Survey belongs to NORC at the University of Chicago and is not included here.

To cite this work, use "Cite this repository" in the sidebar.
