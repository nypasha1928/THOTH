import copy
import math
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo
from thoth.models import Settings
from thoth.crypto_ob_all50 import THRESHOLDS
from thoth.crypto_ob_strength import apply_exit_preset
from thoth import entry_profiles
from thoth import macd_daily_open as macd
from thoth.combined_ob_sma import OB72, schedule_block
from thoth.testnet import TestnetSupervisor

def settings(strategy):
    return apply_exit_preset(Settings(strategy=strategy,symbols=sorted(THRESHOLDS)))

def candles(count=160):
    start=int(datetime(2026,12,24,tzinfo=timezone.utc).timestamp())
    out=[]
    previous=100.
    for i in range(count):
        close=100+10*math.sin(i/6)+.02*i
        out.append(dict(time=start+i*1800,open=previous,
                        high=max(previous,close)+.1,low=min(previous,close)-.1,
                        close=close,volume=100.))
        previous=close
    return out

class RebuildProfileTests(unittest.TestCase):
    def test_macd_defaults(self):
        c=settings(macd.STRATEGY)
        self.assertEqual((c.timeframe,c.position_value,c.max_positions),("30",50,10))
        self.assertEqual((c.macd_fast,c.macd_slow,c.macd_signal),(12,26,9))
        self.assertTrue(c.macd_daily_open_filter)
        self.assertTrue(c.entry_profile.schedule_enabled)
        self.assertEqual(c.stop_dollars,.5)
        self.assertEqual(c.coin_pnl_trailing_activation_dollars,2)
        self.assertEqual(c.coin_pnl_trailing_drop_dollars,.1)
        self.assertFalse(c.pnl_trailing_enabled)

    def test_macd_edits_survive_preset(self):
        values=settings(macd.STRATEGY).model_dump()
        changes=dict(macd_fast=8,macd_slow=21,macd_signal=5,
                     macd_daily_open_filter=False,position_value=75,
                     max_positions=20,stop_dollars=.75,
                     coin_pnl_trailing_activation_dollars=1.5,
                     coin_pnl_trailing_drop_dollars=.25)
        values.update(changes)
        c=apply_exit_preset(Settings(**values))
        for key,value in changes.items():
            self.assertEqual(getattr(c,key),value,key)

    def test_invalid_macd_periods_rejected(self):
        with self.assertRaises(ValueError):
            Settings(strategy=macd.STRATEGY,macd_fast=30,macd_slow=20)

    def test_macd_proof_and_forming_candle_exclusion(self):
        c=settings(macd.STRATEGY)
        data=candles()
        found=False
        for end in range(40,len(data)):
            now=data[end-1]["time"]+1800+7
            packet=macd.observation(c,"BTCUSDT",data[:end],now)
            if not packet["entry_side"]:
                continue
            context=packet["entry_context"]
            entry_profiles.validate(c,"BTCUSDT",packet["entry_side"],context,now)
            forming=dict(data[end],open=data[end-1]["close"],close=50000,
                         high=50001,low=.1)
            current=macd.observation(c,"BTCUSDT",data[:end]+[forming],now)
            self.assertEqual(current["entry_context"],context)
            with self.assertRaises(ValueError):
                entry_profiles.validate(c,"BTCUSDT",packet["entry_side"],context,now+1800)
            altered=copy.deepcopy(context)
            altered["entry_profile"]["setup_id"]="changed"
            with self.assertRaises(ValueError):
                entry_profiles.validate(c,"BTCUSDT",packet["entry_side"],altered,now)
            found=True
            break
        self.assertTrue(found,"No synthetic MACD entry generated")

    def test_daily_filter_does_not_block_opposite_exit(self):
        c=settings(macd.STRATEGY)
        data=candles(48)
        data[0].update(open=1000,high=1001)
        found=False
        for end in range(c.macd_slow+c.macd_signal,len(data)+1):
            now=data[end-1]["time"]+1800+7
            packet=macd.observation(c,"BTCUSDT",data[:end],now)
            if packet["exit_side"]=="Long" and packet["entry_side"] is None:
                entry_profiles.validate(c,"BTCUSDT","Long",packet["entry_context"],now,exit=True)
                with self.assertRaises(ValueError):
                    entry_profiles.validate(c,"BTCUSDT","Long",packet["entry_context"],now)
                found=True
                break
        self.assertTrue(found,"No synthetic counter-filter exit generated")

    def test_account_gate_and_status_are_thursday_only(self):
        c=settings(macd.STRATEGY)
        zone=ZoneInfo("America/New_York")
        for day in (23,24,25):
            now=datetime(2026,12,day,12,tzinfo=zone).timestamp()
            root=SimpleNamespace(clock=lambda:now,state={},environment="live",enabled=False)
            reason=TestnetSupervisor._schedule_entry_reason(root,c)
            self.assertEqual(not reason,day==24)
            status=TestnetSupervisor._schedule_status(root,dict(config=c.model_dump()))
            self.assertTrue(status["macd_thursday"])
            self.assertEqual(status["hours_per_week"],24)

    def test_ob72_defaults_and_schedule(self):
        c=settings(OB72)
        self.assertEqual((c.position_value,c.max_positions,c.stop_dollars),(100,50,.5))
        self.assertEqual(len(c.symbols),50)
        self.assertEqual(c.coin_pnl_trailing_activation_dollars,2)
        self.assertEqual(c.coin_pnl_trailing_drop_dollars,.1)
        self.assertFalse(c.combined_sma_entries_enabled)
        self.assertEqual(c.hybrid72_all_week_symbols,[])
        for month,day in ((10,19),(12,21)):
            start=datetime(2026,month,day,tzinfo=ZoneInfo("America/New_York"))
            counts=[sum(schedule_block((start+timedelta(days=d,hours=h)).timestamp(),c,"CAKEUSDT") is None
                        for h in range(24)) for d in range(7)]
            self.assertEqual(counts,[2,8,24,24,8,3,3])

    def test_ob72_risk_edits_survive_preset(self):
        values=settings(OB72).model_dump()
        changes=dict(position_value=75,max_positions=10,stop_dollars=.75,
                     coin_pnl_trailing_activation_dollars=1.5,
                     coin_pnl_trailing_drop_dollars=.3,
                     pnl_trailing_enabled=True,
                     pnl_trailing_close_scope="gain_threshold",
                     pnl_trailing_min_gain_percent=75)
        values.update(changes)
        c=apply_exit_preset(Settings(**values))
        for key,value in changes.items():
            self.assertEqual(getattr(c,key),value,key)

    def test_ob72_cannot_inherit_sma_or_all_week_exceptions(self):
        values=settings(OB72).model_dump()
        values.update(combined_ob_entries_enabled=False,
                      combined_sma_entries_enabled=True,
                      hybrid72_all_week_symbols=["CAKEUSDT"],
                      position_value=75,max_positions=20,stop_dollars=.75)
        checked=apply_exit_preset(Settings(**values))
        self.assertTrue(checked.combined_ob_entries_enabled)
        self.assertFalse(checked.combined_sma_entries_enabled)
        self.assertEqual(checked.hybrid72_all_week_symbols,[])
        self.assertEqual((checked.position_value,checked.max_positions,checked.stop_dollars),
                         (75,20,.75))
