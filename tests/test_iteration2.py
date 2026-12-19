"""Iteration 2: idempotent proposals, explicit pricing, channel-bound identity,
shared round context and recovery after an interrupted turn."""
import json
import os

from tests.base import SIM, ClubCase

TG = {"9001": "sam", "9002": "alex", "9003": "blair", "9004": "casey", "9005": "devon"}


def ctx(sender):
    return json.dumps({"sender": {"id": sender}, "chat": {"id": "-100777"}})


class IdempotencyAndPricing(ClubCase):
    def test_proposing_the_same_tee_time_twice_returns_the_same_round(self):
        a = self.ok("club", "propose", "--tee-time", "bay-004")
        b = self.ok("club", "propose", "--tee-time", "bay-004")
        self.assertFalse(a["already_proposed"])
        self.assertTrue(b["already_proposed"])
        self.assertEqual(a["round"]["round_id"], b["round"]["round_id"])
        self.assertEqual(len(b["confirmed"]), 1)

    def test_pricing_separates_per_player_confirmed_total_and_full_foursome(self):
        p = self.ok("club", "propose", "--tee-time", "bay-004")["pricing"]
        self.assertEqual(p["per_player_display"], "$72.00")
        self.assertEqual(p["total_for_confirmed_display"], "$72.00")
        self.assertEqual(p["total_if_all_four_play_display"], "$288.00")
        self.assertIn("$68.00 green fee + $4.00 fees", p["breakdown"])

    def test_price_change_requires_a_basis(self):
        self.round_with_invites()
        self.err("price_basis_required", "club", "set-price", "--price-usd", "75")

    def test_all_in_quote_is_not_topped_up_with_fees(self):
        self.round_with_invites()
        p = self.ok("club", "set-price", "--price-usd", "75", "--basis", "all_in")["pricing"]
        self.assertEqual(p["per_player_display"], "$75.00")
        self.assertIn("all-in", p["breakdown"])

    def test_green_fee_quote_keeps_listed_fees_and_says_so(self):
        self.round_with_invites()
        p = self.ok("club", "set-price", "--price-usd", "75", "--basis", "green_fee")["pricing"]
        self.assertEqual(p["per_player_display"], "$79.00")
        self.assertIn("$75.00 green fee + $4.00 fees", p["breakdown"])

    def test_round_argument_defaults_to_the_upcoming_round(self):
        self.round_with_invites()
        out = self.as_("alex", "club", "rsvp", "--answer", "in")
        self.assertEqual(out["result"]["status"], "confirmed")
        fp = self.ok("approval", "request")["fingerprint"]
        self.ok("approval", "grant", "--fingerprint", fp)
        self.assertFalse(self.ok("handoff")["booking_executed"])


class ChannelBoundIdentity(ClubCase):
    def setUp(self):
        super().setUp()
        ids = self.home.parent / "channel-identities.json"
        ids.write_text(json.dumps({"channel": "telegram", "identities": TG}))
        os.environ["SUNDAY_CLUB_OPERATOR"] = "1"
        out = self.ok("reset", "--seed", "--identities", ids)
        self.assertEqual(out["identity_mode"], "channel-bound")
        self.ok("club", "propose", "--tee-time", "bay-004")
        self.ok("club", "invite", "--players", "alex,blair,casey,devon")
        os.environ.pop("SUNDAY_CLUB_OPERATOR")

    def op(self, *argv):
        os.environ["SUNDAY_CLUB_OPERATOR"] = "1"
        try:
            return self.ok(*argv)
        finally:
            os.environ.pop("SUNDAY_CLUB_OPERATOR")

    def tg(self, sender, *argv):
        os.environ["OPENCLAW_CHANNEL_CONTEXT"] = ctx(sender)
        try:
            return self.call(*argv)
        finally:
            os.environ.pop("OPENCLAW_CHANNEL_CONTEXT")

    def test_invitations_default_to_the_real_channel(self):
        st = self.tg("9001", "club", "status")[1]
        self.assertEqual(st["invitation_transports"], ["agent_channel"])

    def test_rsvp_is_recorded_for_the_channel_sender(self):
        code, out = self.tg("9002", "club", "rsvp", "--answer", "in")
        self.assertEqual((code, out["result"]["player"]), (0, "alex"))

    def test_sender_flags_cannot_impersonate_another_player(self):
        code, out = self.tg("9002", "--channel", "telegram", "--sender", "9003",
                            "club", "rsvp", "--answer", "in")
        self.assertEqual(out["error"]["code"], "identity_bound")
        code, out = self.tg("9002", *SIM["blair"], "club", "rsvp", "--answer", "in")
        self.assertEqual(out["error"]["code"], "identity_bound")
        st = self.tg("9001", "club", "status")[1]
        self.assertEqual(self.ids(st["confirmed"]), ["sam"])
        actions = [e["action"] for e in self.tg("9001", "audit")[1]["entries"]]
        self.assertIn("auth.impersonation_refused", actions)

    def test_guest_cannot_use_owner_actions(self):
        for argv in (("approval", "request"), ("handoff",),
                     ("club", "set-price", "--price-usd", "1", "--basis", "all_in"),
                     ("club", "invite", "--players", "devon"),
                     ("approval", "grant", "--fingerprint", "0" * 16)):
            code, out = self.tg("9002", *argv)
            self.assertEqual(out["error"]["code"], "guest_rsvp_only", argv)

    def test_guest_is_limited_to_rsvp_and_round_status(self):
        for argv in (("play", "deals"), ("train", "plan"), ("style", "outfit"), ("brief",),
                     ("audit",), ("activity",), ("club", "outbox"),
                     ("away", "plan", "--destination", "san diego", "--from", "2026-12-26",
                      "--to", "2026-12-30", "--rounds", "2", "--total-budget-usd", "200")):
            code, out = self.tg("9002", *argv)
            self.assertEqual((code, out["error"]["code"]), (2, "guest_rsvp_only"), argv)
        for argv in (("whoami",), ("club", "status"), ("club", "rsvp", "--answer", "yes"),
                     ("club", "rsvp", "--answer", "cancel")):
            code, out = self.tg("9002", *argv)
            self.assertEqual(code, 0, (argv, out))
        events = json.dumps(self.op("audit", "--limit", "50")["entries"])
        self.assertIn("auth.guest_refused", events)

    def test_host_keeps_every_command(self):
        for argv in (("play", "deals"), ("train", "plan"), ("brief",), ("club", "status"),
                     ("approval", "request")):
            code, out = self.tg("9001", *argv)
            self.assertEqual(code, 0, (argv, out))

    def test_unknown_account_is_refused(self):
        code, out = self.tg("4242", "club", "rsvp", "--answer", "in")
        self.assertEqual(out["error"]["code"], "unknown_sender")

    def test_without_channel_identity_nobody_is_acted_for(self):
        code, out = self.call("club", "rsvp", "--answer", "in")
        self.assertEqual(out["error"]["code"], "no_trusted_sender")
        code, out = self.call(*SIM["alex"], "club", "rsvp", "--answer", "in")
        self.assertEqual(out["error"]["code"], "no_trusted_sender")
        code, out = self.call("approval", "request")
        self.assertEqual(out["error"]["code"], "no_trusted_sender")

    def test_read_only_commands_still_work_for_scheduled_runs(self):
        self.assertEqual(self.call("brief")[0], 0)
        self.assertEqual(self.call("play", "search", "--destination", "bay area",
                                   "--from", "2026-12-19", "--to", "2026-12-20")[0], 0)

    def test_reset_is_refused_from_chat(self):
        code, out = self.tg("9001", "reset", "--seed")
        self.assertEqual(out["error"]["code"], "operator_only")

    def test_full_foursome_waitlist_and_promotion_by_channel_identity(self):
        for s in ("9003", "9002", "9004", "9005"):
            self.tg(s, "club", "rsvp", "--answer", "in")
        dup = self.tg("9002", "club", "rsvp", "--answer", "in")[1]
        self.assertTrue(dup["result"]["duplicate"])
        self.assertEqual(self.ids(dup["waitlist"]), ["devon"])
        out = self.tg("9003", "club", "rsvp", "--answer", "out")[1]
        self.assertEqual(out["result"]["promoted"], "devon")
        self.assertEqual(self.ids(out["confirmed"]), ["sam", "alex", "casey", "devon"])


class SharedContextAndRecovery(ClubCase):
    def test_train_and_style_inherit_the_upcoming_round(self):
        self.round_with_invites()
        t = self.ok("train", "plan")
        self.assertEqual(t["context"], "your upcoming round")
        self.assertTrue(t["course_traits"])
        s = self.ok("style", "outfit")
        self.assertTrue(s["weather"]["available"])
        self.assertEqual(s["for_course"], t["for_course"])

    def test_named_course_works_without_any_round(self):
        t = self.ok("train", "plan", "--course", "fixture pines")
        self.assertTrue(t["course_traits"])
        s = self.ok("style", "outfit", "--course", "fixture pines", "--date", "2026-12-20")
        self.assertTrue(s["weather"]["available"])
        self.err("course_not_found", "train", "plan", "--course", "augusta")

    def test_explicit_course_overrides_the_round(self):
        self.round_with_invites()
        s = self.ok("style", "outfit", "--course", "coastal mesa", "--date", "2026-12-26")
        self.assertEqual(s["destination"], "san diego")

    def test_activity_reports_committed_changes_in_plain_words(self):
        self.round_with_invites()
        self.as_("blair", "club", "rsvp", "--answer", "in")
        out = self.ok("activity")
        text = " | ".join(e["what"] for e in out["committed_events"])
        self.assertIn("blair: replied IN -> confirmed", text)
        self.assertEqual(self.ids(out["current_round"]["confirmed"]), ["sam", "blair"])
