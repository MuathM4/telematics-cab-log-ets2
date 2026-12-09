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
        scorer.start_trip(self._base_sample(speed_mps=0.0, odometer_km=1000.0))

        odo = 1000.0
        for _ in range(120):
            odo += 84.0 / 3600.0
            scorer.step(self._base_sample(speed_mps=84.0 / 3.6, odometer_km=odo), dt=1.0)

        report = scorer.build_report()
        self.assertEqual(report["final_score"], 100.0)
        self.assertIsNone(report["worst_moment"])
        self.assertEqual(report["longest_clean_streak_seconds"], 120)
        self.assertEqual(len(report["events"]), 0)

    def test_highway_speeding_above_85_triggers_after_5s_at_2_pct_per_sec(self):
        scorer = SmoothDriveScorer()
        scorer.start_trip(self._base_sample(speed_mps=88.0 / 3.6, odometer_km=1000.0))

        odo = 1000.0
        for _ in range(4):
            odo += 88.0 / 3600.0
            scorer.step(self._base_sample(speed_mps=88.0 / 3.6, odometer_km=odo), dt=1.0)
        self.assertEqual(scorer.score, 100.0)

        odo += 88.0 / 3600.0
        ev5 = scorer.step(self._base_sample(speed_mps=88.0 / 3.6, odometer_km=odo), dt=1.0)
        self.assertIsNotNone(ev5)
        self.assertEqual(ev5["type"], "speeding")
        self.assertEqual(scorer.score, 98.0)

        odo += 88.0 / 3600.0
        scorer.step(self._base_sample(speed_mps=88.0 / 3.6, odometer_km=odo), dt=1.0)
        self.assertEqual(scorer.score, 96.0)

    def test_lower_road_speeding_triggers_after_3s_with_plus_4_tolerance(self):
        scorer = SmoothDriveScorer()
        # 50 km/h zone -> 54 is OK, 56 triggers after 3 seconds
        scorer.start_trip(self._base_sample(speed_mps=54.0 / 3.6, speed_limit_mps=50.0 / 3.6, odometer_km=1000.0))

        odo = 1000.0
        for _ in range(10):
            odo += 54.0 / 3600.0
            scorer.step(
                self._base_sample(speed_mps=54.0 / 3.6, speed_limit_mps=50.0 / 3.6, odometer_km=odo),
                dt=1.0,
            )
        self.assertEqual(scorer.score, 100.0)

        for _ in range(2):
            odo += 56.0 / 3600.0
            scorer.step(
                self._base_sample(speed_mps=56.0 / 3.6, speed_limit_mps=50.0 / 3.6, odometer_km=odo),
                dt=1.0,
            )
        self.assertEqual(scorer.score, 100.0)

        odo += 56.0 / 3600.0
        ev3 = scorer.step(
            self._base_sample(speed_mps=56.0 / 3.6, speed_limit_mps=50.0 / 3.6, odometer_km=odo),
            dt=1.0,
        )
        self.assertIsNotNone(ev3)
        self.assertEqual(ev3["type"], "speeding")
        self.assertEqual(scorer.score, 98.0)

    def test_any_damage_deducts_15_percent_immediately(self):
        scorer = SmoothDriveScorer()
        scorer.start_trip(self._base_sample(speed_mps=50.0 / 3.6, odometer_km=1000.0))
        ev = scorer.step(
            self._base_sample(speed_mps=45.0 / 3.6, truck_damage=0.01, odometer_km=1000.01),
            dt=1.0,
        )
        self.assertIsNotNone(ev)
        self.assertEqual(ev["type"], "impact")
        self.assertEqual(scorer.score, 85.0)

    def test_sensitive_gforce_immediate_deduction_and_180s_recovery(self):
        scorer = SmoothDriveScorer()
        scorer.start_trip(self._base_sample(speed_mps=80.0 / 3.6, odometer_km=1000.0))

        odo = 1000.0
        for _ in range(15):
            odo += 80.0 / 3600.0
            scorer.step(self._base_sample(speed_mps=80.0 / 3.6, odometer_km=odo), dt=1.0)

        # Sensitive lateral G (~0.15 G) at constant speed deducts immediately without waiting
        ev1 = scorer.step(
            self._base_sample(speed_mps=80.0 / 3.6, acc_x_mps2=1.5, odometer_km=odo + 0.02),
            dt=1.0,
        )
        self.assertIsNotNone(ev1)
        self.assertEqual(ev1["type"], "sharp_cornering")
        dropped_score = scorer.score
        self.assertLess(dropped_score, 100.0)

        # Drive cleanly for 179s -> no recovery yet; at 180s+ -> recovers 0.1% per second
        for _ in range(179):
            odo += 80.0 / 3600.0
            scorer.step(self._base_sample(speed_mps=80.0 / 3.6, odometer_km=odo), dt=1.0)
        self.assertEqual(scorer.score, dropped_score)

        for _ in range(20):
            odo += 80.0 / 3600.0
            scorer.step(self._base_sample(speed_mps=80.0 / 3.6, odometer_km=odo), dt=1.0)
        self.assertEqual(scorer.score, 100.0)

    def test_pause_and_rewind(self):
        scorer = SmoothDriveScorer()
        scorer.start_trip(self._base_sample(speed_mps=80.0 / 3.6, odometer_km=1000.0))

        odo = 1000.0
        for _ in range(15):
            odo += 80.0 / 3600.0
            scorer.step(self._base_sample(speed_mps=80.0 / 3.6, odometer_km=odo), dt=1.0)

        scorer.set_manual_paused(True)
        ev_paused = scorer.step(
            self._base_sample(speed_mps=0.0, truck_damage=0.25, odometer_km=950.0),
            dt=1.0,
        )
        self.assertIsNone(ev_paused)
        self.assertEqual(scorer.score, 100.0)

        scorer.set_manual_paused(False, self._base_sample(speed_mps=65.0 / 3.6, truck_damage=0.02, odometer_km=950.0))
        scorer.step(self._base_sample(speed_mps=65.0 / 3.6, truck_damage=0.10, odometer_km=950.02), dt=1.0)
        self.assertEqual(scorer.score, 85.0)

        self.assertTrue(scorer.rewind(30.0))
        self.assertEqual(scorer.score, 100.0)
        self.assertEqual(len(scorer.events), 0)


if __name__ == "__main__":
    unittest.main()
