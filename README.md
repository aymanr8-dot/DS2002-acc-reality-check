# ACC Reality Check

**DS2002 · Fall 2026 · Capstone.** Which ACC men's basketball teams are as good as their records, and which ones have built their records on easy opponents?

We combine Bart Torvik's daily team ratings with ESPN game results and box scores, keep everything in a SQLite database (`acc.db`), answer six questions with SQL, and publish the results as a FastAPI web API.

## Team

| Member | Owns |
|---|---|
| Ayman Haque | Ratings CSV and name crosswalk; SQLite schema and queries; Chart 4 (drawn from the API) |
| Esther Man | ESPN pulls and box scores; API and PythonAnywhere deploy |

## Deliverables

| | |
|---|---|
| Final notebook | [`acc_reality_check.ipynb`](acc_reality_check.ipynb) |
| Database | [`acc.db`](acc.db) |
| Live API | _TODO: https://YOUR-USERNAME.pythonanywhere.com_ ([/docs](#)) |
| Presentation video (≤ 8 min) | _TODO: link (test it in a private window)_ |
| Slides | _TODO: link, if used_ |
| Reflection | End of the final notebook, section 6 |
| Decision log | [`decision_log.md`](decision_log.md) and section 2 of the notebook |

## Data sources

| Source | URL | Pulled |
|---|---|---|
| Bart Torvik team ratings (CSV) | https://barttorvik.com/2027_team_results.csv | One file per snapshot day in [`data/raw/torvik/`](data/raw/torvik/); file names carry the dates. _TODO: list dates._ |
| ESPN scoreboard (JSON) | `https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?groups=2&dates=YYYYMMDD&limit=200` | Every date from 2026-11-01 through _TODO: last pull date_ |
| ESPN summary / box score (JSON) | `https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event=GAME_ID` | Every finished game in the scoreboards |

Raw ESPN JSON is not committed (it is large, and the notebook rebuilds it). Torvik snapshots **are** committed, because past days cannot be downloaded again and Q6 depends on them.

## How to run

```bash
git clone https://github.com/aymanr8-dot/acc-reality-check.git
cd acc-reality-check
pip install -r requirements.txt

python scripts/save_torvik_snapshot.py   # at least twice a week; commit data/raw/torvik/
python scripts/run_pipeline.py           # pulls new games, rebuilds acc.db, copies it to api/
jupyter notebook acc_reality_check.ipynb # or open it in Colab; the first cell clones the repo
```

Torvik returns **403 Forbidden** to Colab's servers. Save snapshots from a laptop, or download the CSV in a browser and save it as `data/raw/torvik/torvik_YYYY-MM-DD.csv`.

Running the pipeline again on a later date adds the new games and creates no duplicates. Every table has a primary key, and the load uses `INSERT OR REPLACE`. The notebook shows that a second load leaves every row count unchanged.

Offline test: `python -m tests.test_pipeline` builds fake raw data shaped like the real sources. It runs the pipeline twice, all six queries, and every API route, without touching `data/` or `acc.db`.

## Repository layout

```
acc_reality_check.ipynb   final notebook (pipeline → SQL answers → charts → reflection)
acc.db                    the database our answers and API came from
acc/                      pipeline code: extract.py, crosswalk.py, transform.py, load.py, pipeline.py, schema.sql
sql/                      one query file per question (q1 … q6)
api/                      main.py + requirements.txt for PythonAnywhere (upload acc.db next to main.py)
scripts/                  save_torvik_snapshot.py, run_pipeline.py
data/raw/                 saved raw responses (torvik/ committed, espn/ ignored)
tests/                    offline end-to-end test with synthetic data
decision_log.md           every transform decision and the rows it affected
```

## Database tables (`acc.db`)

| Table | One row per | Key | Holds |
|---|---|---|---|
| `teams` | team | `espn_id` | ESPN name, display name, abbreviation, Torvik name, `is_acc` |
| `team_crosswalk` | source spelling | `(source, source_name)` | which ESPN or Torvik spelling belongs to which team, and how it was matched |
| `ratings` | team per snapshot date | `(snapshot_date, team)` | record, adjoe, adjde, adj_em, barthag, barthag_rank, adjt, sos, WAB, for every D-I team |
| `games` | game | `game_id` | Eastern date, UTC start time, home/away ids, scores, neutral site |
| `team_games` | team per game | `(game_id, team_id)` | site, points for/against, margin, win, box-score totals, possession estimates |
| `player_games` | player per game | `(game_id, athlete_id)` | minutes, points, rebounds, assists, steals, blocks, turnovers, shooting |

## API

FastAPI app in [`api/main.py`](api/main.py). It reads only `acc.db`, so it never contacts Torvik or ESPN. Every query uses `?` placeholders. `/docs` lists all five routes.

| Route | Returns |
|---|---|
| `/teams` | All 18 ACC teams with record, efficiency margin, average opponent Barthag, and our label (e.g. "Unbeaten, soft schedule") |
| `/teams/{team}` | One team's summary and last five games (opponent, margin). Accepts a name, Torvik name, abbreviation, or ESPN id. Unknown team → **404** |
| `/games?date=YYYY-MM-DD` | Every game on that Eastern date with both teams and scores. Bad date → **400** |
| `/matchup?a=...&b=...` | Both teams' current ratings, the favorite (higher Barthag), and the efficiency-margin gap |
| `/leaders?stat=...` | ACC players ranked per game by `points`, `rebounds`, `assists`, `steals`, or `blocks`. Any other stat → **400** |

Run locally: `cd api && uvicorn main:app --reload`, then open http://127.0.0.1:8000/docs.
Deploy: follow the course deploy how-to (Dec 2 studio). Upload `api/main.py`, `api/requirements.txt` and `acc.db` to PythonAnywhere. After each pipeline run, upload the new `acc.db` and reload the site.
