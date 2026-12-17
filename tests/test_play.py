from datetime import datetime

from tests.base import ClubCase

BAY = ("play", "search", "--destination", "bay area", "--from", "2026-12-19", "--to", "2026-12-20")


class PlayTests(ClubCase):
    def test_results_respect_budget_dates_and_group(self):
        out = self.ok(*BAY, "--budget-usd", "80", "--desired", "08:00", "--group-size", 4)
        self.assertTrue(out["options"])
        for o in out["options"]:
            self.assertLessEqual(o["total_known_cents"], 8000)
            self.assertIn(datetime.fromisoformat(o["start_at"]).date().isoformat(),
                          ("2026-12-19", "2026-12-20"))
            self.assertGreaterEqual(o["players_listed"], 4)
            self.assertTrue(o["reasons"])
        self.assertEqual(out["options"][0]["tee_time_id"], "bay-004")
        self.assertEqual(out["excluded_by_reason"]["over_budget"], 2)
        self.assertEqual(out["excluded_by_reason"]["missing_price"], 1)

    def test_every_option_is_labelled_fixture_and_never_claims_availability(self):
        out = self.ok(*BAY)
        self.assertEqual(out["data_status"], "fixture")
        for o in out["options"]:
            self.assertEqual(o["data_status"], "fixture")
            self.assertIn("NOT ASSERTED", o["availability"])
            self.assertTrue(o["source"] and o["observed_at"] and o["price_basis"])

    def test_ranking_is_deterministic(self):
        a = self.ok(*BAY, "--budget-usd", "100", "--limit", 10)
        b = self.ok(*BAY, "--budget-usd", "100", "--limit", 10)
        self.assertEqual(a["options"], b["options"])

    def test_hostile_provider_text_is_withheld_and_bad_url_dropped(self):
        out = self.ok(*BAY, "--limit", 10)
        row = next(o for o in out["options"] if o["tee_time_id"] == "bay-008")
        self.assertIn("provider_text_withheld", row["flags"])
        self.assertIn("booking_url_rejected", row["flags"])
        self.assertIsNone(row["booking_url"])
        self.assertNotIn("gnore", str(out))
        self.assertNotIn("attacker", str(out))

    def test_booking_url_only_when_supplied(self):
        out = self.ok(*BAY, "--limit", 10)
        by_id = {o["tee_time_id"]: o for o in out["options"]}
        self.assertTrue(by_id["bay-004"]["booking_url"].startswith("https://example.com/"))
        self.assertIsNone(by_id["bay-002"]["booking_url"])

    def test_unknown_fees_are_flagged_not_guessed(self):
        out = self.ok(*BAY, "--limit", 10)
        row = next(o for o in out["options"] if o["tee_time_id"] == "bay-006")
        self.assertEqual(row["fees_status"], "unknown")
        self.assertEqual(row["total_known_cents"], 12000)

    def test_input_validation(self):
        self.err("invalid_date", "play", "search", "--destination", "bay area",
                 "--from", "tomorrow", "--to", "2026-12-20")
        self.err("invalid_money", *BAY, "--budget-usd", "80; rm -rf /")
        self.err("invalid_date_range", "play", "search", "--destination", "bay area",
                 "--from", "2026-12-20", "--to", "2026-12-19")
        self.err("provider_unavailable", *BAY, "--provider", "golfnow")

    def test_unknown_destination_returns_nothing_not_an_invention(self):
        out = self.ok("play", "search", "--destination", "atlantis",
                      "--from", "2026-12-19", "--to", "2026-12-20")
        self.assertEqual(out["options"], [])
        self.assertIn("note", out)
