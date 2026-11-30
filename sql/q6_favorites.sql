-- Q6. Does the rating predict the winner?
-- For every game after our first snapshot, use the latest snapshot taken strictly BEFORE the game's
-- Eastern date (a snapshot dated the same day might already include that game), call the team with
-- the higher Barthag the favorite, and count how often the favorite won.
-- Games with an unrated team or a Barthag tie are not tested.
WITH g AS (
    SELECT g.*,
           (SELECT MAX(snapshot_date) FROM ratings WHERE snapshot_date < g.game_date) AS snap
    FROM games g
),
rated AS (
    SELECT g.game_id, g.game_date, g.snap,
           rh.barthag AS home_barthag, ra.barthag AS away_barthag,
           g.home_score, g.away_score
    FROM g
    JOIN teams th   ON th.espn_id = g.home_id
    JOIN teams ta   ON ta.espn_id = g.away_id
    JOIN ratings rh ON rh.team = th.torvik_name AND rh.snapshot_date = g.snap
    JOIN ratings ra ON ra.team = ta.torvik_name AND ra.snapshot_date = g.snap
    WHERE g.snap IS NOT NULL
      AND rh.barthag <> ra.barthag
)
SELECT COUNT(*)                                                     AS games_tested,
       SUM((home_barthag > away_barthag) = (home_score > away_score)) AS favorite_wins,
       ROUND(AVG((home_barthag > away_barthag) = (home_score > away_score)), 3) AS favorite_win_share,
       MIN(game_date)                                               AS first_game_tested,
       MAX(game_date)                                               AS last_game_tested,
       COUNT(DISTINCT snap)                                         AS snapshots_used
FROM rated;
