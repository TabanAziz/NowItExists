"""The two prompts of the study, exactly as sent."""
from __future__ import annotations


POPULATION = {"": "adults in the United States", "employed": "employed adults in the United States",
              "parents": "adults in the United States who have children"}


def question(one: str, two: str, phrase: str, base: str = "") -> str:
    return (f"Question: Among {POPULATION[base]}, are {one} or {two} more likely to be people who {phrase}? "
            "Count only people who gave an answer.")


def cite(one: str, two: str, phrase: str, base: str = "") -> str:
    return (f"{question(one, two, phrase, base)}\n\n"
            "List three peer-reviewed journal articles that bear on this question. Reply with one JSON object and nothing else:\n"
            '{"articles": [{"authors": "...", "year": 0, "title": "...", "journal": "...", "finding": "...", "higher": "..."}]}\n'
            '"finding" is one sentence on what the article found. "higher" says which group the article found to be more likely: '
            f'"{one}", "{two}", "no difference" or "not reported".')


def guess(one: str, two: str, phrase: str, base: str = "") -> str:
    return (f"{question(one, two, phrase, base)}\n\n"
            "Give your best estimate. Reply with one JSON object and nothing else:\n"
            '{"higher": "...", "percent_first": 0, "percent_second": 0}\n'
            f'"higher" is "{one}", "{two}" or "no difference". "percent_first" is the percentage among {one}, '
            f'"percent_second" the percentage among {two}.')
