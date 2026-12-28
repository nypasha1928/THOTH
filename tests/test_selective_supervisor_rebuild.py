import unittest
from decimal import Decimal
import test_portfolio_trailing as legacy

class SelectiveSupervisorTests(unittest.TestCase):
    def setUp(self):
        self.fixture=legacy.PortfolioTrailingIntegration("runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)

    def prepare(self,scope):
        f=self.fixture
        values=f.cfg.model_dump()
        values.update(pnl_trailing_close_scope=scope,
                      pnl_trailing_min_gain_percent=50,
                      coin_pnl_trailing_enabled=False,
                      coin_breakeven_enabled=False,
                      take_profit_enabled=False,trailing_enabled=False)
        f.cfg=type(f.cfg)(**values)
        f.service.configure(f.cfg)
        f.enter()
        f.enter("ETHUSDT")
        f.signal(f.now[0]-60,None,"SOLUSDT")
        return f

    def close_orders(self):
        return [o for o in self.fixture.exchange.orders.values() if o["reduceOnly"]]

    def trigger(self,f,peak,drop):
        f.exchange.prices.update(BTCUSDT=peak,ETHUSDT=99)
        f.service.monitor()
        f.exchange.prices["BTCUSDT"]=drop
        f.service.monitor()

    def test_profitable_mode_closes_winner_and_keeps_loser(self):
        f=self.prepare("profitable")
        quantity=f.service.state["owned"]["BTCUSDT"]["qty"]
        loser_link=f.service.state["owned"]["ETHUSDT"]["link"]
        self.trigger(f,104,103.8)
        f.service.monitor()
        closes=self.close_orders()
        self.assertEqual({o["symbol"] for o in closes},{"BTCUSDT"})
        self.assertEqual(Decimal(closes[0]["qty"]),Decimal(quantity))
        self.assertTrue(f.service.snapshot()["closing"])
        f.fill_closes()
        self.assertNotIn("BTCUSDT",f.service.state["owned"])
        self.assertIn("ETHUSDT",f.service.state["owned"])
        self.assertFalse(f.service.snapshot()["closing"])
        self.assertTrue(f.service.state["entries"])
        record=next(r for r in f.service.journal.records() if r["link"]==loser_link)
        self.assertEqual(record["phase"],"protected")

    def test_exactly_fifty_percent_is_not_closed(self):
        f=self.prepare("gain_threshold")
        self.trigger(f,160,150)
        f.service.monitor()
        self.assertEqual(self.close_orders(),[])
        self.assertEqual(set(f.service.state["owned"]),{"BTCUSDT","ETHUSDT"})
        self.assertFalse(f.service.state["selective_basket"]["active"])

    def test_above_fifty_percent_closes_whole_position(self):
        f=self.prepare("gain_threshold")
        quantity=f.service.state["owned"]["BTCUSDT"]["qty"]
        self.trigger(f,160,151)
        f.service.monitor()
        closes=self.close_orders()
        self.assertEqual({o["symbol"] for o in closes},{"BTCUSDT"})
        self.assertEqual(Decimal(closes[0]["qty"]),Decimal(quantity))
        f.fill_closes()
        self.assertNotIn("BTCUSDT",f.service.state["owned"])
        self.assertIn("ETHUSDT",f.service.state["owned"])

    def test_restart_reuses_pending_close_identity(self):
        f=self.prepare("profitable")
        self.trigger(f,104,103.8)
        f.service.monitor()
        before={o["orderLinkId"] for o in self.close_orders()}
        self.assertEqual(len(before),1)
        f.service=f.create()
        self.assertFalse(f.service.state["entries"])
        f.activate_recovery()
        f.service.monitor()
        after={o["orderLinkId"] for o in self.close_orders()}
        self.assertEqual(after,before)
        f.fill_closes()
        self.assertIn("ETHUSDT",f.service.state["owned"])
        self.assertFalse(f.service.state["selective_basket"]["active"])

class MacdExecutionRebuildTests(unittest.TestCase):
    def test_macd_entry_and_keep_open_switch_to_ob(self):
        from thoth.models import Settings, TestnetSettings
        from thoth.crypto_ob_strength import apply_exit_preset
        from thoth import entry_profiles
        from thoth import macd_daily_open as macd
        from thoth.combined_ob_sma import OB72
        from test_rebuild_profile_integration import candles

        f=legacy.PortfolioTrailingIntegration("runTest")
        f.setUp()
        self.addCleanup(f.tearDown)
        f.cfg=apply_exit_preset(TestnetSettings(
            strategy=macd.STRATEGY,symbols=["BTCUSDT"],
            dedicated_account=True,daily_loss_pct=50))
        f.service.configure(f.cfg)
        data=candles(160)
        chosen=None
        for end in range(40,len(data)):
            now=data[end-1]["time"]+1800+7
            packet=macd.observation(f.cfg,"BTCUSDT",data[:end],now)
            if packet["entry_side"] and not macd.schedule_block(f.cfg,now):
                chosen=(now,packet)
                break
        self.assertIsNotNone(chosen)
        now,packet=chosen
        pure=Settings(**f.cfg.model_dump(exclude={"margin_mode","dedicated_account"})).model_dump()
        f.now[0]=packet["time"]-60
        f.service.activate("ENABLE TESTNET ORDERS")
        f.service.apply_signals(pure,{
            "BTCUSDT":dict(time=packet["time"]-120,mark=100,signal=None)})
        f.now[0]=now
        f.exchange.prices["BTCUSDT"]=packet["mark"]
        ordered=entry_profiles.ordered(f.cfg,{"BTCUSDT":packet},{},now)
        self.assertEqual(ordered["BTCUSDT"]["signal"],packet["entry_side"])
        f.service.apply_signals(pure,ordered)
        entries=[o for o in f.exchange.orders.values() if not o["reduceOnly"]]
        self.assertEqual(len(entries),1,repr({
            "status":f.service.state.get("status"),
            "reason":f.service.state.get("reason"),
            "events":f.service.state.get("events",[])[-4:]}))
        self.assertEqual(entries[0]["side"],"Buy" if packet["entry_side"]=="Long" else "Sell")
        f.exchange.fill(entries[0]["orderLinkId"])
        f.service.monitor()
        original=f.service.state["owned"]["BTCUSDT"]
        link=original["link"]
        setup=original["entry_profile"]["setup_id"]
        f.service.state["entries"]=False
        f.service.save()
        values=f.cfg.model_dump()
        values.update(strategy=OB72,timeframe="60",ob72_50_preset_applied=False,
                      retain_open_positions=True)
        changed=apply_exit_preset(TestnetSettings(**values))
        f.service.configure(changed)
        retained=f.service.state["owned"]["BTCUSDT"]
        self.assertEqual(retained["link"],link)
        self.assertEqual(retained["entry_profile"]["setup_id"],setup)
        self.assertEqual(f.service.state["config"]["strategy"],OB72)
        self.assertFalse(any(o["reduceOnly"] for o in f.exchange.orders.values()))
