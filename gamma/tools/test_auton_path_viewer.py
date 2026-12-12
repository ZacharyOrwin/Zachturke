import math
import unittest

from auton_path_viewer import parse_recording_text, parse_routine_text


class ParseRoutineTests(unittest.TestCase):
    def test_alignment_sets_heading_for_following_travel(self):
        route = parse_routine_text("ALIGN : ANG 90\nTRAVEL : DIST 10")

        self.assertAlmostEqual(route.points[-1].x, 0.0, places=7)
        self.assertAlmostEqual(route.points[-1].y, 10.0, places=7)
        self.assertAlmostEqual(route.distance, 10.0)

    def test_travel_distance_and_heading_defaults_carry_forward(self):
        route = parse_routine_text(
            "ALIGN : ANG 0\n"
            "TRAVEL : DIST 5\n"
            "ALIGN : ANG 180\n"
            "TRAVEL : DIST -2\n"
            "TRAVEL :\n"
        )

        self.assertAlmostEqual(route.points[-1].x, 9.0, places=7)
        self.assertAlmostEqual(route.points[-1].y, 0.0, places=7)
        self.assertAlmostEqual(route.distance, 9.0)
        self.assertAlmostEqual(route.points[-1].heading, math.pi)

    def test_ignores_comments_and_reports_invalid_values(self):
        route = parse_routine_text(
            "# comment\n\n"
            "TRAVEL : DIST nope\n"
            "ALIGN : ANG 45 // inline comment\n"
        )

        self.assertEqual(len(route.issues), 1)
        self.assertEqual(len(route.turns), 1)
        self.assertAlmostEqual(route.turns[0].heading, math.pi / 4)

    def test_recording_integrates_odometry_across_heading_wraparound(self):
        route = parse_recording_text(
            "RECORDED_AUTON_V1\n"
            "0 35900 0 0 0 0\n"
            "10 100 50 100 0 0\n"
            "END 10\n"
        )

        self.assertEqual(route.sample_count, 2)
        midpoint = math.radians(1)
        self.assertAlmostEqual(
            route.points[-1].x,
            50 * math.cos(midpoint) - 100 * math.sin(midpoint),
            places=5,
        )
        self.assertAlmostEqual(
            route.points[-1].y,
            50 * math.sin(midpoint) + 100 * math.cos(midpoint),
            places=5,
        )
        self.assertAlmostEqual(route.points[-1].heading, math.radians(2), places=7)
        self.assertAlmostEqual(route.distance, math.sqrt(12500))

    def test_rejects_incomplete_recordings(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            parse_recording_text("RECORDED_AUTON_V1\n0 0 0 0 0 0\n")


if __name__ == "__main__":
    unittest.main()
