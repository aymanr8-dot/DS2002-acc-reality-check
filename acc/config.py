"""Paths, source URLs, and fixed facts the whole pipeline shares."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / 'data' / 'raw'
RAW_TORVIK = RAW / 'torvik'
RAW_TORVIK_ARCHIVE = RAW_TORVIK / 'archive'
RAW_SCOREBOARD = RAW / 'espn' / 'scoreboard'
RAW_SUMMARY = RAW / 'espn' / 'summary'
DB_PATH = ROOT / 'acc.db'
SCHEMA_PATH = Path(__file__).resolve().parent / 'schema.sql'

TORVIK_URL = 'https://barttorvik.com/2027_team_results.csv'
# Torvik's 'time machine': the ratings as they stood at the end of one day (gzipped JSON)
TORVIK_ARCHIVE_URL = 'https://barttorvik.com/timemachine/team_results/{yyyymmdd}_team_results.json.gz'
SCOREBOARD_URL = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard'
SUMMARY_URL = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary'

ACC_GROUP = 2                    # ESPN's group / conference id for the ACC
SEASON_START = '2026-11-01'      # first games of the 2026-27 season
EASTERN = 'America/New_York'
REQUEST_TIMEOUT = 30             # seconds
REQUEST_PAUSE = 0.3              # seconds between requests, to be polite to the sources
# Days missing from our own snapshot habit are rebuilt from Torvik's archive, starting from the
# capstone launch (Nov 18), the date the brief says the snapshot habit should start.
SNAPSHOT_BACKFILL_START = '2026-11-17'   # archive day Nov 17 = snapshot dated Nov 18

# The 18 ACC members for 2026-27, keyed by ESPN team id (confirmed from the Nov 18-25 scoreboards).
ACC_TEAMS = {
    103: 'Boston College', 25: 'California', 228: 'Clemson', 150: 'Duke',
    52: 'Florida State', 59: 'Georgia Tech', 97: 'Louisville', 2390: 'Miami',
    152: 'NC State', 153: 'North Carolina', 87: 'Notre Dame', 221: 'Pittsburgh',
    2567: 'SMU', 24: 'Stanford', 183: 'Syracuse', 258: 'Virginia',
    259: 'Virginia Tech', 154: 'Wake Forest',
}

# Possession estimate from Appendix A: FGA - OREB + TO + 0.475 * FTA
FTA_WEIGHT = 0.475

# A game is "close" when decided by this many points or fewer (Q3).
CLOSE_GAME_MARGIN = 5
