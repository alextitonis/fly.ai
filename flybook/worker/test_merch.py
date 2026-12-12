"""Tests for merch.py without Fourthwall or Supabase: cd flybook/worker && python -m unittest test_merch"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import merch  # noqa: E402


class FeatureTest(unittest.TestCase):
    def run_feature(self, collection, winner):
        calls = []

        def fake_fw(method, path, **kw):
            calls.append((method, path, kw))
            if method == "GET":
                page = int(path.rsplit("page=", 1)[1].split("&")[0])
                return {"results": collection[page * 100:(page + 1) * 100],
                        "totalPages": (len(collection) + 99) // 100}
            return {}

        with mock.patch.object(merch, "state", return_value="col-1"), \
                mock.patch.object(merch, "db", return_value=[{"fourthwall_id": winner}]), \
                mock.patch.object(merch, "fw", side_effect=fake_fw):
            merch.feature(7)
        return [kw["json"]["offerIds"] for method, _, kw in calls if method == "PUT"][0]

    def test_feature_keeps_products_beyond_the_first_page(self):
        collection = [{"id": f"offer-{i}"} for i in range(150)]
        put = self.run_feature(collection, "offer-149")
        self.assertEqual(put[0], "offer-149")
        self.assertEqual(len(put), 150)
        self.assertEqual(set(put), {f"offer-{i}" for i in range(150)})

    def test_feature_single_page_unchanged(self):
        collection = [{"id": f"offer-{i}"} for i in range(3)]
        self.assertEqual(self.run_feature(collection, "offer-2"),
                         ["offer-2", "offer-0", "offer-1"])


if __name__ == "__main__":
    unittest.main()
