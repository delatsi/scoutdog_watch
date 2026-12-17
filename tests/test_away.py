from tests.base import ClubCase

SD = ("away", "plan", "--destination", "san diego", "--from", "2026-12-26", "--to", "2026-12-30",
      "--latest", "10:00",
      "--blackout", "2026-12-27T00:00/2026-12-27T23:59",
      "--blackout", "2026-12-28T12:00/2026-12-28T20:00")


class AwayTests(ClubCase):
    def test_san_diego_two_morning_rounds_under_200(self):
        out = self.ok(*SD, "--rounds", 2, "--total-budget-usd", "200")
        self.assertTrue(out["feasible"])
        it = out["itinerary"]
        self.assertEqual([r["tee_time_id"] for r in it["rounds"]], ["sd-001", "sd-003"])
        self.assertEqual(it["total_known_cents_per_golfer"], 18400)
        self.assertLessEqual(it["total_known_cents_per_golfer"], 20000)
        for r in it["rounds"]:
            self.assertLess(r["start_at"][11:16], "10:01")
            self.assertEqual(r["data_status"], "fixture")
        days = [r["start_at"][:10] for r in it["rounds"]]
        self.assertEqual(len(set(days)), 2)
        self.assertNotIn("2026-12-27", days)                 # family day
        self.assertEqual(out["excluded_by_reason"]["family_blackout"], 2)
        self.assertTrue(any("buffer" in a for a in out["assumptions"]))

    def test_round_plus_buffer_must_clear_the_blackout(self):
        # sd-004 starts 09:40 on the 28th; play + buffer runs into the noon family block.
        out = self.ok(*SD, "--rounds", 2, "--total-budget-usd", "400")
        used = {r["tee_time_id"] for plan in [out["itinerary"], *out["alternatives"]]
                for r in plan["rounds"]}
        self.assertNotIn("sd-004", used)
        self.assertNotIn("sd-002", used)

    def test_alternatives_are_within_budget_and_flag_unknown_fees(self):
        out = self.ok(*SD, "--rounds", 2, "--total-budget-usd", "200")
        self.assertTrue(out["alternatives"])
        for alt in out["alternatives"]:
            self.assertLessEqual(alt["total_known_cents_per_golfer"], 20000)
        self.assertTrue(any(not alt["fees_complete"] for alt in out["alternatives"]))

    def test_over_budget_is_reported_as_infeasible_with_the_gap(self):
        out = self.ok(*SD, "--rounds", 2, "--total-budget-usd", "150")
        self.assertFalse(out["feasible"])
        self.assertIsNone(out["itinerary"])
        self.assertIn("$34.00 over", out["infeasible_because"][0])
        self.assertEqual(out["nearest_miss"]["total_known_cents_per_golfer"], 18400)

    def test_missing_price_is_flagged_and_never_used(self):
        out = self.ok(*SD, "--rounds", 2, "--total-budget-usd", "200")
        self.assertEqual(out["missing_data"]["tee_times_without_price"], ["sd-008"])

    def test_too_few_usable_tee_times_is_infeasible(self):
        out = self.ok("away", "plan", "--destination", "san diego", "--from", "2026-12-27",
                      "--to", "2026-12-27", "--rounds", 2, "--total-budget-usd", "500")
        self.assertFalse(out["feasible"])
        self.assertIn("only 1", out["infeasible_because"][0])

    def test_blackout_validation(self):
        self.err("invalid_blackout", *SD[:8], "--rounds", 1, "--total-budget-usd", "200",
                 "--blackout", "2026-12-28T20:00/2026-12-28T12:00")

    def test_saved_trip_reuses_club_for_group_invites(self):
        out = self.ok(*SD, "--rounds", 2, "--total-budget-usd", "200", "--save")
        rounds = self.ok("away", "propose", "--trip", out["trip_id"])["rounds"]
        self.assertEqual(len(rounds), 2)
        rid = rounds[0]["round"]["round_id"]
        self.ok("club", "invite", "--round", rid, "--players", "alex")
        st = self.as_("alex", "club", "rsvp", "--round", rid, "--answer", "in")
        self.assertEqual(self.ids(st["confirmed"]), ["sam", "alex"])
