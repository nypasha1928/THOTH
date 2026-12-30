import unittest
from unittest.mock import patch
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import test_crypto_ob_all50 as original_tests
from thoth import crypto_ob_all50 as original
from thoth import ob_strength_standalone as standalone
from thoth.models import Settings, TestnetSettings
from thoth.crypto_ob_strength import apply_exit_preset
from thoth.combined_ob_sma import STRATEGIES as COMBINED

class StandalonePolicyTests(unittest.TestCase):
    def test_exact_strength_rules_are_reused(self):
        self.assertIs(standalone.THRESHOLDS,original.THRESHOLDS)
        self.assertIs(standalone.validate_entry,original.validate_entry)
        self.assertIs(standalone.validate_exit,original.validate_exit)

    def test_standalone_defaults_and_dispatch(self):
        c=apply_exit_preset(Settings(
            strategy=standalone.STRATEGY,symbols=["ETHUSDT"]))
        self.assertNotIn(c.strategy,COMBINED)
        self.assertEqual(c.timeframe,"60")
        self.assertEqual((c.position_value,c.max_positions,c.stop_dollars),(50,10,1))
        self.assertFalse(c.combined_ob_entries_enabled)
        self.assertFalse(c.combined_sma_entries_enabled)
        self.assertFalse(c.ob_volatility_filter_enabled)
        self.assertFalse(c.ob_volatility_schedule_enabled)

    def test_saved_risk_edits_are_preserved(self):
        c=apply_exit_preset(Settings(
            strategy=standalone.STRATEGY,symbols=["ETHUSDT"]))
        values=c.model_dump()
        values.update(position_value=75,max_positions=8,stop_dollars=.75,
                      coin_pnl_trailing_activation_dollars=1.5,
                      coin_pnl_trailing_drop_dollars=.2)
        edited=apply_exit_preset(Settings(**values))
        for key in ("position_value","max_positions","stop_dollars",
                    "coin_pnl_trailing_activation_dollars",
                    "coin_pnl_trailing_drop_dollars"):
            self.assertEqual(getattr(edited,key),values[key])

class StandaloneExecutionTests(original_tests.ExecutionTests):
    def setUp(self):
        replacement=patch.object(original_tests,"STRATEGY",standalone.STRATEGY)
        replacement.start()
        self.addCleanup(replacement.stop)
        context_builder=original_tests.context
        def canonical_context(*args,**kwargs):
            with patch.object(original_tests,"STRATEGY",original.STRATEGY):
                return context_builder(*args,**kwargs)
        proof_patch=patch.object(original_tests,"context",canonical_context)
        proof_patch.start()
        self.addCleanup(proof_patch.stop)
        super().setUp()
        self.assertEqual(self.service.state["config"]["strategy"],standalone.STRATEGY)

    def test_alert_displays_close_time_and_keeps_candle_identity(self):
        from thoth.signal_alerts import read_alerts
        from json import loads
        opened = datetime(2026, 12, 21, 12, tzinfo=ZoneInfo("America/New_York")).timestamp()
        self.now[0] = opened + 3605
        for reason in ("detected", "updated"):
            self.service._signal_decision("ETHUSDT", reason, dict(time=opened, signal="Long"))
        alerts = read_alerts(self.service.path)["items"]
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["observed_at"], opened)
        self.assertEqual(alerts[0]["signal_time"], opened + 3600)
        with self.service.db() as db:
            persisted = [loads(row[0]) for row in db.execute("SELECT payload FROM signal_decisions")]
        self.assertEqual(len({row["alert_key"] for row in persisted}), 1)
        self.assertTrue(all("signal_time" not in row for row in persisted))

    def test_skipped_formation_displays_confirmation_time_without_direction(self):
        from thoth.signal_alerts import read_alerts
        opened = datetime(2026, 12, 30, 4, tzinfo=ZoneInfo("America/New_York")).timestamp()
        self.now[0] = opened + 3604
        self.service._signal_decision("ZECUSDT", "skipped: closed hourly OB diagnostic", {
            "time": opened, "signal": None, "entry_sources": ["ob:bearish_formed"],
            "signal_diagnostic": {
                "timeframe": "60", "signal_bar": opened, "closed_at": opened + 3600,
            },
        })
        item, = read_alerts(self.service.path)["items"]
        self.assertEqual(item["observed_at"], opened)
        self.assertEqual(item["signal_time"], opened + 3600)
        self.assertIsNone(item["signal"])

    def test_no_strategy_hour_restriction(self):
        c=TestnetSettings(**self.service.state["config"])
        start=datetime(2026,12,21,tzinfo=ZoneInfo("America/New_York"))
        for hour in range(168):
            self.now[0]=(start+timedelta(hours=hour)).timestamp()
            self.assertFalse(
                self.service._schedule_entry_reason(c,"ETHUSDT"),
                "Unexpected restriction at weekly hour "+str(hour))

    def test_opposite_weaker_formation_exits_during_pause_and_never_reverses(self):
        self.enter()
        self.service.apply_signals(self.cfg, {'ETHUSDT': dict(time=int(self.now[0]) // original_tests.D * original_tests.D - original_tests.D, signal=None, mark=100)})
        self.service.pause()
        self.now[0] += original_tests.D
        ctx = original_tests.context(self.now[0], 'Short', 7.3)
        self.service.apply_signals(self.cfg, {'ETHUSDT': dict(time=int(self.now[0]) // original_tests.D * original_tests.D - original_tests.D, signal='Short', mark=100, entry_context=ctx)})
        close = [o for o in self.exchange.orders.values() if o['reduceOnly']]
        self.assertEqual(len(close), 1)
        self.assertFalse(self.service.state['reversals'])
        self.exchange.fill(close[0]['orderLinkId'])
        self.now[0] += 5
        self.service.monitor()
        self.assertFalse(self.service.state['owned'])
        self.assertEqual(len(self.exchange.orders), 2)
        self.assertEqual(self.service.history()['items'][0]['crypto_ob_strength']['strategy'], original.STRATEGY)


class StandaloneHandoverTests(unittest.TestCase):
    def test_existing_strength_position_retains_management_on_switch(self):
        from copy import deepcopy
        from thoth.retained_management import RetainedView, signal_settings
        fixture=original_tests.ExecutionTests(
            "test_opposite_weaker_formation_exits_during_pause_and_never_reverses")
        fixture.setUp()
        try:
            fixture.enter()
            before=deepcopy(fixture.service.state["owned"]["ETHUSDT"])
            orders_before=len(fixture.exchange.orders)
            fixture.service.state["entries"]=False
            fixture.service.save()
            values=dict(fixture.service.state["config"])
            values.update(strategy=standalone.STRATEGY,
                          ob_standalone_preset_applied=True,
                          retain_open_positions=True)
            fixture.service.configure(TestnetSettings(**values))
            self.assertEqual(fixture.service.state["config"]["strategy"],
                             standalone.STRATEGY)
            after=fixture.service.state["owned"]["ETHUSDT"]
            for key in ("link","qty","side"):
                self.assertEqual(after[key],before[key])
            self.assertEqual(len(fixture.exchange.orders),orders_before)
            self.assertFalse(fixture.service.state["entries"])

            view=RetainedView(fixture.service,after["retained_group"])
            cfg=signal_settings(view.state["config"])
            self.assertEqual(cfg["strategy"],original.STRATEGY)
            stamp=int(fixture.now[0])//original_tests.D*original_tests.D-original_tests.D
            view.apply_signals(cfg,{
                "ETHUSDT":dict(time=stamp,signal=None,mark=100)
            })
            fixture.now[0]+=3600
            width=(original_tests.THRESHOLDS["ETHUSDT"]+
                   original_tests.EXIT_THRESHOLDS["ETHUSDT"])/2
            proof=original_tests.context(fixture.now[0],side="Short",width=width)
            stamp=int(fixture.now[0])//original_tests.D*original_tests.D-original_tests.D
            view.apply_signals(cfg,{
                "ETHUSDT":dict(time=stamp,signal="Short",mark=100,entry_context=proof)
            })
            closes=[o for o in fixture.exchange.orders.values() if o.get("reduceOnly")]
            self.assertTrue(closes,"Original opposite-signal exit must remain available")
            self.assertFalse(fixture.service.state["entries"])
        finally:
            fixture.tearDown()
            fixture.doCleanups()
