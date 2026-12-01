"""Restore into a NEW database file for an isolated recovery drill.
Never overwrite a running application's database. Start a separate tracker
with DB_PATH pointing at the restored file to inspect recovered requests.
"""
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

source = Path(sys.argv[1]).resolve(strict=True)
target = Path(sys.argv[2]).resolve()
if target.exists():
    raise SystemExit('Destination already exists; choose a NEW filename.')
with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as backup:
    if backup.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
        raise SystemExit('Source backup failed integrity check.')
    backup.execute('SELECT id, title, requester, category, priority, description, status, created_at, updated_at FROM requests LIMIT 1')
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(target)) as destination:
        backup.backup(destination)
        if destination.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise SystemExit('Restored database failed integrity check.')
        count = destination.execute('SELECT COUNT(*) FROM requests').fetchone()[0]
print(f'Restored {count} requests to {target}. The original service is unchanged.')
