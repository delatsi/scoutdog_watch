"""Demo crew: the host can have the synthetic guests "reply" while a real chat
channel is bound. Operator switch, host only, labelled, never for a player who
has a real account."""
import json
import os

from tests.base import SIM, ClubCase


def ctx(sender):
    return json.dumps({"sender": {"id": sender}, "chat": {"id": "9001"}})


class ChannelCase(ClubCase):
    IDS = {"9001": "sam"}
    DEMO_CREW = True

    def setUp(self):
        super().setUp()
        ids = self.home.parent / "channel-identities.json"
        ids.write_text(json.dumps({"channel": "telegram", "identities": self.IDS}))
        os.environ["SUNDAY_CLUB_OPERATOR"] = "1"
        argv = ["reset", "--seed", "--identities", ids] + (["--demo-crew"] if self.DEMO_CREW else [])
        self.reset_out = self.ok(*argv)
        os.environ.pop("SUNDAY_CLUB_OPERATOR")

    def tg(self, sender, *argv):
        os.environ["OPENCLAW_CHANNEL_CONTEXT"] = ctx(sender)
        try:
            return self.call(*argv)
        finally:
            os.environ.pop("OPENCLAW_CHANNEL_CONTEXT")

    def host(self, *argv):
        code, out = self.tg("9001", *argv)
        self.assertEqual(code, 0, out)
        return out

    def invited_round(self):
        self.host("club", "propose", "--tee-time", "bay-004")
        return self.host("club", "invite", "--players", "alex,blair,casey,devon")


class DemoCrewOn(ChannelCase):
    def test_reset_reports_the_mode(self):
        self.assertEqual(self.reset_out["identity_mode"], "channel-bound")
        self.assertTrue(self.reset_out["demo_crew"])

    def test_invitations_are_simulated_and_say_so(self):
        out = self.invited_round()
        self.assertEqual(out["transport"], "simulated")
        self.assertIn("SIMULATED", out["delivery"])
        self.assertEqual(len(out["invited"]), 4)
        for m in out["invited"]:
            self.assertTrue(m["message"].startswith("[SIMULATED MESSAGE"), m)

    def test_three_seated_fourth_waitlisted_in_reply_order(self):
        self.invited_round()
        out = self.host("club", "simulate", "--replies", "blair:in,alex:in,casey:in,devon:in")
        self.assertEqual(self.ids(out["confirmed"]), ["sam", "blair", "alex", "casey"])
        self.assertEqual(self.ids(out["waitlist"]), ["devon"])
        self.assertEqual([s["status"] for s in out["steps"]],
                         ["confirmed", "confirmed", "confirmed", "waitlisted"])
        self.assertTrue(all(s["simulated"] for s in out["steps"]))
        self.assertIn("SIMULATED", out["label"])
        self.assertEqual(out["simulated_replies_from"], ["alex", "blair", "casey", "devon"])

    def test_duplicate_changes_nothing_and_cancellation_promotes(self):
        self.invited_round()
        self.host("club", "simulate", "--replies", "blair:in,alex:in,casey:in,devon:in")
        out = self.host("club", "simulate", "--replies", "alex:in, blair:out")
        self.assertTrue(out["steps"][0]["duplicate"])
        self.assertEqual(out["steps"][1]["status"], "cancelled")
        self.assertEqual(out["steps"][1]["promoted"], "devon")
        self.assertEqual(self.ids(out["confirmed"]), ["sam", "alex", "casey", "devon"])
        self.assertEqual(out["waitlist"], [])

    def test_simulated_replies_are_audited_as_simulated(self):
        self.invited_round()
        self.host("club", "simulate", "--replies", "blair:in")
        rows = [e for e in self.host("audit")["entries"] if e["action"] == "rsvp.simulated"]
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["actor"], rows[0]["detail"]["player"]), ("sam", "blair"))

    def test_status_names_who_was_simulated(self):
        self.invited_round()
        self.host("club", "simulate", "--replies", "casey:in")
        self.assertEqual(self.host("club", "status")["simulated_replies_from"], ["casey"])

    def test_impersonation_flags_are_still_refused(self):
        self.invited_round()
        code, out = self.tg("9001", *SIM["blair"], "club", "rsvp", "--answer", "in")
        self.assertEqual(out["error"]["code"], "identity_bound")
        self.assertEqual(self.ids(self.host("club", "status")["confirmed"]), ["sam"])

    def test_bad_input_applies_nothing(self):
        self.invited_round()
        for replies, code in (("blair:in,eli:in", "not_invited"),
                              ("blair:in,sam:out", "cannot_simulate_host"),
                              ("blair:in,nobody:in", "unknown_player"),
                              ("blair:in,alex:maybe", "invalid_replies"),
                              ("blair", "invalid_replies"),
                              ("", "invalid_replies")):
            c, out = self.tg("9001", "club", "simulate", "--replies", replies)
            self.assertEqual(out["error"]["code"], code, replies)
        self.assertEqual(self.ids(self.host("club", "status")["confirmed"]), ["sam"])


class DemoCrewWithARealGuest(ChannelCase):
    IDS = {"9001": "sam", "9002": "alex"}

    def test_a_player_with_a_real_account_cannot_be_simulated(self):
        self.invited_round()
        c, out = self.tg("9001", "club", "simulate", "--replies", "blair:in,alex:in")
        self.assertEqual(out["error"]["code"], "player_has_real_account")
        self.assertEqual(self.ids(self.host("club", "status")["confirmed"]), ["sam"])

    def test_a_guest_cannot_simulate(self):
        self.invited_round()
        c, out = self.tg("9002", "club", "simulate", "--replies", "blair:in")
        self.assertEqual(out["error"]["code"], "guest_rsvp_only")

    def test_the_real_guest_still_replies_for_themselves(self):
        self.invited_round()
        c, out = self.tg("9002", "club", "rsvp", "--answer", "in")
        self.assertEqual((c, out["result"]["player"]), (0, "alex"))
        self.assertEqual(self.host("club", "status")["simulated_replies_from"], [])


class DemoCrewOff(ChannelCase):
    DEMO_CREW = False

    def test_off_by_default(self):
        self.assertFalse(self.reset_out["demo_crew"])
        out = self.invited_round()
        self.assertEqual(out["transport"], "agent_channel")
        c, out = self.tg("9001", "club", "simulate", "--replies", "blair:in")
        self.assertEqual(out["error"]["code"], "demo_crew_off")
        self.assertEqual(self.ids(self.host("club", "status")["confirmed"]), ["sam"])


class LocalMode(ClubCase):
    def test_simulate_works_without_a_chat_channel(self):
        self.round_with_invites()
        out = self.ok("club", "simulate", "--replies", "blair:in,alex:in,casey:in,devon:in")
        self.assertEqual(self.ids(out["waitlist"]), ["devon"])

    def test_only_the_owner_can_simulate(self):
        self.round_with_invites()
        self.err("not_owner", *SIM["alex"], "club", "simulate", "--replies", "blair:in")
