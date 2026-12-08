import unittest

from scorer import SmoothDriveScorer, TelemetrySample


class TestSmoothDriveScorer(unittest.TestCase):
    def _base_sample(self, **kwargs):
        defaults = dict(
            sdk_active=True,
            game_paused=False,
            engine_enabled=True,
            speed_mps=80.0 / 3.6,
            speed_limit_mps=80.0 / 3.6,
            acc_x_mps2=0.0,
            acc_y_mps2=0.0,
            acc_z_mps2=0.0,
            truck_damage=0.0,
            trailer_damage=0.0,
            truck_name="Scania S730",
            source_city="Berlin",
            destination_city="Milano",
            cargo="Electronics",
            odometer_km=1000.0,
            game_time=500,
        )
        defaults.update(kwargs)
        return TelemetrySample(**defaults)

    def test_clean_trip_at_84_kmh_stays_100_percent(self):
        scorer = SmoothDriveScorer()
        s = self._base_sample(speed_mps=0.0, odometer_km=1000.0)
        scorer.start_trip(s)

        odo = 1000.0
        for _ in range(120):
            odo += 84.0 / 3600.0
            scorer.step(self._base_sample(speed_mps=84.0 / 3.6, odometer_km=odo), dt=1.0)

        report = scorer.build_report()
        self.assertEqual(report["final_score"], 100.0)
        self.assertIsNone(report["worst_moment"])
        self.assertEqual(report["longest_clean_streak_seconds"], 120)
        self.assertEqual(len(report["events"]), 0)

    def test_speeding_above_85_triggers_after_5_seconds(self):
        scorer = SmoothDriveScorer()
        scorer.start_trip(self._base_sample(speed_mps=88.0 / 3.6, odometer_km=1000.0))

        odo = 1000.0
        for i in range(4):
            odo += 88.0 / 3600.0
            ev = scorer.step(self._base_sample(speed_mps=88.0 / 3.6, odometer_km=odo), dt=1.0)
            self.assertIsNone(ev, f"Should not trigger before 5s (at {i+1}s)")

        odo += 88.0 / 3600.0
        ev5 = scorer.step(self._base_sample(speed_mps=88.0 / 3.6, odometer_km=odo), dt=1.0)
        self.assertIsNotNone(ev5)
        self.assertEqual(ev5["type"], "speeding")

    def test_pause_prevents_false_load_save_impact(self):
        scorer = SmoothDriveScorer()
        scorer.start_trip(self._base_sample(speed_mps=80.0 / 3.6, odometer_km=1000.0))
        scorer.step(self._base_sample(speed_mps=80.0 / 3.6, odometer_km=1000.02), dt=1.0)

        scorer.set_manual_paused(True)
        ev = scorer.step(
            self._base_sample(speed_mps=0.0, acc_z_mps2=20.0, truck_damage=0.25, odometer_km=950.0),
            dt=1.0,
        )
        self.assertIsNone(ev)
        self.assertEqual(scorer.score, 100.0)

        loaded_save_sample = self._base_sample(speed_mps=65.0 / 3.6, truck_damage=0.02, odometer_km=950.0)
        scorer.set_manual_paused(False, loaded_save_sample)
        ev2 = scorer.step(
            self._base_sample(speed_mps=65.0 / 3.6, truck_damage=0.02, odometer_km=950.02),
            dt=1.0,
        )
        self.assertIsNone(ev2)
        self.assertEqual(scorer.score, 100.0)

    def test_sensitive_gforce_and_rewind(self):
        scorer = SmoothDriveScorer()
        scorer.start_trip(self._base_sample(speed_mps=80.0 / 3.6, odometer_km=1000.0))

        odo = 1000.0
        for _ in range(15):
            odo += 80.0 / 3600.0
            scorer.step(self._base_sample(speed_mps=80.0 / 3.6, odometer_km=odo), dt=1.0)

        # Sensitive lateral G (~0.20 G) is noted with gentle penalty
        ev1 = scorer.step(
            self._base_sample(speed_mps=75.0 / 3.6, acc_x_mps2=2.0, odometer_km=odo + 0.02),
            dt=1.0,
        )
        self.assertIsNotNone(ev1)
        self.assertEqual(ev1["type"], "sharp_cornering")
        self.assertLessEqual(ev1["deduction"], 0.4)

        # Sensitive braking G (~0.24 G) is noted with gentle penalty
        ev2 = scorer.step(
            self._base_sample(speed_mps=65.0 / 3.6, acc_z_mps2=2.4, odometer_km=odo + 0.03),
            dt=1.0,
        )
        self.assertIsNotNone(ev2)
        self.assertEqual(ev2["type"], "harsh_braking")
        self.assertGreater(scorer.score, 98.5)

        self.assertTrue(scorer.rewind(30.0))
        self.assertEqual(scorer.score, 100.0)
        self.assertEqual(len(scorer.events), 0)


if __name__ == "__main__":
    unittest.main()
