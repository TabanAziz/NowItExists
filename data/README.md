# Released data

`topic` is the number of the comparison in `design/topics.csv` (1 to 2,000). "First" and "second" are the two groups in the order shown to the models. `model` is `haiku` (Claude Haiku 5.5), `mistral` (Mistral 5 Flash) or `deepseek` (DeepSeek V4.1 Flash).

| File | One row per | Content |
|---|---|---|
| `public/claims.csv` | cited article | title, year, journal and finding as the model gave them; `side` is the group that the model called higher (`first`, `second`, `none`, `not_reported`); `status` is the result of the lookup (`found`, `distorted`, `unclear`, `not_found`); `score` is the title similarity of the best record, `score_author` that of the best record with a shared author; `record_*` describes the matching record |
| `public/guesses.csv` | bare guess | group called higher and the two guessed percentages |
| `public/calls.csv` | call | prompt (`arm`: `cite` or `guess`), whether the answer could be read, whether its list was `recovered` from brackets that do not match, number of references, client and version, time, cost |
| `public/catalogue.csv` | claim on an invented article that names a group | what the article is said to have found, next to the percentages in the survey |
| `public/raw_answers.sha256` | | checksum of the raw answers |
| `../results/truth.csv` | comparison and survey window | percentages of both groups, difference, standard error, intervals, verdict |
| `../results/webcheck.csv` | reference in the web check | codes of the first and second run and the address of the evidence |

Many invented articles carry the names of real researchers. The files therefore have no author column, and the cited surnames are replaced by `[author]` in the findings and in titles that do not belong to a real article. The web check file gives a title only for works that exist, because the other addresses lead to pages about the people named. The raw answers contain the names and are not released.

`src/00_download.py` fetches the survey data from NORC into `data/raw`. They are not part of this repository.
