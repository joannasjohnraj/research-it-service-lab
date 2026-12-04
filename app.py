"""Research IT request tracker. Standard-library-only, local demo application."""
import argparse
from collections import Counter
import threading
import time
from contextlib import contextmanager, closing
import html
import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

DB_PATH = Path(os.environ.get('DB_PATH', 'data/tracker.sqlite3'))
CATEGORIES = ('Software installation', 'Storage access', 'Technical support')
STATUSES = ('Open', 'In progress', 'Resolved')
PRIORITIES = ('Normal', 'High')
CSRF_TOKEN = secrets.token_urlsafe(32)
APP_VERSION = os.environ.get('APP_VERSION', 'development')


class Metrics:
    """Bounded, process-local HTTP measurements. No user data or URL labels."""
    BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)

    def __init__(self):
        self.lock = threading.Lock()
        self.started = time.monotonic()
        self.requests = Counter()
        self.count = 0
        self.seconds = 0.0
        self.buckets = [0] * len(self.BUCKETS)

    def observe(self, method, status, seconds):
        method = method if method in ('GET', 'POST') else 'OTHER'
        status_class = str(status // 100) + 'xx' if 100 <= status <= 599 else 'other'
        with self.lock:
            self.requests[(method, status_class)] += 1
            self.count += 1
            self.seconds += seconds
            for i, limit in enumerate(self.BUCKETS):
                if seconds <= limit:
                    self.buckets[i] += 1

    def render(self):
        with self.lock:
            requests = sorted(self.requests.items())
            count, seconds, buckets = self.count, self.seconds, list(self.buckets)
        lines = [
            '# HELP tracker_http_requests_total HTTP responses, excluding metrics scrapes.',
            '# TYPE tracker_http_requests_total counter',
        ]
        for (method, status), value in requests:
            lines.append(f'tracker_http_requests_total{{method="{method}",status_class="{status}"}} {value}')
        lines += [
            '# HELP tracker_http_response_preparation_seconds Time from HTTP request handling to response headers, excluding metrics scrapes.',
            '# TYPE tracker_http_response_preparation_seconds histogram',
        ]
        for limit, value in zip(self.BUCKETS, buckets):
            lines.append(f'tracker_http_response_preparation_seconds_bucket{{le="{limit:g}"}} {value}')
        lines += [
            f'tracker_http_response_preparation_seconds_bucket{{le="+Inf"}} {count}',
            f'tracker_http_response_preparation_seconds_sum {seconds:.9f}',
            f'tracker_http_response_preparation_seconds_count {count}',
            '# HELP tracker_uptime_seconds Application process uptime in seconds.',
            '# TYPE tracker_uptime_seconds gauge',
            f'tracker_uptime_seconds {time.monotonic() - self.started:.3f}',
            '# HELP tracker_database_ready Whether the request table can be read.',
            '# TYPE tracker_database_ready gauge',
        ]
        try:
            # Read-only and bounded wait: a scrape must not create a missing DB.
            with closing(sqlite3.connect(DB_PATH.resolve().as_uri() + '?mode=ro', uri=True, timeout=0.25)) as db:
                rows = db.execute('SELECT status, COUNT(*) FROM requests GROUP BY status').fetchall()
            counts = dict(rows)
            lines += ['tracker_database_ready 1',
                      '# HELP tracker_tickets Persisted IT requests by workflow status.',
                      '# TYPE tracker_tickets gauge']
            for status, label in zip(STATUSES, ('open', 'in_progress', 'resolved')):
                lines.append(f'tracker_tickets{{status="{label}"}} {counts.get(status, 0)}')
        except sqlite3.Error:
            lines.append('tracker_database_ready 0')
            # Omit ticket gauges during a DB failure instead of reporting false zeros.
        return '\n'.join(lines) + '\n'


METRICS = Metrics()


@contextmanager
def connect():
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL, requester TEXT NOT NULL,
            category TEXT NOT NULL, priority TEXT NOT NULL,
            description TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Open',
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL)''')


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def create_request(values):
    limits = {'title': 120, 'requester': 80, 'description': 2000}
    cleaned = {}
    for key, limit in limits.items():
        value = values.get(key, '').strip()
        if not value or len(value) > limit:
            raise ValueError(f'{key.capitalize()} must contain 1 to {limit} characters.')
        cleaned[key] = value
    if values.get('category') not in CATEGORIES or values.get('priority') not in PRIORITIES:
        raise ValueError('Choose a valid category and priority.')
    stamp = now()
    with connect() as db:
        cursor = db.execute('''INSERT INTO requests
            (title,requester,category,priority,description,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?)''',
            (cleaned['title'], cleaned['requester'], values['category'], values['priority'],
             cleaned['description'], stamp, stamp))
        return cursor.lastrowid


def update_status(request_id, status):
    if status not in STATUSES:
        raise ValueError('Invalid request status.')
    with connect() as db:
        cursor = db.execute('UPDATE requests SET status=?, updated_at=? WHERE id=?',
                            (status, now(), request_id))
        if cursor.rowcount != 1:
            raise ValueError('Request not found.')


def backup(destination):
    target = Path(destination)
    if target.resolve() == DB_PATH.resolve() or target.exists():
        raise ValueError('Choose a new backup filename; existing files are not overwritten.')
    if not DB_PATH.exists():
        raise ValueError('Source database does not exist.')
    target.parent.mkdir(parents=True, exist_ok=True)
    with connect() as source, closing(sqlite3.connect(target)) as copy:
        source.backup(copy)
        if copy.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('Backup integrity check failed.')
        count = copy.execute('SELECT COUNT(*) FROM requests').fetchone()[0]
    print(json.dumps({'backup': str(target), 'requests': count, 'integrity': 'ok'}))


STYLE = '''
:root{font-family:Segoe UI,Arial,sans-serif;color:#142a3b;background:#f2f5f8}
*{box-sizing:border-box}body{margin:0}header{background:#122c40;color:white;padding:28px max(5%,calc((100vw - 1200px)/2))}
header p{color:#bbd1df;margin-bottom:0}h1{font-size:30px;margin:6px 0}main{max-width:1200px;margin:28px auto;padding:0 24px}
.badge{font-size:12px;letter-spacing:1px;color:#81d5c6}.notice{background:#e2edf4;padding:12px 16px;border-radius:8px;font-size:14px}
.stats{display:flex;gap:16px;margin:22px 0}.stat{background:white;border:1px solid #dce5ec;padding:16px 24px;flex:1;border-radius:10px}
.stat strong{display:block;font-size:28px}.layout{display:grid;grid-template-columns:340px 1fr;gap:24px;align-items:start}
.panel,.ticket{background:white;border:1px solid #dce5ec;border-radius:10px;padding:22px}.ticket{margin-bottom:14px}
h2{font-size:20px;margin-top:0}h3{margin:8px 0 12px}label{display:block;font-size:14px;font-weight:600;margin:16px 0 6px}
input,textarea,select{width:100%;padding:10px;border:1px solid #aebdca;border-radius:5px;font:inherit}textarea{resize:vertical}
button{background:#176d65;color:white;padding:11px 16px;border:0;border-radius:5px;cursor:pointer;font:inherit}button:hover{background:#10564f}
button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible{outline:3px solid #e6a537;outline-offset:2px}
.submit{margin-top:20px;width:100%}.meta{font-size:13px;color:#536879}.description{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.5}
.tag{display:inline-block;background:#e8f2f0;padding:4px 8px;border-radius:4px;font-size:12px}.high{background:#fff0d9}
.status-form{display:flex;gap:10px;margin-top:18px}.status-form select{flex:1;width:auto}.filter{margin-bottom:18px}.filter select{width:auto}
.empty{color:#536879;padding:30px 0}footer{margin:24px 0;font-size:13px;color:#536879}a{color:#176d65}
@media(max-width:850px){.layout{grid-template-columns:1fr}.stats{gap:8px}.stat{padding:12px}main{padding:0 14px}}
'''


def e(value):
    return html.escape(str(value), quote=True)


def options(items, selected=None):
    return ''.join(f'<option value="{e(x)}" {"selected" if x == selected else ""}>{e(x)}</option>' for x in items)


def page(status=''):
    with connect() as db:
        counts = {row['status']: row['n'] for row in db.execute('SELECT status, COUNT(*) n FROM requests GROUP BY status')}
        if status in STATUSES:
            rows = db.execute('SELECT * FROM requests WHERE status=? ORDER BY id DESC', (status,)).fetchall()
        else:
            rows = db.execute('SELECT * FROM requests ORDER BY id DESC').fetchall()
    token = f'<input type="hidden" name="csrf" value="{CSRF_TOKEN}">'
    cards = ''
    for row in rows:
        cards += f'''<article class="ticket"><div class="meta">REQ-{row['id']:04d} &middot; {e(row['category'])}</div>
        <h3>{e(row['title'])}</h3><span class="tag">{e(row['status'])}</span>
        <span class="tag {'high' if row['priority'] == 'High' else ''}">{e(row['priority'])} priority</span>
        <p class="description">{e(row['description'])}</p>
        <div class="meta">Requested by {e(row['requester'])} &middot; Created {e(row['created_at'])}</div>
        <div class="meta">Updated {e(row['updated_at'])}</div>
        <form class="status-form" method="post" action="/requests/{row['id']}/status">{token}
        <select name="status" aria-label="Status for request {row['id']}">{options(STATUSES,row['status'])}</select>
        <button type="submit">Update status</button></form></article>'''
    stats = ''.join(f'<div class="stat"><strong>{counts.get(x,0)}</strong>{e(x)}</div>' for x in STATUSES)
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Research IT Service Lab</title><style>{STYLE}</style></head><body>
    <header><span class="badge">RESEARCH IT / INFRASTRUCTURE PORTFOLIO</span><h1>Research IT Service Lab</h1>
    <p>A working request tracker backed by persistent storage.</p></header><main>
    <div class="notice">Local portfolio demo &middot; Use fictional data only &middot; No user authentication</div>
    <section class="stats" aria-label="Request totals">{stats}</section><div class="layout">
    <section class="panel"><h2>Submit a request</h2><form method="post" action="/requests">{token}
    <label for="title">Request title</label><input id="title" name="title" maxlength="120" required placeholder="Install analysis software">
    <label for="requester">Requester</label><input id="requester" name="requester" maxlength="80" required placeholder="Demo researcher">
    <label for="category">Category</label><select id="category" name="category">{options(CATEGORIES)}</select>
    <label for="priority">Priority</label><select id="priority" name="priority">{options(PRIORITIES)}</select>
    <label for="description">What do you need?</label><textarea id="description" name="description" rows="5" maxlength="2000" required></textarea>
    <button class="submit" type="submit">Create request</button></form></section>
    <section><h2>Request queue</h2><form class="filter" method="get"><label for="filter">Filter by status</label>
    <select id="filter" name="status"><option value="">All statuses</option>{options(STATUSES,status)}</select>
    <button type="submit">Filter</button></form>{cards or '<p class="empty">No requests yet. Submit a sample request to begin.</p>'}</section></div>
    <footer>Release {e(APP_VERSION)} &middot; Python + SQLite &middot; Docker + Kubernetes lab &middot; <a href="/healthz">Liveness</a> / <a href="/readyz">Database readiness</a></footer>
    </main></body></html>'''


class Handler(BaseHTTPRequestHandler):
    server_version = 'ResearchIT/1.0'

    def handle_one_request(self):
        self._request_started = time.monotonic()
        return super().handle_one_request()

    def send_response(self, code, message=None):
        if getattr(self, 'path', '').split('?', 1)[0] != '/metrics':
            elapsed = max(0.0, time.monotonic() - getattr(self, '_request_started', time.monotonic()))
            METRICS.observe(getattr(self, 'command', 'OTHER'), code, elapsed)
        super().send_response(code, message)

    def reply(self, status, body, content_type='text/html; charset=utf-8'):
        encoded = body.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(encoded)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        url = urlsplit(self.path)
        try:
            if url.path == '/metrics':
                self.reply(200, METRICS.render(), 'text/plain; version=0.0.4; charset=utf-8')
            elif url.path == '/healthz':
                self.reply(200, '{"status":"alive"}', 'application/json')
            elif url.path == '/version':
                self.reply(200, json.dumps({'version': APP_VERSION}), 'application/json')
            elif url.path == '/readyz':
                with connect() as db:
                    db.execute('SELECT id FROM requests LIMIT 1').fetchone()
                self.reply(200, '{"status":"ready","database":"ok"}', 'application/json')
            elif url.path == '/':
                status = parse_qs(url.query).get('status', [''])[0]
                self.reply(200, page(status))
            else:
                self.reply(404, 'Not found', 'text/plain')
        except sqlite3.Error:
            self.log_error('Database operation failed')
            self.reply(503, 'Database unavailable', 'text/plain')

    def do_POST(self):
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 16384:
                self.reply(413, 'Invalid request size', 'text/plain')
                return
            if self.headers.get('Content-Type','').split(';')[0] != 'application/x-www-form-urlencoded':
                self.reply(415, 'Expected form data', 'text/plain')
                return
            values = {k:v[0] for k,v in parse_qs(self.rfile.read(length).decode('utf-8'), max_num_fields=12).items()}
            if not secrets.compare_digest(values.get('csrf', ''), CSRF_TOKEN):
                self.reply(403, 'Invalid form token. Reload the page and try again.', 'text/plain')
                return
            parts = urlsplit(self.path).path.strip('/').split('/')
            if parts == ['requests']:
                create_request(values)
            elif len(parts) == 3 and parts[0] == 'requests' and parts[2] == 'status':
                update_status(int(parts[1]), values.get('status', ''))
            else:
                self.reply(404, 'Not found', 'text/plain')
                return
            self.send_response(303)
            self.send_header('Location', '/')
            self.send_header('Content-Length', '0')
            self.end_headers()
        except (ValueError, UnicodeError) as error:
            self.reply(400, e(error), 'text/plain; charset=utf-8')
        except sqlite3.Error:
            self.log_error('Database write failed')
            self.reply(503, 'Database unavailable', 'text/plain')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--backup', metavar='NEW_BACKUP_FILE')
    args = parser.parse_args()
    if args.backup:
        backup(args.backup)
    else:
        initialize()
        address = os.environ.get('HOST', '127.0.0.1')
        port = int(os.environ.get('PORT', '8000'))
        print(f'Research IT tracker listening on {address}:{port}', flush=True)
        ThreadingHTTPServer((address, port), Handler).serve_forever()
