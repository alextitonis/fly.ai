"""Tests for merch.py order sync: cd flybook/worker && python -m unittest test_merch"""
from __future__ import annotations
import sys, types, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent))
for name in ("PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageFont", "memes"):
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules["PIL"].Image = sys.modules["PIL.Image"]
sys.modules["PIL"].ImageDraw = sys.modules["PIL.ImageDraw"]
sys.modules["PIL"].ImageFont = sys.modules["PIL.ImageFont"]
chain = types.ModuleType("chain"); chain.DECIMALS = 18
sys.modules.setdefault("chain", chain)
import merch

class CancelledClaim(unittest.TestCase):
    def test_cancelled_order_revokes_its_unclaimed_code(self):
        calls = []
        order = {"id": "ord-1", "status": "CANCELLED",
                 "createdAt": "2026-12-01T00:00:00Z", "updatedAt": "2026-12-02T00:00:00Z"}
        with mock.patch.object(merch, "products_map", return_value={"v1": {}}), \
             mock.patch.object(merch, "state", return_value="2026-12-01T00:00:00Z"), \
             mock.patch.object(merch, "set_state"), \
             mock.patch.object(merch, "fw", return_value={"results": [order], "totalPages": 1}), \
             mock.patch.object(merch, "sale_rows", return_value=[{"design_id": 7}]), \
             mock.patch.object(merch, "db", side_effect=lambda *a, **k: calls.append(a)):
            merch.sync_orders()
        deletes = [c for c in calls if c[0] == "DELETE"]
        self.assertEqual(len(deletes), 1)
        self.assertIn("merch_claims?order_id=eq.ord-1", deletes[0][1])
        self.assertIn("claimed_by=is.null", deletes[0][1])
        self.assertFalse([c for c in calls if c[0] == "POST" and "merch_claims" in c[1]])

if __name__ == "__main__":
    unittest.main()
