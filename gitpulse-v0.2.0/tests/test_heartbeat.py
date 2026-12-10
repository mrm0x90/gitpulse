import json
from datetime import date, datetime, timezone
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
from gitpulse.__main__ import load_state, record, metrics, render_svg, digest, main, GENESIS

NOW = datetime(2026, 12, 10, 23, 30, tzinfo=timezone.utc)
CHECKS = {'tracked_files': 5, 'whitespace_check': 'passed'}

class HeartbeatTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'ledger.json'
    def write(self, **kw):
        opts = dict(now=NOW, snapshot=CHECKS)
        opts.update(kw)
        return record(self.path, **opts)
    def rows(self):
        return load_state(self.path)['heartbeats']
    def test_empty(self):
        self.assertEqual(self.rows(), [])
    def test_record(self):
        self.assertTrue(self.write()[0]); row = self.rows()[0]
        self.assertEqual(row['date'], '2026-12-10')
        self.assertEqual(row['source'], 'automated-heartbeat')
        self.assertEqual(row['checks'], CHECKS)
        self.assertEqual(row['previous_sha256'], GENESIS)
        self.assertEqual(row['sha256'], digest(row))
    def test_duplicate(self):
        self.write(); old = self.path.read_bytes()
        self.assertFalse(self.write()[0]); self.assertEqual(old, self.path.read_bytes())
    def test_dry(self):
        self.assertTrue(self.write(dry_run=True)[0]); self.assertFalse(self.path.exists())
    def test_timezone(self):
        self.write(tz='Europe/Madrid'); self.assertEqual(self.rows()[0]['date'], '2026-12-11')
    def test_naive(self):
        with self.assertRaises(ValueError): self.write(now=NOW.replace(tzinfo=None))
    def test_bad_schema(self):
        self.path.write_text('{"schema": 1, "heartbeats": []}')
        with self.assertRaises(ValueError): self.write()
    def test_chain(self):
        self.write(); self.write(now=NOW.replace(day=11))
        a, b = self.rows(); self.assertEqual(a['sha256'], b['previous_sha256'])
    def test_tamper(self):
        self.write(); data = load_state(self.path); data['heartbeats'][0]['checks']['tracked_files'] = 999
        self.path.write_text(json.dumps(data))
        with self.assertRaises(ValueError): self.rows()
    def test_reorder(self):
        self.write(); self.write(now=NOW.replace(day=11)); data = load_state(self.path); data['heartbeats'].reverse(); self.path.write_text(json.dumps(data))
        with self.assertRaises(ValueError): self.rows()
    def test_backdate(self):
        self.write()
        with self.assertRaises(ValueError): self.write(now=NOW.replace(day=9))
    def test_gap(self):
        self.write(); self.write(now=NOW.replace(day=13)); self.assertEqual(len(self.rows()), 2)
        m = metrics(self.rows(), date(2026,12,13)); self.assertEqual(m['missing_days_through_today'], 2); self.assertEqual(m['current_streak'], 1)
    def test_streak(self):
        self.write(); self.write(now=NOW.replace(day=11)); self.write(now=NOW.replace(day=12))
        m = metrics(self.rows(), date(2026,12,13)); self.assertEqual(m['current_streak'], 3); self.assertEqual(m['longest_streak'], 3)
        self.assertEqual(metrics(self.rows(), date(2026,12,14))['current_streak'], 0)
    def test_svg(self):
        self.write(); root = ET.fromstring(render_svg(self.rows(), date(2026,12,10)))
        self.assertEqual(root.tag, '{http://www.w3.org/2000/svg}svg')
        self.assertIn('automated activity only', ''.join(root.itertext()))
    def test_empty_metrics(self):
        self.assertEqual(metrics([], date(2026,12,10))['longest_streak'], 0)
    def test_missing_verify(self):
        self.assertEqual(main(['--state', str(self.path), 'verify']), 1)
    def test_duplicate_dry(self):
        self.write(); self.assertFalse(self.write(dry_run=True)[0])
    def test_invalid_source(self):
        self.write(); data = load_state(self.path); row = data['heartbeats'][0]; row['source'] = 'manual'; row['sha256'] = digest(row); self.path.write_text(json.dumps(data))
        with self.assertRaises(ValueError): self.rows()

if __name__ == '__main__': unittest.main()
