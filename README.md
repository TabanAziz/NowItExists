# NowItExists!

Language models sometimes back up a claim with a study that nobody ever did. We do the study.

We ask three models for journal articles on 2,000 questions about US adults, find the articles that do not exist, and check their findings against 22,656 real survey respondents.

The study is under way. The [study plan](PLAN.md) and the [drawn questions](design/topics.csv) were published before the first call of the main study. Results and paper follow here.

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
```

The scripts in `src/` are numbered in the order in which they run. `03_ask.py` needs the command line clients of Claude Code and Mistral Vibe with your own account and makes 12,000 calls.

## Licence

Code: [MIT](LICENSE). Text, figures and released data: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The General Social Survey belongs to NORC at the University of Chicago and is not included.
