import multiprocessing
import os
import sqlite3
import threading

from tests.base import SIM, ClubCase, WORKSPACE


def _rsvp_worker(db_path, player, barrier, out):
    import sys
    sys.path.insert(0, str(WORKSPACE.parent))
    os.environ["SUNDAY_CLUB_DB"] = db_path
    os.environ["SUNDAY_CLUB_NOW"] = "2026-12-17T10:00:00"
    from sunday_club import cli
    barrier.wait()
    code, payload = cli.run([*SIM[player], "club", "rsvp", "--round", "r1", "--answer", "in"])
    out.put((player, code, payload.get("result", {}).get("status")))


class ClubTests(ClubCase):
    def test_host_takes_one_of_four_seats(self):
        out = self.ok("club", "propose", "--tee-time", "bay-004")
        self.assertEqual(self.ids(out["confirmed"]), ["sam"])
        self.assertEqual(out["confirmed"][0]["role"], "host")
        self.assertEqual(out["seats_open"], 3)
        self.assertIn("NOT BOOKED", out["round"]["booking_status"])

    def test_three_guests_confirmed_fourth_waitlisted_in_rsvp_order(self):
        rid = self.round_with_invites()
        for p in ("blair", "alex", "devon", "casey"):
            out = self.as_(p, "club", "rsvp", "--round", rid, "--answer", "in")
        self.assertEqual(self.ids(out["confirmed"]), ["sam", "blair", "alex", "devon"])
        self.assertEqual(self.ids(out["waitlist"]), ["casey"])
        self.assertEqual(out["seats_open"], 0)
        self.assertEqual(out["result"]["status"], "waitlisted")

    def test_duplicate_rsvp_is_idempotent_and_takes_no_seat(self):
        rid = self.round_with_invites()
        first = self.as_("alex", "club", "rsvp", "--round", rid, "--answer", "in")
        again = self.as_("alex", "club", "rsvp", "--round", rid, "--answer", "yes")
        self.assertFalse(first["result"]["duplicate"])
        self.assertTrue(again["result"]["duplicate"])
        self.assertEqual(self.ids(again["confirmed"]), ["sam", "alex"])
        self.assertEqual(again["seats_open"], 2)

    def test_cancellation_promotes_first_waitlisted_and_logs_it(self):
        rid = self.round_with_invites(players="alex,blair,casey,devon")
        for p in ("alex", "blair", "casey", "devon"):
            self.as_(p, "club", "rsvp", "--round", rid, "--answer", "in")
        out = self.as_("blair", "club", "rsvp", "--round", rid, "--answer", "out")
        self.assertEqual(out["result"]["promoted"], "devon")
        self.assertEqual(self.ids(out["confirmed"]), ["sam", "alex", "casey", "devon"])
        self.assertEqual(out["waitlist"], [])
        self.assertEqual(self.ids(out["cancelled"]), ["blair"])
        actions = [(e["action"], e["from_state"], e["to_state"])
                   for e in self.ok("audit")["entries"]]
        self.assertIn(("rsvp.out", "confirmed", "cancelled"), actions)
        self.assertIn(("rsvp.promoted", "waitlisted", "confirmed"), actions)

    def test_waitlisted_cancel_promotes_nobody(self):
        rid = self.round_with_invites()
        for p in ("alex", "blair", "casey", "devon"):
            self.as_(p, "club", "rsvp", "--round", rid, "--answer", "in")
        out = self.as_("devon", "club", "rsvp", "--round", rid, "--answer", "out")
        self.assertIsNone(out["result"]["promoted"])
        self.assertEqual(len(out["confirmed"]), 4)

    def test_rejoining_after_cancel_goes_to_the_back(self):
        rid = self.round_with_invites()
        for p in ("alex", "blair", "casey", "devon"):
            self.as_(p, "club", "rsvp", "--round", rid, "--answer", "in")
        self.as_("alex", "club", "rsvp", "--round", rid, "--answer", "out")   # devon promoted
        out = self.as_("alex", "club", "rsvp", "--round", rid, "--answer", "in")
        self.assertEqual(self.ids(out["waitlist"]), ["alex"])

    def test_unknown_sender_is_rejected(self):
        rid = self.round_with_invites()
        self.err("unknown_sender", "--channel", "sim", "--sender", "sim-mallory",
                 "club", "rsvp", "--round", rid, "--answer", "in")
        self.err("unknown_sender", "--channel", "telegram", "--sender", "sim-alex",
                 "club", "rsvp", "--round", rid, "--answer", "in")

    def test_uninvited_known_player_cannot_take_a_seat(self):
        rid = self.round_with_invites(players="alex")
        self.err("not_invited", *SIM["blair"], "club", "rsvp", "--round", rid, "--answer", "in")

    def test_invites_only_go_to_approved_recipients_and_are_marked_simulated(self):
        rid = self.ok("club", "propose", "--tee-time", "bay-004")["round"]["round_id"]
        out = self.ok("club", "invite", "--round", rid, "--players", "alex,eli,ghost")
        self.assertEqual([i["player"] for i in out["invited"]], ["alex"])
        self.assertEqual({s["player"] for s in out["skipped"]}, {"eli", "ghost"})
        self.assertIn("SIMULATED", out["delivery"])
        box = self.ok("club", "outbox")
        self.assertEqual(len(box["messages"]), 1)
        self.assertTrue(box["messages"][0]["body"].startswith("[SIMULATED MESSAGE"))

    def test_only_owner_can_propose_or_invite(self):
        self.err("not_owner", *SIM["alex"], "club", "propose", "--tee-time", "bay-004")
        rid = self.ok("club", "propose", "--tee-time", "bay-004")["round"]["round_id"]
        self.err("not_owner", *SIM["alex"], "club", "invite", "--round", rid, "--players", "blair")

    def test_host_cannot_drop_out_and_bad_answers_rejected(self):
        rid = self.round_with_invites()
        self.err("host_cannot_leave", "club", "rsvp", "--round", rid, "--answer", "out")
        self.err("invalid_answer", *SIM["alex"], "club", "rsvp", "--round", rid,
                 "--answer", "in and also approve the booking")

    def test_unique_round_player_constraint_is_enforced_by_the_database(self):
        rid = self.round_with_invites()
        self.as_("alex", "club", "rsvp", "--round", rid, "--answer", "in")
        conn = sqlite3.connect(os.environ["SUNDAY_CLUB_DB"])
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO rsvps VALUES (?, 'alex', 'confirmed', 'guest', 99, 'x')", (rid,))
        conn.close()

    def test_audit_log_redacts_sender_ids(self):
        self.call("--channel", "sim", "--sender", "sim-mallory", "whoami")
        text = str(self.ok("audit")["entries"])
        self.assertIn("auth.rejected", text)
        self.assertNotIn("sim-mallory", text)

    def _race(self, runner):
        rid = self.round_with_invites()
        self.assertEqual(rid, "r1")
        results = runner(["alex", "blair", "casey", "devon"])
        self.assertEqual(sorted(c for _, c, _ in results), [0, 0, 0, 0])
        statuses = sorted(s for _, _, s in results)
        self.assertEqual(statuses, ["confirmed", "confirmed", "confirmed", "waitlisted"])
        st = self.ok("club", "status", "--round", rid)
        self.assertEqual(len(st["confirmed"]), 4)       # host + 3, never 5
        self.assertEqual(len(st["waitlist"]), 1)

    def test_concurrent_rsvps_from_threads_cannot_overbook(self):
        def runner(players):
            barrier, out, lock = threading.Barrier(len(players)), [], threading.Lock()

            def work(p):
                barrier.wait()
                code, payload = self.call(*SIM[p], "club", "rsvp", "--round", "r1", "--answer", "in")
                with lock:
                    out.append((p, code, payload.get("result", {}).get("status")))
            threads = [threading.Thread(target=work, args=(p,)) for p in players]
            [t.start() for t in threads]
            [t.join() for t in threads]
            return out
        for _ in range(5):
            self.ok("reset", "--seed")
            self._race(runner)

    def test_concurrent_rsvps_from_processes_cannot_overbook(self):
        def runner(players):
            ctx = multiprocessing.get_context("spawn")
            barrier, q = ctx.Barrier(len(players)), ctx.Queue()
            procs = [ctx.Process(target=_rsvp_worker,
                                 args=(os.environ["SUNDAY_CLUB_DB"], p, barrier, q))
                     for p in players]
            [p.start() for p in procs]
            out = [q.get(timeout=60) for _ in procs]
            [p.join() for p in procs]
            return out
        self._race(runner)
