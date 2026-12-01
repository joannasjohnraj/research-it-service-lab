"""Verify a SQLite backup without modifying it."""
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

path = Path(sys.argv[1]).resolve(strict=True)
with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
    integrity = db.execute('PRAGMA integrity_check').fetchone()[0]
    if integrity != 'ok':
        raise SystemExit('Integrity check failed: ' + integrity)
    columns = {row[1] for row in db.execute('PRAGMA table_info(requests)')}
    if not {'id','title','requester','category','priority','description','status','created_at','updated_at'} <= columns:
        raise SystemExit('Not a valid tracker database schema')
    count = db.execute('SELECT COUNT(*) FROM requests').fetchone()[0]
print(json.dumps({'file': str(path), 'integrity': integrity, 'requests': count}))
