-- acc.db schema. Every table has a primary key, so the load can use INSERT OR REPLACE and a
-- second run of the pipeline replaces rows instead of adding copies.

CREATE TABLE IF NOT EXISTS teams (
    espn_id       INTEGER PRIMARY KEY,
    espn_name     TEXT    NOT NULL,         -- ESPN `location`, e.g. 'NC State'
    display_name  TEXT,                     -- e.g. 'NC State Wolfpack'
    abbreviation  TEXT,                     -- e.g. 'NCSU'
    torvik_name   TEXT,                     -- e.g. 'N.C. State'; NULL for non-Division I opponents
    is_acc        INTEGER NOT NULL CHECK (is_acc IN (0, 1))
);

CREATE TABLE IF NOT EXISTS team_crosswalk (
    source        TEXT    NOT NULL CHECK (source IN ('espn', 'torvik')),
    source_name   TEXT    NOT NULL,         -- the spelling as that source writes it
    espn_id       INTEGER NOT NULL REFERENCES teams (espn_id),
    torvik_name   TEXT,
    method        TEXT    NOT NULL,         -- exact | normalized | manual | non_d1 | unmatched
    PRIMARY KEY (source, source_name)
);

CREATE TABLE IF NOT EXISTS ratings (
    snapshot_date TEXT    NOT NULL,         -- Eastern date the CSV was downloaded, YYYY-MM-DD
    source        TEXT    NOT NULL DEFAULT 'live' CHECK (source IN ('live', 'archive')),
                                            -- live = our own download that morning; archive = Torvik's
                                            -- end-of-day archive for the day before
    team          TEXT    NOT NULL,         -- Torvik spelling
    conf          TEXT,
    record        TEXT,
    wins          INTEGER,
    losses        INTEGER,
    adjoe         REAL,
    adjde         REAL,
    adj_em        REAL,                     -- adjoe - adjde
    barthag       REAL,
    barthag_rank  INTEGER,                  -- Torvik's second `rank` column (pandas: rank.1)
    adjt          REAL,
    sos           REAL,
    wab           REAL,
    con_rec       TEXT,
    PRIMARY KEY (snapshot_date, team)
);

CREATE TABLE IF NOT EXISTS games (
    game_id         INTEGER PRIMARY KEY,
    game_date       TEXT    NOT NULL,       -- Eastern date (start_utc converted to America/New_York)
    start_utc       TEXT    NOT NULL,       -- exactly as ESPN wrote it, e.g. 2026-11-25T01:37Z
    scoreboard_date TEXT,                   -- the dates= value whose scoreboard returned this game
    home_id         INTEGER NOT NULL REFERENCES teams (espn_id),
    away_id         INTEGER NOT NULL REFERENCES teams (espn_id),
    home_score      INTEGER NOT NULL,
    away_score      INTEGER NOT NULL,
    neutral_site    INTEGER NOT NULL CHECK (neutral_site IN (0, 1))
);

CREATE TABLE IF NOT EXISTS team_games (
    game_id      INTEGER NOT NULL REFERENCES games (game_id),
    team_id      INTEGER NOT NULL REFERENCES teams (espn_id),
    opp_id       INTEGER NOT NULL REFERENCES teams (espn_id),
    game_date    TEXT    NOT NULL,
    start_utc    TEXT    NOT NULL,
    site         TEXT    NOT NULL CHECK (site IN ('home', 'away', 'neutral')),
    pts_for      INTEGER NOT NULL,
    pts_against  INTEGER NOT NULL,
    margin       INTEGER NOT NULL,
    win          INTEGER NOT NULL CHECK (win IN (0, 1)),
    fgm REAL, fga REAL, fg3m REAL, fg3a REAL, ftm REAL, fta REAL,
    oreb REAL, dreb REAL, reb REAL, ast REAL, stl REAL, blk REAL, tov REAL, pf REAL,
    poss_est     REAL,                      -- this team's FGA - OREB + TO + 0.475 * FTA
    game_poss    REAL,                      -- average of both teams' estimates (one number per game)
    PRIMARY KEY (game_id, team_id)
);

CREATE TABLE IF NOT EXISTS player_games (
    game_id       INTEGER NOT NULL REFERENCES games (game_id),
    athlete_id    INTEGER NOT NULL,
    team_id       INTEGER NOT NULL REFERENCES teams (espn_id),
    athlete_name  TEXT    NOT NULL,
    starter       INTEGER,
    minutes REAL, points REAL, rebounds REAL, assists REAL, steals REAL, blocks REAL,
    turnovers REAL, fouls REAL, oreb REAL, dreb REAL,
    fgm REAL, fga REAL, fg3m REAL, fg3a REAL, ftm REAL, fta REAL,
    PRIMARY KEY (game_id, athlete_id)
);

CREATE INDEX IF NOT EXISTS idx_team_games_team ON team_games (team_id, game_date);
CREATE INDEX IF NOT EXISTS idx_games_date ON games (game_date);
CREATE INDEX IF NOT EXISTS idx_player_games_team ON player_games (team_id);
