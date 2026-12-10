"""Record and verify explicitly automated repository maintenance."""
import argparse
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from . import __version__

DEFAULT_STATE = Path('.gitpulse/heartbeats.json')
GENESIS = '0' * 64


def digest(row):
    body = {k: v for k, v in row.items() if k != 'sha256'}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def load_state(path):
    if not path.exists():
        return {'schema': 2, 'heartbeats': []}
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('schema') != 2 or not isinstance(data.get('heartbeats'), list):
        raise ValueError('Expected schema 2 heartbeat ledger')
    previous, last = GENESIS, None
    for row in data['heartbeats']:
        if not isinstance(row, dict) or set(row) != {'date', 'timezone', 'recorded_at', 'source', 'checks', 'previous_sha256', 'sha256'}:
            raise ValueError('Invalid heartbeat fields')
        day = row['date']
        if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day or (last and day <= last):
            raise ValueError('Heartbeat dates must be unique and increasing')
        instant = datetime.fromisoformat(row['recorded_at'])
        if instant.tzinfo is None or instant.astimezone(ZoneInfo(row['timezone'])).date().isoformat() != day or instant.utcoffset() != instant.astimezone(ZoneInfo(row['timezone'])).utcoffset():
            raise ValueError('Invalid heartbeat timestamp')
        if row['source'] != 'automated-heartbeat' or not isinstance(row['checks'], dict):
            raise ValueError('Invalid heartbeat metadata')
        if row['previous_sha256'] != previous or row['sha256'] != digest(row):
            raise ValueError(f'Ledger integrity check failed on {day}')
        previous, last = row['sha256'], day
    return data


def atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n', dir=path.parent, delete=False) as handle:
            name = handle.name
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)


def git(*args):
    return subprocess.check_output(['git', *args], stderr=subprocess.PIPE, timeout=30)


def repository_snapshot():
    git('diff', '--check', 'HEAD', '--')
    git('log', '-1', '--format=%H')
    tracked = git('ls-files', '-z').split(b'\0')
    return {'tracked_files': sum(bool(p) for p in tracked), 'head': git('rev-parse', 'HEAD').decode().strip(), 'whitespace_check': 'passed'}


def record(path, tz='UTC', dry_run=False, now=None, snapshot=None):
    instant = now or datetime.now(timezone.utc)
    if instant.tzinfo is None:
        raise ValueError('Timestamp must be timezone aware')
    local = instant.astimezone(ZoneInfo(tz))
    day = local.date().isoformat()
    data = load_state(path)
    rows = data['heartbeats']
    if any(row['date'] == day for row in rows):
        return False, f'Already recorded: {day} ({tz})'
    if rows and day < rows[-1]['date']:
        raise ValueError('Clock or timezone moved backwards; refusing historical insert')
    row = {'date': day, 'timezone': tz, 'recorded_at': local.isoformat(timespec='seconds'), 'source': 'automated-heartbeat', 'checks': snapshot if snapshot is not None else repository_snapshot(), 'previous_sha256': rows[-1]['sha256'] if rows else GENESIS}
    row['sha256'] = digest(row)
    if not dry_run:
        rows.append(row)
        atomic_write(path, json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    return True, json.dumps(row, indent=2)


def metrics(rows, today):
    dates = sorted(date.fromisoformat(row['date']) for row in rows)
    days = set(dates)
    best = run = 0
    prev = None
    for day in dates:
        run = run + 1 if prev and day == prev + timedelta(days=1) else 1
        best = max(best, run)
        prev = day
    cursor = today if today in days else today - timedelta(days=1)
    current = 0
    while cursor in days:
        current += 1
        cursor -= timedelta(days=1)
    elapsed = (today - dates[0]).days + 1 if dates and dates[0] <= today else 0
    observed = sum(day <= today for day in dates)
    return {'total_days': len(dates), 'current_streak': current, 'longest_streak': best, 'missing_days_through_today': max(0, elapsed - observed), 'last_heartbeat': dates[-1].isoformat() if dates else None, 'as_of': today.isoformat()}


def render_svg(rows, today):
    data = metrics(rows, today)
    days = {row['date'] for row in rows}
    start = today - timedelta(days=today.weekday() + 7 * 15)
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" width="720" height="220" viewBox="0 0 720 220" role="img" aria-labelledby="title desc">', '<title id="title">GitPulse automated maintenance history</title>', f'<desc id="desc">{data["total_days"]} recorded days. Current streak {data["current_streak"]}. Green cells indicate automated records, not human activity.</desc>', '<rect width="720" height="220" rx="16" fill="#101820"/>', '<g font-family="system-ui, sans-serif" fill="#e6edf3">', '<text x="24" y="34" font-size="20" font-weight="bold">GitPulse / maintenance ledger</text>', f'<text x="24" y="59" font-size="13" fill="#9aabb8">As of {today.isoformat()} · automated activity only</text>']
    for i in range(112):
        day = start + timedelta(days=i)
        color = '#2ea043' if day.isoformat() in days else '#263441' if day <= today else '#151e27'
        lines.append(f'<rect x="{24 + (i // 7)*18}" y="{76 + (i % 7)*18}" width="14" height="14" rx="3" fill="{color}"><title>{day.isoformat()}</title></rect>')
    for y, label, value in [(91, 'Recorded days', data['total_days']), (133, 'Current streak', data['current_streak']), (175, 'Longest streak', data['longest_streak'])]:
        lines.extend([f'<text x="355" y="{y}" font-size="13" fill="#9aabb8">{label}</text>', f'<text x="535" y="{y}" font-size="22" font-weight="bold">{value}</text>'])
    lines.append('</g></svg>')
    return '\n'.join(lines) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', action='version', version=__version__)
    parser.add_argument('--state', type=Path, default=DEFAULT_STATE)
    sub = parser.add_subparsers(dest='command', required=True)
    rec = sub.add_parser('record', help='Record today once')
    rec.add_argument('--timezone', default='UTC')
    rec.add_argument('--dry-run', action='store_true')
    sub.add_parser('verify', help='Verify every hash and timestamp')
    status = sub.add_parser('status', help='Print streak metrics')
    status.add_argument('--timezone', default='UTC')
    report = sub.add_parser('report', help='Render a standalone SVG')
    report.add_argument('--timezone', default='UTC')
    report.add_argument('--output', type=Path, default=Path('.gitpulse/dashboard.svg'))
    try:
        args = parser.parse_args(argv)
        if args.command == 'record':
            print(record(args.state, args.timezone, args.dry_run)[1])
        else:
            if args.command == 'verify' and not args.state.is_file():
                raise ValueError('Ledger does not exist')
            rows = load_state(args.state)['heartbeats']
            if args.command == 'verify':
                print(f'Integrity verified: {len(rows)} record(s)')
            else:
                today = datetime.now(ZoneInfo(args.timezone)).date()
                if args.command == 'status':
                    print(json.dumps(metrics(rows, today), indent=2))
                else:
                    atomic_write(args.output, render_svg(rows, today))
                    print(f'Wrote {args.output}')
        return 0
    except (OSError, ValueError, TypeError, KeyError, ZoneInfoNotFoundError, subprocess.SubprocessError) as exc:
        print(f'gitpulse: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
