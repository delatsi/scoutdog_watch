"""Shared test harness: each test gets its own database and a pinned clock."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT / "workspace"
sys.path.insert(0, str(ROOT))

from sunday_club import cli  # noqa: E402

SIM = {p: ["--channel", "sim", "--sender", f"sim-{p}"]
       for p in ("sam", "alex", "blair", "casey", "devon", "eli")}


class ClubCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["SUNDAY_CLUB_DB"] = str(Path(self._tmp.name) / "test.db")
        os.environ["SUNDAY_CLUB_NOW"] = "2026-12-17T10:00:00"
        # A private workspace per test: example config only, so a developer's
        # real channel-identities.json can never leak into the tests.
        home = Path(self._tmp.name) / "workspace"
        (home / "config").mkdir(parents=True)
        for f in (WORKSPACE / "config").glob("*.example.json"):
            shutil.copy(f, home / "config" / f.name)
        self.home = home
        os.environ["SUNDAY_CLUB_HOME"] = str(home)
        for k in ("OPENCLAW_CHANNEL_CONTEXT", "SUNDAY_CLUB_OPERATOR"):
            os.environ.pop(k, None)
        self.ok("reset", "--seed")

    def tearDown(self):
        for k in ("OPENCLAW_CHANNEL_CONTEXT", "SUNDAY_CLUB_OPERATOR"):
            os.environ.pop(k, None)
        self._tmp.cleanup()

    def call(self, *argv):
        code, payload = cli.run([str(a) for a in argv])
        json.dumps(payload)  # every result must be JSON-serialisable
        return code, payload

    def ok(self, *argv):
        code, payload = self.call(*argv)
        self.assertEqual(code, 0, payload)
        return payload

    def err(self, expected_code, *argv):
        code, payload = self.call(*argv)
        self.assertEqual(code, 2, payload)
        self.assertEqual(payload["error"]["code"], expected_code, payload)
        return payload["error"]

    def as_(self, player, *argv):
        return self.ok(*SIM[player], *argv)

    def round_with_invites(self, tee="bay-004", players="alex,blair,casey,devon"):
        rid = self.ok("club", "propose", "--tee-time", tee)["round"]["round_id"]
        self.ok("club", "invite", "--round", rid, "--players", players)
        return rid

    @staticmethod
    def ids(rows):
        return [r["player"] for r in rows]
