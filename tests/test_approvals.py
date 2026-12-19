from tests.base import SIM, ClubCase


class ApprovalTests(ClubCase):
    def setUp(self):
        super().setUp()
        self.rid = self.round_with_invites()
        for p in ("alex", "blair", "casey"):
            self.as_(p, "club", "rsvp", "--round", self.rid, "--answer", "in")

    def approve(self):
        fp = self.ok("approval", "request", "--round", self.rid)["fingerprint"]
        return fp, self.ok("approval", "grant", "--round", self.rid, "--fingerprint", fp)

    def test_approval_is_explicit_and_starts_unrequested(self):
        st = self.ok("approval", "status", "--round", self.rid)
        self.assertEqual(st["status"], "not_requested")
        self.assertFalse(st["valid_for_handoff"])
        self.err("approval_required", "handoff", "--round", self.rid)

    def test_owner_approval_enables_manual_handoff_only(self):
        _, st = self.approve()
        self.assertEqual(st["status"], "approved")
        out = self.ok("handoff", "--round", self.rid)
        self.assertFalse(out["booking_executed"])
        self.assertFalse(out["payment_executed"])
        self.assertIn("NO BOOKING", out["notice"])
        self.assertEqual(out["approved"]["confirmed_players"], ["alex", "blair", "casey", "sam"])
        self.assertEqual(out["approved"]["group_total_known_cents"], 4 * 7200)

    def test_guest_cannot_approve_or_get_handoff(self):
        fp = self.ok("approval", "request", "--round", self.rid)["fingerprint"]
        self.err("not_owner", *SIM["alex"], "approval", "grant", "--round", self.rid,
                 "--fingerprint", fp)
        self.err("not_owner", *SIM["alex"], "approval", "request", "--round", self.rid)
        self.ok("approval", "grant", "--round", self.rid, "--fingerprint", fp)
        self.err("not_owner", *SIM["alex"], "handoff", "--round", self.rid)

    def test_wrong_fingerprint_approves_nothing(self):
        self.ok("approval", "request", "--round", self.rid)
        self.err("stale_approval", "approval", "grant", "--round", self.rid,
                 "--fingerprint", "0000000000000000")
        self.assertEqual(self.ok("approval", "status", "--round", self.rid)["status"], "invalidated")

    def test_price_change_invalidates_approval(self):
        self.approve()
        out = self.ok("club", "set-price", "--round", self.rid, "--price-usd", "75", "--basis", "green_fee")
        self.assertEqual(out["approvals_invalidated"], 1)
        st = self.ok("approval", "status", "--round", self.rid)
        self.assertEqual(st["status"], "invalidated")
        self.assertEqual(st["invalidated_reason"], "price changed")
        self.err("approval_required", "handoff", "--round", self.rid)

    def test_group_change_invalidates_approval(self):
        self.approve()
        self.as_("devon", "club", "rsvp", "--round", self.rid, "--answer", "in")  # waitlist only
        self.assertEqual(self.ok("approval", "status", "--round", self.rid)["status"], "approved")
        self.as_("alex", "club", "rsvp", "--round", self.rid, "--answer", "out")  # devon promoted
        self.assertEqual(self.ok("approval", "status", "--round", self.rid)["status"], "invalidated")
        self.err("approval_required", "handoff", "--round", self.rid)

    def test_change_between_request_and_grant_is_caught(self):
        fp = self.ok("approval", "request", "--round", self.rid)["fingerprint"]
        self.ok("club", "set-price", "--round", self.rid, "--price-usd", "99", "--basis", "green_fee")
        self.err("no_pending_approval", "approval", "grant", "--round", self.rid,
                 "--fingerprint", fp)

    def test_reapproval_after_change_works(self):
        old, _ = self.approve()
        self.ok("club", "set-price", "--round", self.rid, "--price-usd", "75", "--basis", "green_fee")
        new, st = self.approve()
        self.assertNotEqual(old, new)
        self.assertTrue(st["valid_for_handoff"])

    def test_no_booking_or_payment_command_exists(self):
        for cmd in ("book", "pay", "purchase", "checkout"):
            self.err("usage", cmd)
        self.err("usage", "club", "book", "--round", self.rid)
