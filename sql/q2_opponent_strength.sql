-- Q2. Strength of the opponents so far
-- Average Barthag of each ACC team's opponents (newest snapshot), with unrated opponents counted
-- separately, ranked and compared with Torvik's own sos column.
-- rank_gap > 0: we rank the schedule as easier than Torvik does; < 0: harder.
WITH newest AS (SELECT MAX(snapshot_date) AS d FROM ratings),
opp AS (
    SELECT tg.team_id,
           COUNT(*)                     AS games,
           COUNT(r.barthag)             AS rated_opponents,
           COUNT(*) - COUNT(r.barthag)  AS unrated_opponents,
           AVG(r.barthag)               AS avg_opp_barthag
    FROM team_games tg
    JOIN teams o        ON o.espn_id = tg.opp_id
    LEFT JOIN ratings r ON r.team = o.torvik_name
                       AND r.snapshot_date = (SELECT d FROM newest)
    GROUP BY tg.team_id
)
SELECT t.espn_name                                 AS team,
       opp.games, opp.rated_opponents, opp.unrated_opponents,
       ROUND(opp.avg_opp_barthag, 3)               AS avg_opp_barthag,
       RANK() OVER (ORDER BY opp.avg_opp_barthag DESC) AS our_rank,
       ROUND(r.sos, 3)                             AS torvik_sos,
       RANK() OVER (ORDER BY r.sos DESC)           AS torvik_rank,
       RANK() OVER (ORDER BY opp.avg_opp_barthag DESC) - RANK() OVER (ORDER BY r.sos DESC) AS rank_gap
FROM teams t
JOIN opp       ON opp.team_id = t.espn_id
JOIN ratings r ON r.team = t.torvik_name
              AND r.snapshot_date = (SELECT d FROM newest)
WHERE t.is_acc = 1
ORDER BY avg_opp_barthag DESC;
