-- Q4. Pace and points per possession
-- Raw values from our box scores (possessions = average of both teams' FGA - OREB + TO + 0.475*FTA)
-- next to Torvik's adjusted values. em_gap > 0: raw efficiency flatters the team, which usually
-- means its opponents have been weak.
WITH newest AS (SELECT MAX(snapshot_date) AS d FROM ratings),
raw AS (
    SELECT team_id,
           COUNT(*)                                   AS games_with_box,
           AVG(game_poss)                             AS poss_per_game,
           100.0 * SUM(pts_for)     / SUM(game_poss)  AS off_eff,
           100.0 * SUM(pts_against) / SUM(game_poss)  AS def_eff
    FROM team_games
    WHERE game_poss IS NOT NULL
    GROUP BY team_id
)
SELECT t.espn_name                          AS team,
       raw.games_with_box,
       ROUND(raw.poss_per_game, 1)          AS poss_per_game,
       ROUND(r.adjt, 1)                     AS torvik_adjt,
       ROUND(raw.off_eff, 1)                AS off_eff,
       ROUND(r.adjoe, 1)                    AS adjoe,
       ROUND(raw.def_eff, 1)                AS def_eff,
       ROUND(r.adjde, 1)                    AS adjde,
       ROUND(raw.off_eff - raw.def_eff, 1)  AS raw_em,
       ROUND(r.adj_em, 1)                   AS adj_em,
       ROUND((raw.off_eff - raw.def_eff) - r.adj_em, 1) AS em_gap
FROM teams t
JOIN raw       ON raw.team_id = t.espn_id
JOIN ratings r ON r.team = t.torvik_name
              AND r.snapshot_date = (SELECT d FROM newest)
WHERE t.is_acc = 1
ORDER BY em_gap DESC;
