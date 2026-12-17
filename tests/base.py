"""Shared test harness: each test gets its own database and a pinned clock."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT / "workspace"
sys.path.insert(0, str(WORKSPACE))

from sunday_club import cli  # noqa: E402

SIM = {p: ["--channel", "sim", "--sender", f"sim-{p}"]
       for p in ("sam", "alex", "blair", "casey", "devon", "eli")}


class ClubCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["SUNDAY_CLUB_DB"] = str(Path(self._tmp.name) / "test.db")
        os.environ["SUNDAY_CLUB_NOW"] = "2026-12-17T10:00:00"
        os.environ.pop("SUNDAY_CLUB_HOME", None)
        self.ok("reset", "--seed")

    def tearDown(self):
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
