-- Q1. Record versus rating
-- Winning percentage from our games vs. efficiency margin (adjoe - adjde) in the newest snapshot.
-- record_flatters_by > 0: the team's record ranks higher than its play (record looks better than it played).
-- record_flatters_by < 0: the team has played better than its record shows.
-- game_count_gap != 0 flags teams whose game count differs from Torvik's record (explain these in prose:
-- usually games vs. non-Division I opponents, which Torvik leaves out, or games after the snapshot).
WITH newest AS (SELECT MAX(snapshot_date) AS d FROM ratings),
rec AS (
    SELECT tg.team_id,
           COUNT(*)                                                AS games,
           SUM(tg.win)                                             AS wins,
           COUNT(*) - SUM(tg.win)                                  AS losses,
           ROUND(1.0 * SUM(tg.win) / COUNT(*), 3)                  AS win_pct,
           SUM(CASE WHEN o.torvik_name IS NULL THEN 1 ELSE 0 END)  AS games_vs_unrated
    FROM team_games tg
    JOIN teams o ON o.espn_id = tg.opp_id
    GROUP BY tg.team_id
)
SELECT t.espn_name                         AS team,
       rec.games, rec.wins, rec.losses, rec.win_pct,
       r.record                            AS torvik_record,
       rec.games - (r.wins + r.losses)     AS game_count_gap,
       rec.games_vs_unrated,
       ROUND(r.adj_em, 2)                  AS adj_em,
       RANK() OVER (ORDER BY rec.win_pct DESC) AS win_pct_rank,
       RANK() OVER (ORDER BY r.adj_em DESC)    AS adj_em_rank,
       RANK() OVER (ORDER BY r.adj_em DESC) - RANK() OVER (ORDER BY rec.win_pct DESC) AS record_flatters_by
FROM teams t
JOIN rec     ON rec.team_id = t.espn_id
JOIN ratings r ON r.team = t.torvik_name
              AND r.snapshot_date = (SELECT d FROM newest)
WHERE t.is_acc = 1
ORDER BY record_flatters_by DESC, team;
