-- Q3b. Rolling five-game average margin for every ACC team, game by game (feeds Chart 3).
-- The first four rows of each team average over fewer than five games; games_in_window says how many.
SELECT t.espn_name                    AS team,
       tg.game_date,
       o.espn_name                    AS opponent,
       tg.margin,
       ROW_NUMBER() OVER w            AS game_number,
       COUNT(*)  OVER w5              AS games_in_window,
       ROUND(AVG(tg.margin) OVER w5, 1) AS rolling5_margin
FROM team_games tg
JOIN teams t ON t.espn_id = tg.team_id AND t.is_acc = 1
JOIN teams o ON o.espn_id = tg.opp_id
WINDOW w  AS (PARTITION BY tg.team_id ORDER BY tg.game_date, tg.start_utc),
       w5 AS (PARTITION BY tg.team_id ORDER BY tg.game_date, tg.start_utc
              ROWS BETWEEN 4 PRECEDING AND CURRENT ROW)
ORDER BY team, game_number;
