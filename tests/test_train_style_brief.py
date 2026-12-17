from tests.base import ClubCase


class TrainStyleBriefTests(ClubCase):
    def test_practice_plan_uses_profile_and_course_and_fits_the_time(self):
        self.round_with_invites()                     # bay-004: tight fairways, fast greens
        out = self.ok("train", "plan", "--minutes", 40)
        self.assertEqual(out["total_minutes"], 40)
        self.assertIn("RECOMMENDATION", out["kind"])
        focuses = [b["focus"] for b in out["blocks"]]
        self.assertIn("driver", focuses)              # from course trait
        self.assertIn("putting", focuses)             # from profile focus areas
        self.assertIn("measured", out["profile_facts"])
        self.assertIn("self_reported", out["profile_facts"])
        self.assertTrue(any("course demand" in b["why"] for b in out["blocks"][1:]))

    def test_practice_plan_bounds_and_focus_validation(self):
        self.err("invalid_number", "train", "plan", "--minutes", 90)
        self.err("unknown_focus", "train", "plan", "--focus", "juggling")
        out = self.ok("train", "plan", "--minutes", 30, "--focus", "bunker")
        self.assertEqual(out["total_minutes"], 30)
        self.assertEqual(out["blocks"][1]["focus"], "bunker")

    def test_outfit_uses_inventory_and_labelled_fixture_weather(self):
        out = self.ok("style", "outfit", "--destination", "bay area", "--date", "2026-12-20")
        self.assertEqual(out["weather"]["data_status"], "fixture")
        self.assertIn("FIXTURE WEATHER", out["weather"]["label"])
        self.assertEqual(out["outfit"]["layer"], "packable wind vest")       # 16 mph wind
        self.assertIn("grey long-sleeve base layer", out["outfit"].values())  # 56F high
        self.assertTrue(any("rain" in g for g in out["inventory_gaps"]))      # no rain gear owned
        self.assertIn("nothing was purchased", out["kind"])

    def test_outfit_without_weather_says_so(self):
        out = self.ok("style", "outfit", "--destination", "bay area", "--date", "2027-01-05")
        self.assertFalse(out["weather"]["available"])
        self.assertIn("No weather data", out["notes"][0])

    def test_brief_consolidates_and_labels_everything(self):
        rid = self.round_with_invites()
        for p in ("alex", "blair", "casey", "devon"):
            self.as_(p, "club", "rsvp", "--round", rid, "--answer", "in")
        out = self.ok("brief")
        self.assertIn("UNCONFIRMED PLAN", out["summary"])
        self.assertEqual(len(out["rsvp"]["confirmed"]), 4)
        self.assertEqual(len(out["rsvp"]["waitlist"]), 1)
        self.assertEqual(out["approval"]["status"], "not_requested")
        self.assertEqual(out["costs"]["group_total_known_display"], "$288.00")
        self.assertEqual(out["weather"]["data_status"], "fixture")
        self.assertTrue(out["practice"]["blocks"] and out["outfit"] and out["packing_list"])
        self.assertTrue(any("FIXTURE" in label for label in out["labels"]))
        self.assertIsNone(out["trip"])

    def test_brief_with_no_round_is_honest(self):
        out = self.ok("brief")
        self.assertIsNone(out["round"])
        self.assertEqual(out["summary"], "No round is planned yet.")
