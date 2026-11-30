-- Q3a. Close games and recent form (one row per ACC team)
-- Close = decided by 5 points or fewer. trend = average margin over the last five games minus the
-- season average margin (positive = trending up). games_ago comes from a window function.
WITH tgx AS (
    SELECT tg.*,
           ROW_NUMBER() OVER (PARTITION BY tg.team_id
                              ORDER BY tg.game_date DESC, tg.start_utc DESC) AS games_ago
    FROM team_games tg
)
SELECT t.espn_name                                                         AS team,
       COUNT(*)                                                            AS games,
       SUM(win)                                                            AS wins,
       COUNT(*) - SUM(win)                                                 AS losses,
       SUM(CASE WHEN win = 1 AND ABS(margin) <= 5 THEN 1 ELSE 0 END)       AS close_wins,
       SUM(CASE WHEN win = 0 AND ABS(margin) <= 5 THEN 1 ELSE 0 END)       AS close_losses,
       ROUND(1.0 * SUM(CASE WHEN win = 1 AND ABS(margin) <= 5 THEN 1 ELSE 0 END)
             / NULLIF(SUM(win), 0), 2)                                     AS share_of_wins_close,
       ROUND(AVG(margin), 1)                                               AS season_avg_margin,
       ROUND(AVG(CASE WHEN games_ago <= 5 THEN margin END), 1)             AS last5_avg_margin,
       ROUND(AVG(CASE WHEN games_ago <= 5 THEN margin END) - AVG(margin), 1) AS trend
FROM tgx
JOIN teams t ON t.espn_id = tgx.team_id AND t.is_acc = 1
GROUP BY t.espn_name
ORDER BY share_of_wins_close DESC, trend;
