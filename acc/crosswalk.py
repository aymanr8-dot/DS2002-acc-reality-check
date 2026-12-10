"""Name crosswalk: match every ESPN team to its Torvik row.

Pass 1 is automatic: exact match, then a normalized match (lowercase, no periods or apostrophes,
"St." treated as "State"). Whatever fails is printed, fixed by hand in MANUAL_FIXES, and the result is
checked with assertions: all 18 ACC schools matched, and no two ESPN teams pointing at the same row.
"""
from __future__ import annotations

import re

import pandas as pd

from . import config

# ESPN `location` -> Torvik `team`. Add an entry for every name the automatic pass prints as unmatched.
# A fix is only applied when the target name really exists in the Torvik file, so a wrong guess shows
# up as still-unmatched instead of silently joining the wrong school.
MANUAL_FIXES = {
    'Miami': 'Miami FL',            # Torvik disambiguates from Miami (OH)
    'Miami (OH)': 'Miami OH',
    'UConn': 'Connecticut',
    'Ole Miss': 'Mississippi',
    'UAlbany': 'Albany',
    'Loyola Maryland': 'Loyola MD',
    "Hawai'i": 'Hawaii',
    'App State': 'Appalachian St.',
    'UT Martin': 'Tennessee Martin',
    'East Texas A&M': 'East Texas A&M',
    # Found on the first real run (Nov 30): the automatic pass could not match these two.
    'American University': 'American',                    # Torvik drops "University"
    'Texas A&M-Corpus Christi': 'Texas A&M Corpus Chris',  # Torvik truncates the name
    'Long Island University': 'LIU',                       # Found Dec 9: ESPN spells out LIU's name
}

# ESPN locations a team member has looked up and confirmed are NOT Division I (so no Torvik rating
# is expected). Fill this from the unmatched list; anything unmatched and not listed here is an error.
CONFIRMED_NON_D1: set[str] = {
    'Adams State',      # Division II (RMAC); played California on Nov 2. Looked up Nov 30.
}


def normalize(name: str) -> str:
    s = str(name).lower().strip()
    s = s.replace('&', ' and ').replace("'", '').replace('.', '')   # "N.C. State" -> "nc state"
    s = re.sub(r'[()\-]', ' ', s)
    s = re.sub(r'\bst$', 'state', s.strip())   # trailing "St." means State ("Florida St." -> "florida state");
                                               # a leading "St." means Saint ("St. John's"), so it is left alone
    return re.sub(r'\s+', ' ', s).strip()


def build_crosswalk(espn_teams: pd.DataFrame, torvik_names, use_fixes: bool = True) -> pd.DataFrame:
    """One row per ESPN team: espn_id, espn_name, torvik_name (or None), method.

    espn_teams needs columns espn_id and espn_name (ESPN's `location`). With use_fixes=False only the
    automatic pass runs, which shows the names that needed a hand fix.
    """
    fixes = MANUAL_FIXES if use_fixes else {}
    non_d1 = CONFIRMED_NON_D1 if use_fixes else set()
    torvik_names = sorted(set(torvik_names))
    exact = set(torvik_names)
    by_norm: dict[str, list[str]] = {}
    for t in torvik_names:
        by_norm.setdefault(normalize(t), []).append(t)

    rows = []
    for r in espn_teams[['espn_id', 'espn_name']].drop_duplicates('espn_id').itertuples(index=False):
        name, match, method = r.espn_name, None, 'unmatched'
        if name in fixes and fixes[name] in exact:
            match, method = fixes[name], 'manual'
        elif name in exact:
            match, method = name, 'exact'
        elif len(by_norm.get(normalize(name), [])) == 1:
            match, method = by_norm[normalize(name)][0], 'normalized'
        elif name in non_d1:
            method = 'non_d1'
        rows.append({'espn_id': int(r.espn_id), 'espn_name': name, 'torvik_name': match, 'method': method})
    return pd.DataFrame(rows)


def check_crosswalk(xwalk: pd.DataFrame) -> None:
    """Print the failures and enforce the two rules from the handout."""
    unmatched = xwalk[xwalk['method'] == 'unmatched']
    print(f"matched {xwalk['torvik_name'].notna().sum()} of {len(xwalk)} ESPN teams "
          f"({(xwalk['method'] == 'manual').sum()} by hand, {(xwalk['method'] == 'non_d1').sum()} confirmed non-D1)")
    if len(unmatched):
        print('UNMATCHED (fix in MANUAL_FIXES or add to CONFIRMED_NON_D1):')
        print(unmatched[['espn_id', 'espn_name']].to_string(index=False))

    assert not len(unmatched), (f'{len(unmatched)} ESPN teams are unmatched. Add each to MANUAL_FIXES, or, '
                                'after looking it up, to CONFIRMED_NON_D1.')
    acc = xwalk[xwalk['espn_id'].isin(config.ACC_TEAMS)]
    assert len(acc) == 18 and acc['torvik_name'].notna().all(), \
        f"not all 18 ACC schools matched: {acc.loc[acc['torvik_name'].isna(), 'espn_name'].tolist()}"
    dupes = xwalk.dropna(subset=['torvik_name']).duplicated('torvik_name', keep=False)
    assert not dupes.any(), \
        f"two ESPN teams point at the same Torvik row: {xwalk.loc[xwalk.index[dupes], ['espn_name', 'torvik_name']].values.tolist()}"


def crosswalk_long(xwalk: pd.DataFrame) -> pd.DataFrame:
    """The team_crosswalk table: one row per source spelling."""
    espn = xwalk.assign(source='espn', source_name=xwalk['espn_name'])
    torv = xwalk.dropna(subset=['torvik_name']).assign(source='torvik', source_name=lambda d: d['torvik_name'])
    out = pd.concat([espn, torv], ignore_index=True)
    return out[['source', 'source_name', 'espn_id', 'torvik_name', 'method']]
