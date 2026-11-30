-- Q5. Who carries each team
-- Each ACC team's leading scorer and that player's share of the team's points (both from player_games,
-- so the numerator and denominator cover the same games).
WITH totals AS (
    SELECT pg.team_id, pg.athlete_id,
           MAX(pg.athlete_name) AS player,
           COUNT(*)             AS games_played,
           SUM(pg.points)       AS points
    FROM player_games pg
    GROUP BY pg.team_id, pg.athlete_id
),
team_pts AS (
    SELECT team_id, SUM(points) AS team_points FROM player_games GROUP BY team_id
),
ranked AS (
    SELECT totals.*,
           ROW_NUMBER() OVER (PARTITION BY team_id ORDER BY points DESC) AS scorer_rank
    FROM totals
)
SELECT t.espn_name                                    AS team,
       ranked.player                                  AS leading_scorer,
       ranked.games_played,
       CAST(ranked.points AS INTEGER)                 AS points,
       ROUND(1.0 * ranked.points / ranked.games_played, 1) AS ppg,
       CAST(team_pts.team_points AS INTEGER)          AS team_points,
       ROUND(100.0 * ranked.points / team_pts.team_points, 1) AS pct_of_team_points
FROM ranked
JOIN team_pts USING (team_id)
JOIN teams t ON t.espn_id = ranked.team_id AND t.is_acc = 1
WHERE ranked.scorer_rank = 1
ORDER BY pct_of_team_points DESC;
