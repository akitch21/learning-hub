"""Fail CI if known runtime/secret file paths occur in reachable Git history.

This is a path check, not a content/credential scanner. Run a dedicated secret
scanner separately and inspect all refs before changing repository visibility.
"""
import re
import subprocess
import sys

result = subprocess.run(
    ['git', 'log', '--all', '--format=', '--name-only', '-z'],
    check=True, capture_output=True,
)
paths = {p.decode('utf-8', errors='replace').strip() for p in result.stdout.split(b'\0') if p.strip()}
sensitive = re.compile(
    r'(^|/)(?:\.storage_secret|\.nicegui(?:/|$)|\.env(?:\.(?!example$)[^/]+)?$|backups?/)|'
    r'\.(?:db|sqlite3?|pem|key|p12|pfx|dump|bundle)(?:-(?:wal|shm))?$',
    re.IGNORECASE,
)
hits = sorted(p for p in paths if sensitive.search(p))
if hits:
    print(f'Found {len(hits)} sensitive path(s) in reachable history; inspect locally before publication.')
    sys.exit(1)
print('Known sensitive runtime paths not found in reachable history.')
