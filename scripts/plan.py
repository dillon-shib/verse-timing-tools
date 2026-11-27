#!/usr/bin/env python3
"""Pick the next (recording, book) pairs that have no timings yet, for the align workflow's matrix.

    python scripts/plan.py [LIMIT] [ONLY_REC] [ONLY_BOOK]   -> prints a JSON list
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from align import audio_files

limit = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else 200
only_rec = sys.argv[2] if len(sys.argv) > 2 else ''
only_book = sys.argv[3] if len(sys.argv) > 3 else ''
recs = json.load(open('data/recordings.json'))
jobs = []
# New Testament recordings first (shorter, most used), then full Bibles, then Old Testament ones.
order = sorted(recs, key=lambda r: (0 if '_NT_' in r else 1 if '_FB_' in r else 2, r))
for rec in order:
    if only_rec and rec != only_rec:
        continue
    try:
        books = audio_files(rec)
    except Exception as e:
        print(f'{rec}: {e}', file=sys.stderr); continue
    for book in books:
        if only_book and book != only_book:
            continue
        if os.path.exists(f'timings/{rec}/{book}.json'):
            continue
        jobs.append({'rec': rec, 'tr': recs[rec][0], 'iso': rec[:3].lower(), 'book': book})
        if len(jobs) >= limit:
            break
    if len(jobs) >= limit:
        break
print(json.dumps(jobs))
