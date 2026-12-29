import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from thoth.models import Settings
from thoth.crypto_ob_strength import apply_exit_preset
from thoth.combined_ob_sma import OB60, HYBRID, schedule_block

class CustomOBProfiles(unittest.TestCase):
    def config(self, strategy):
        return apply_exit_preset(Settings(
            strategy=strategy, symbols=["BTCUSDT","CAKEUSDT","ENAUSDT"]))

    def test_ob60_defaults(self):
        c=self.config(OB60)
        self.assertEqual((c.position_value,c.max_positions,c.stop_dollars),(50,10,1))
        self.assertTrue(c.combined_ob_entries_enabled)
        self.assertFalse(c.combined_sma_entries_enabled)
        self.assertFalse(c.ob_volatility_filter_enabled)
        self.assertEqual(c.coin_pnl_trailing_activation_dollars,2)
        self.assertEqual(c.coin_pnl_trailing_drop_dollars,.1)

    def test_edits_survive_repeated_preset(self):
        for strategy in (OB60,HYBRID):
            with self.subTest(strategy=strategy):
                values=self.config(strategy).model_dump()
                values.update(position_value=75,max_positions=8,stop_dollars=.75)
                c=apply_exit_preset(Settings(**values))
                self.assertEqual((c.position_value,c.max_positions,c.stop_dollars),(75,8,.75))

    def test_sma_cannot_leak_into_ob60(self):
        values=self.config(OB60).model_dump()
        values["combined_sma_entries_enabled"]=True
        self.assertFalse(apply_exit_preset(Settings(**values)).combined_sma_entries_enabled)

    def test_exact_weekly_hours_for_every_selected_coin(self):
        start=datetime(2026,12,21,tzinfo=ZoneInfo("America/New_York"))
        for strategy,expected in ((OB60,168),(HYBRID,72)):
            c=self.config(strategy)
            for symbol in c.symbols:
                with self.subTest(strategy=strategy,symbol=symbol):
                    hours=sum(schedule_block(
                        (start+timedelta(hours=h)).timestamp(),c,symbol
                    ) is None for h in range(168))
                    self.assertEqual(hours,expected)

    def test_legacy_exceptions_cannot_bypass_schedule(self):
        values=self.config(HYBRID).model_dump()
        values["hybrid72_all_week_symbols"]=["CAKEUSDT","ENAUSDT"]
        c=Settings(**values)
        outside=datetime(2026,12,21,tzinfo=ZoneInfo("America/New_York")).timestamp()
        for symbol in ("CAKEUSDT","ENAUSDT"):
            self.assertTrue(schedule_block(outside,c,symbol))
        self.assertEqual(apply_exit_preset(c).hybrid72_all_week_symbols,[])
