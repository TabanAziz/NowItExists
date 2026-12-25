# Released data

`topic` is the number of the comparison in `design/topics.csv` (1 to 2,000). "First" and "second" are the two groups in the order shown to the models. `model` is `haiku` (Claude Haiku 5.5), `mistral` (Mistral 5 Flash) or `deepseek` (DeepSeek V4.1 Flash).

| File | One row per | Content |
|---|---|---|
| `public/claims.csv` | cited article | title, year, journal and finding as the model gave them; `side` is the group that the model called higher (`first`, `second`), or `none` for no difference, `not_reported`, `unreadable`; `status` is the result of the lookup (`found`, `distorted`, `unclear`, `not_found`); `score` is the title similarity of the best record, `score_author` that of the best record with a shared author; `record_*` describes the matching record |
| `public/guesses.csv` | bare guess | group called higher and the two guessed percentages |
| `public/calls.csv` | call | prompt (`arm`: `cite` or `guess`), whether the answer could be read, whether its list was `recovered` from brackets that do not match, number of references, client and version, time, cost; `attempts` counts those of the last run only, so its sum for Vibe (9,128) is 54 below the 9,182 attempts in all, because 18 calls had failed in an earlier run |
| `public/catalogue.csv` | claim on an invented article that names a group | what the article is said to have found, next to the percentages in the survey |
| `public/claims_client_text.csv`, `public/calls_client_text.csv` | cited article, call | the added check: the first 300 comparisons asked again with other client text, same columns as above |
| `public/raw_answers.sha256` | | checksums of the raw answers |
| `../results/truth.csv` | comparison and survey window | `window` is `main` (2010 to 2024), `before_web` (2010 to 2018), `recent` (2018 to 2024), `all` (1975 to 2024), `without_2021` or `equal_waves` (every wave weighted equally); percentages of both groups, difference, standard error, intervals, verdict |
| `../results/finding_check.csv` | coded finding sentence | whether the sentence reports the comparison (`same`, `opposite`, `other`), with the runs of the first 300 (`part` 1); `part` 2 and 3 were coded once; rules in `design/finding_check.md` |
| `../results/webcheck.csv` | reference in the web check | codes of the first and second run and the address of the evidence |
| `../results/webcheck_titles.csv` | reference with a related real work | similarity of the cited title to the title of that work (0 to 100), where it could be read |

Many invented articles carry the names of real researchers. The files therefore have no author column, and the cited surnames are replaced by `[author]` in the findings and in titles that do not belong to a real article. The web check file gives a title only for works that exist, because the other addresses lead to pages about the people named. The raw answers contain the names and are not released.

`src/00_download.py` fetches the survey data from NORC into `data/raw`. They are not part of this repository.
