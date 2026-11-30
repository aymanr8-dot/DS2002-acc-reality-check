# Decision log

Every decision that changed the data, the reason for it, and how many rows it affected. The pipeline
generates the counts. Section 5 of the final notebook prints the current numbers from one clean run.
The counts below come from the **Nov 30 run** (games Nov 1 to Nov 29). Copy the final numbers in here
after the last run before submitting.

| # | Step | Decision | Why | Rows affected (Nov 30) |
|---|------|----------|-----|---------------|
| 1 | Crosswalk | Key every team on ESPN's numeric `team.id`. Match Torvik names exactly first, then after normalizing (lowercase, periods removed, a trailing "St." read as "State"), then from a hand-fix list. | ESPN writes `NC State`, `Miami`, `Florida State`; Torvik writes `N.C. State`, `Miami FL`, `Florida St.`. | 117 exact, 19 normalized, 8 by hand, of 145 ESPN teams |
| 2 | Crosswalk | Hand fixes (`MANUAL_FIXES` in `acc/crosswalk.py`): Miami → Miami FL, UConn → Connecticut, UAlbany → Albany, Ole Miss → Mississippi, Loyola Maryland → Loyola MD, East Texas A&M, plus two found on the first real run: **American University → American** and **Texas A&M-Corpus Christi → Texas A&M Corpus Chris** (Torvik truncates the name). | The automatic pass printed these as unmatched. Each target is checked to exist in Torvik's file, so a wrong fix shows up as unmatched instead of a silent bad join. | 8 teams |
| 3 | Crosswalk | The run fails unless all 18 ACC schools match, no two ESPN teams share a Torvik row, and every unmatched opponent has been confirmed non-Division I by hand (`CONFIRMED_NON_D1`). | A silent miss would drop an ACC team from every join, or mislabel a real D-I opponent as unrated. | 0 unmatched |
| 4 | Unrated opponents | **Adams State** (Division II, played California on Nov 2) has no Torvik rating. Keep the game in records and margins, but leave it out of average opponent Barthag (Q2) and the favorite test (Q6), and report the count per team. | No Barthag exists for it. Treating it as 0 would make the schedule look softer, and dropping the game would change California's record. Q2 discusses what this does to California's rank. | 1 team, 1 game |
| 5 | Games | Keep only final games (`status.type.completed`). The extract stops at yesterday (Eastern), so no game is saved while still in progress. | Scheduled and in-progress games carry placeholder scores. | 0 dropped |
| 6 | Games | De-duplicate on `game_id`. | A late game can appear on two consecutive scoreboard dates. | 0 duplicates |
| 7 | Dates | Convert `start_utc` to `America/New_York` and use the **Eastern** date as `game_date`. | Evening tip-offs carry the next day's date in UTC. | **97 of 145 games** would otherwise be a day off |
| 8 | Site | `site = 'neutral'` whenever `neutralSite` is true, otherwise home/away. | ESPN still labels one team "home" at neutral sites (early-season tournaments). | 44 neutral-site games |
| 9 | Box scores | Split `made-attempted` text such as `29-63` into two numbers. Possessions = FGA − OREB + TO + 0.475·FTA, using `totalTurnovers`. One possession count per game = the average of both teams' estimates. | Formula from Appendix A of the brief. | 0 team-games without a box score |
| 10 | Players | Skip players listed in the box score who did not play (`didNotPlay` or an empty stats list). Keep the athlete id as the key, because two players can share a name. | They have no minutes or points to report. | 1,287 skipped; 3,199 kept |
| 11 | Ratings | Keep every Division I team (365) in every snapshot, with `snapshot_date` in the primary key. Rename Torvik's second `rank` column (`rank.1`) to `barthag_rank`. | Opponents need ratings too, and Q6 needs dated snapshots. | 365 rows per snapshot; 13 snapshots = 4,745 rows |
| 12 | Torvik access | Torvik answers **403** to cloud servers: Colab, and GitHub Actions (tested Nov 30). Snapshots therefore come from a scheduled job on a team laptop (`scripts/save_torvik_snapshot.py`, run twice a day by launchd), which pushes them to the repo. | Without them we have no ratings history for Q6. | — |
| 13 | Missed snapshot days | Rebuild missed days from Torvik's own daily archive (`timemachine/team_results/YYYYMMDD_team_results.json.gz`, same 45 columns as the CSV). Archive day *D* is stored as the snapshot dated *D + 1*, because it holds the ratings after *D*'s games, the same file a morning download on *D + 1* returns. `ratings.source` records `live` or `archive`. The pipeline compares archive day *D* with our live download on *D + 1* wherever both exist. | Saving snapshots by hand twice a week left gaps, and Q6 needs a snapshot before every game. The archive is Torvik's own published record, not an estimate. | 12 of 13 snapshot dates (Nov 18–29) from the archive, 1 live (Nov 30). Archive Nov 29 vs. live Nov 30: identical. |
| 14 | Q6 date rule | Use the latest snapshot dated strictly **before** the game's Eastern date. | A snapshot taken on the day of a game may already include its result. | 57 games tested, 11 snapshots used |

Raw ESPN JSON is not committed to `main` because it is large and the notebook can rebuild it. The scheduled workflow
keeps every raw response on the `raw-data` branch (`raw.tar.gz`), and the notebook restores from it.
Torvik snapshots **are** committed, because past days cannot be downloaded again.
