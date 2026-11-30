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
| Final notebook | [`acc_reality_check.ipynb`](acc_reality_check.ipynb), built from the course's starter template |
| Database | [`acc.db`](acc.db) (rebuilt and committed by GitHub Actions after every new snapshot) |
| Live API | https://aymanr.pythonanywhere.com ([/docs](https://aymanr.pythonanywhere.com/docs)) |
| Presentation video (≤ 8 min) | _TODO: link (test it in a private window)_ |
| Slides | _TODO: link, if used_ |
| Reflection | End of the final notebook, section 7 |
| Decision log | [`decision_log.md`](decision_log.md) and section 5 of the notebook |

## Data sources

| Source | URL | Pulled |
|---|---|---|
| Bart Torvik team ratings (CSV) | https://barttorvik.com/2027_team_results.csv | Twice a day by the laptop job, one file per day in [`data/raw/torvik/`](data/raw/torvik/). The file name is the snapshot date. _TODO: final date range._ |
| Torvik daily archive (missed days) | `https://barttorvik.com/timemachine/team_results/YYYYMMDD_team_results.json.gz` | Every day from 2026-11-17 on, in [`data/raw/torvik/archive/`](data/raw/torvik/archive/). Used only for snapshot dates without a live download (`ratings.source = 'archive'`). |
| ESPN scoreboard (JSON) | `https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?groups=2&dates=YYYYMMDD&limit=200` | Every date from 2026-11-01 through the day before each run. First full pull: 2026-11-30. _TODO: last pull date._ |
| ESPN summary / box score (JSON) | `https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event=GAME_ID` | Every finished game in the scoreboards |

Raw ESPN JSON is not committed to `main` (about 70 MB). Every run backs it up to the [`raw-data`](../../tree/raw-data) branch as `raw.tar.gz`, and the notebook restores it from there. Torvik snapshots **are** committed, because past days cannot be downloaded again.

## How the data stays current

Torvik refuses downloads from cloud servers (Colab and GitHub Actions both get **403**), while ESPN works from anywhere. The work is split accordingly:

1. **Laptop job (Torvik).** `scripts/save_torvik_snapshot.py --backfill --push` saves the day's ratings CSV and fills any missed day from Torvik's archive, then commits and pushes. `scripts/install_torvik_schedule_mac.sh` installs it with launchd at 7:05 am and 7:05 pm. If the Mac is asleep at that time, the job runs once it wakes. Log: `~/Library/Logs/acc-torvik.log`.
2. **GitHub Actions (ESPN, database, API).** [`.github/workflows/refresh-data.yml`](.github/workflows/refresh-data.yml) runs on every snapshot push and every morning at 8:17 am Eastern. It pulls new ESPN games and box scores, rebuilds `acc.db`, and commits it. If the `PA_API_TOKEN` secret is set, it also uploads `acc.db` to PythonAnywhere and reloads the API (`scripts/deploy_pythonanywhere.py`).
3. **Alarm.** The workflow's last step fails when the newest snapshot is more than two days old, and GitHub emails the repo owner about the failed run.

## How to run

```bash
git clone https://github.com/aymanr8-dot/acc-reality-check.git
cd acc-reality-check
pip install -r requirements.txt

bash scripts/install_torvik_schedule_mac.sh    # once, on a Mac: daily Torvik snapshots (see above)
python scripts/run_pipeline.py                 # pull new games, rebuild acc.db, copy it to api/
jupyter notebook acc_reality_check.ipynb       # or open it in Colab; the first cell clones the repo
```

In Colab, the notebook clones the repo, restores the raw ESPN files from the `raw-data` branch, and reads the Torvik snapshots committed to the repo. The Torvik download cell prints a 403 note in Colab and moves on. Set `ACC_DOWNLOAD=0` to run fully offline from the saved files.

Running the pipeline again on a later date adds the new games and creates no duplicates. Every table has a primary key, and the load uses `INSERT OR REPLACE`. Section 3 of the notebook shows that loading twice leaves every row count unchanged.

Offline test: `python -m tests.test_pipeline` builds fake raw data shaped like the real sources. It runs the pipeline twice, all the queries, and every API route, without touching `data/` or `acc.db`.

## Repository layout

```
acc_reality_check.ipynb   final notebook (pipeline → SQL answers → charts → reflection)
acc.db                    the database our answers and API came from
acc/                      pipeline code: extract.py, crosswalk.py, transform.py, load.py, pipeline.py, schema.sql
sql/                      one query file per question (q1 … q6)
api/                      main.py + requirements.txt for PythonAnywhere (upload acc.db next to main.py)
scripts/                  save_torvik_snapshot.py (laptop job), install_torvik_schedule_mac.sh, run_pipeline.py,
                          deploy_pythonanywhere.py, check_snapshot.py
.github/workflows/        refresh-data.yml: ESPN pull, rebuild acc.db, deploy to PythonAnywhere
data/raw/                 saved raw responses (torvik/ and torvik/archive/ committed; espn/ on the raw-data branch)
tests/                    offline end-to-end test with synthetic data
decision_log.md           every transform decision and the rows it affected
```

## Database tables (`acc.db`)

| Table | One row per | Key | Holds |
|---|---|---|---|
| `teams` | team | `espn_id` | ESPN name, display name, abbreviation, Torvik name, `is_acc` |
| `team_crosswalk` | source spelling | `(source, source_name)` | which ESPN or Torvik spelling belongs to which team, and how it was matched |
| `ratings` | team per snapshot date | `(snapshot_date, team)` | source (live/archive), record, adjoe, adjde, adj_em, barthag, barthag_rank, adjt, sos, WAB, for every D-I team |
| `games` | game | `game_id` | Eastern date, UTC start time, home/away ids, scores, neutral site |
| `team_games` | team per game | `(game_id, team_id)` | site, points for/against, margin, win, box-score totals, possession estimates |
| `player_games` | player per game | `(game_id, athlete_id)` | minutes, points, rebounds, assists, steals, blocks, turnovers, shooting |

## API

FastAPI app in [`api/main.py`](api/main.py). It reads only `acc.db`, so it never contacts Torvik or ESPN. Every query uses `?` placeholders. `/docs` lists all five routes.

| Route | Returns |
|---|---|
| `/teams` | All 18 ACC teams with record, efficiency margin, average opponent Barthag, and our label (definitions below) |
| `/teams/{team}` | One team's summary and last five games (opponent, margin). Accepts a name, Torvik name, abbreviation, or ESPN id. Unknown team → **404** |
| `/games?date=YYYY-MM-DD` | Every game on that Eastern date with both teams and scores. Bad date → **400** |
| `/matchup?a=...&b=...` | Both teams' current ratings, the favorite (higher Barthag), and the efficiency-margin gap |
| `/leaders?stat=...` | ACC players ranked per game by `points`, `rebounds`, `assists`, `steals`, or `blocks`. Any other stat → **400** |

**Our labels** (`label_for` in `api/main.py`; checked in this order). Opponent strength is the average Barthag of the opponents played, where 0.5 is an average Division I team.

| Label | Rule |
|---|---|
| Unbeaten, soft schedule | no losses, opponents below 0.45 |
| Unbeaten and tested | no losses, opponents 0.45 or better |
| Record flatters them | won at least 75% of games, efficiency margin under +10 |
| Built on a soft schedule | won at least 75% of games, opponents below 0.45 |
| Earned it | won at least 75% of games, opponents 0.5 or better, margin +15 or better |
| Better than their record | lost 2 or more games (or won under 80%), margin +15 or better |
| About as good as their record | everything else |

Run locally: `cd api && uvicorn main:app --reload`, then open http://127.0.0.1:8000/docs.

### Deploying to PythonAnywhere (account `aymanr`)

One time, in a PythonAnywhere Bash console (from the course deploy how-to):

```bash
pip install --upgrade pythonanywhere
mkdir -p ~/my_fastapi ~/.virtualenvs
python3.10 -m venv ~/.virtualenvs/my_venv
~/.virtualenvs/my_venv/bin/pip install "uvicorn[standard]" fastapi
pa website create --domain aymanr.pythonanywhere.com --command '/home/aymanr/.virtualenvs/my_venv/bin/uvicorn --app-dir /home/aymanr/my_fastapi --uds ${DOMAIN_SOCKET} main:app'
```

Then upload the code and the database, either through the Files tab (`api/main.py` and `acc.db` into `~/my_fastapi/`, followed by `pa website reload --domain aymanr.pythonanywhere.com`) or from a laptop:

```bash
export PA_USERNAME=aymanr PA_API_TOKEN=...      # Account -> API Token on PythonAnywhere
python scripts/deploy_pythonanywhere.py --code   # uploads main.py, requirements.txt, acc.db; reloads; tests /teams
```

**Automatic refresh (set up Nov 30):** a daily PythonAnywhere scheduled task runs `bash ~/acc-reality-check/scripts/pa_refresh.sh` at 13:45 UTC (8:45 am Eastern), after the morning GitHub Actions build. It pulls the newest `acc.db` and `main.py` from this repo, copies them into `~/my_fastapi`, reloads the site, and checks `/teams`. The task log is on PythonAnywhere's Tasks tab.

Alternatively, to redeploy after every pipeline run instead of once a day, add the same token as a repository secret named `PA_API_TOKEN` (GitHub → Settings → Secrets and variables → Actions). The workflow uses the username `aymanr` unless a `PA_USERNAME` variable says otherwise.
