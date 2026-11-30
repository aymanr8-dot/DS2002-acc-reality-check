-- Q6b. Same test as q6_favorites, split by how far apart the two teams' Barthag ratings were.
-- If the rating means something, the favorite should win more often when the gap is larger.
WITH g AS (
    SELECT g.*,
           (SELECT MAX(snapshot_date) FROM ratings WHERE snapshot_date < g.game_date) AS snap
    FROM games g
),
rated AS (
    SELECT ABS(rh.barthag - ra.barthag) AS gap,
           (rh.barthag > ra.barthag) = (g.home_score > g.away_score) AS favorite_won
    FROM g
    JOIN teams th   ON th.espn_id = g.home_id
    JOIN teams ta   ON ta.espn_id = g.away_id
    JOIN ratings rh ON rh.team = th.torvik_name AND rh.snapshot_date = g.snap
    JOIN ratings ra ON ra.team = ta.torvik_name AND ra.snapshot_date = g.snap
    WHERE g.snap IS NOT NULL
      AND rh.barthag <> ra.barthag
)
SELECT CASE WHEN gap < 0.15 THEN '1. under 0.15'
            WHEN gap < 0.30 THEN '2. 0.15 to 0.30'
            WHEN gap < 0.50 THEN '3. 0.30 to 0.50'
            ELSE '4. 0.50 or more' END                AS barthag_gap,
       COUNT(*)                                       AS games_tested,
       SUM(favorite_won)                              AS favorite_wins,
       ROUND(AVG(favorite_won), 3)                    AS favorite_win_share
FROM rated
GROUP BY barthag_gap
ORDER BY barthag_gap;
