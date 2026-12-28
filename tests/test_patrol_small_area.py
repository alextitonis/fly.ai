import importlib.util
import os
import unittest
from pathlib import Path

_here = Path(__file__).resolve().parent
_path = _here.parent / "drone/autonomy/patrol.py"
_spec = importlib.util.spec_from_file_location("patrol_under_test", _path)
patrol = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(patrol)
Lawnmower = patrol.Lawnmower


class SmallAreaTest(unittest.TestCase):
    def test_area_no_taller_than_half_swath_still_gets_a_centred_row(self):
        # run_sim's default swath is 5.85 m; a 2 m-tall area is <= swath/2,
        # so arange(lo + swath/2, hi, swath) is empty.
        route = Lawnmower(0.0, 0.0, 10.0, 2.0, swath=5.85, loop=False)
        self.assertTrue(route.points, "small area produced no waypoints at all")
        self.assertEqual({float(p[1]) for p in route.points}, {1.0})  # one centred row
        self.assertIsNotNone(route.goal())
        self.assertEqual(route.progress, 0.0)  # used to ZeroDivisionError (0 / 0 points)

    def test_exactly_half_swath_tall(self):
        route = Lawnmower(0.0, 0.0, 10.0, 4.0, swath=8.0, loop=False)
        self.assertEqual({float(p[1]) for p in route.points}, {2.0})

    def test_control_normal_area_rows_unchanged(self):
        route = Lawnmower(0.0, 0.0, 10.0, 24.0, swath=8.0, loop=False)
        self.assertEqual(sorted({float(p[1]) for p in route.points}), [4.0, 12.0, 20.0])
        self.assertEqual(route.progress, 0.0)


if __name__ == "__main__":
    unittest.main()
