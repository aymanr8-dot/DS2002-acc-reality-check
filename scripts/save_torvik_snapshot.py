"""Save today's Torvik ratings snapshot. Run from a laptop at least twice a week until Dec 18:

    python scripts/save_torvik_snapshot.py
    git add data/raw/torvik && git commit -m "Torvik snapshot $(date +%F)" && git push

Torvik refuses downloads from Colab's servers (403). If it refuses your machine too, open
https://barttorvik.com/2027_team_results.csv in a browser and save it as
data/raw/torvik/torvik_YYYY-MM-DD.csv (today's Eastern date), then commit it.
A missed day cannot be downloaded later, and Q6 depends on these files.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from acc import extract  # noqa: E402

path = extract.save_torvik_snapshot()
if path is None:
    sys.exit(1)
df = extract.read_torvik_snapshot(path)
print(f'saved {path.name}: {len(df)} teams, {(df["conf"] == "ACC").sum()} ACC')
print('all snapshots:', ', '.join(extract.list_torvik_snapshots()))
