import copy
import json
import unittest
from types import SimpleNamespace
from thoth import selective_basket as basket
from thoth.portfolio_trailing import new_state

def position(mark):
    return dict(side="Buy", size="1", avgPrice="100",
                markPrice=str(mark), positionIdx=0)

def config(mode="profitable"):
    return SimpleNamespace(
        pnl_trailing_close_scope=mode,
        pnl_trailing_min_gain_percent=50,
        pnl_trailing_fee_bps=5.5,
        pnl_trailing_slippage_bps=2)

class FakeRoot:
    def __init__(self, active):
        self.state = dict(
            owned={symbol: dict(link=symbol+"-entry", side="Buy",
                                qty="1", close_link=None, stop="protected")
                   for symbol in active},
            entries=True, pending_signals={}, reversals={},
            pnl_trailing=new_state())
        self.rows = []
        self.journal = SimpleNamespace(records=lambda: self.rows)
        self.submitted = []
        self.saved = []
        self.messages = []
        self.locks = []
    def clock(self):
        return 120
    def save(self):
        self.saved.append(copy.deepcopy(self.state))
    def event(self, message):
        self.messages.append(message)
    def _cancel_entries(self):
        pass
    def _lock(self, status, message):
        self.locks.append((status, message))
    def _close(self, symbol, position, reason):
        owner = self.state["owned"][symbol]
        if owner["close_link"] is None:
            owner["close_link"] = symbol+"-close"
            self.submitted.append((symbol, position["size"]))
            self.save()

class SelectiveBasketTests(unittest.TestCase):
    def test_only_winner_closes_and_loser_keeps_protection(self):
        active = dict(WIN=position(101), LOSS=position(99))
        root = FakeRoot(active)
        basket.start(root, active, config())
        self.assertEqual(set(root.state[basket.KEY]["targets"]), {"WIN"})
        self.assertTrue(basket.blocked(root.state, 120))
        basket.manage(root, active)
        self.assertEqual(root.submitted, [("WIN", "1")])
        self.assertEqual(root.state["owned"]["LOSS"]["stop"], "protected")
        del root.state["owned"]["WIN"]
        basket.manage(root, {"LOSS": active["LOSS"]})
        self.assertFalse(root.state[basket.KEY]["active"])
        self.assertTrue(root.state["entries"])
        self.assertTrue(basket.blocked(root.state, 179))
        self.assertFalse(basket.blocked(root.state, 180))

    def test_faded_profit_is_released_without_close(self):
        root = FakeRoot({"WIN": position(101)})
        basket.start(root, {"WIN": position(101)}, config())
        basket.manage(root, {"WIN": position(99)})
        self.assertEqual(root.submitted, [])
        self.assertIn("WIN", root.state["owned"])
        self.assertFalse(root.state[basket.KEY]["active"])

    def test_gain_threshold_is_strict_and_closes_whole_position(self):
        for mark, expected in ((149, False), (150, False), (151, True)):
            with self.subTest(mark=mark):
                active = {"COIN": position(mark)}
                root = FakeRoot(active)
                basket.start(root, active, config("gain_threshold"))
                basket.manage(root, active)
                self.assertEqual(bool(root.submitted), expected)
                if expected:
                    self.assertEqual(root.submitted, [("COIN", "1")])

    def test_saved_close_identity_survives_restart(self):
        active = {"WIN": position(101)}
        root = FakeRoot(active)
        basket.start(root, active, config())
        basket.manage(root, active)
        recovered = FakeRoot({})
        recovered.state = json.loads(json.dumps(root.state))
        basket.manage(recovered, active)
        self.assertEqual(recovered.submitted, [])
        self.assertEqual(recovered.state["owned"]["WIN"]["close_link"], "WIN-close")

    def test_changed_owner_locks_without_closing(self):
        active = {"WIN": position(101)}
        root = FakeRoot(active)
        basket.start(root, active, config())
        root.state["owned"]["WIN"]["link"] = "different-entry"
        basket.manage(root, active)
        self.assertTrue(root.locks)
        self.assertEqual(root.submitted, [])
        self.assertTrue(root.state[basket.KEY]["active"])

    def test_pending_entry_prevents_rearming(self):
        active = {"WIN": position(101)}
        root = FakeRoot(active)
        basket.start(root, active, config())
        basket.manage(root, active)
        root.rows = [dict(payload=dict(reduceOnly=False), phase="unknown")]
        root.state["owned"].clear()
        basket.manage(root, {})
        self.assertTrue(root.state[basket.KEY]["active"])
        root.rows[0]["phase"] = "cancelled"
        basket.manage(root, {})
        self.assertFalse(root.state[basket.KEY]["active"])

    def test_empty_selection_preserves_entry_permission_and_position(self):
        active = {"LOSS": position(99)}
        root = FakeRoot(active)
        basket.start(root, active, config())
        self.assertEqual(root.submitted, [])
        self.assertIn("LOSS", root.state["owned"])
        self.assertTrue(root.state["entries"])
        self.assertFalse(root.state[basket.KEY]["active"])
