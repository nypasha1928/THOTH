import math
import unittest
from decimal import Decimal
from datetime import datetime, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo
from thoth import macd_daily_open as macd

def cfg():
    return SimpleNamespace(
        strategy=macd.STRATEGY, timeframe="30",
        macd_fast=12, macd_slow=26, macd_signal=9,
        macd_daily_open_filter=True,
        entry_profile=SimpleNamespace(schedule_enabled=True))

def rows(count=200):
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

class MacdCoreTests(unittest.TestCase):
    def test_ema_matches_independent_decimal_calculation(self):
        c=cfg()
        state=macd.initial()
        fast=slow=signal=None
        previous_hist=None
        crosses=0
        for index,row in enumerate(rows()):
            price=Decimal(str(row["close"]))
            if index==0:
                fast=slow=price
                signal=Decimal(0)
            else:
                fast=(Decimal(2)*price+Decimal(11)*fast)/Decimal(13)
                slow=(Decimal(2)*price+Decimal(25)*slow)/Decimal(27)
                signal=(Decimal(2)*(fast-slow)+Decimal(8)*signal)/Decimal(10)
            histogram=fast-slow-signal
            expected=None
            if index>=34:
                if previous_hist<=0<histogram:expected="Long"
                elif previous_hist>=0>histogram:expected="Short"
            state,actual=macd.step(state,row["close"],c)
            self.assertAlmostEqual(state["histogram"],float(histogram),places=10)
            self.assertEqual(actual,expected)
            crosses+=actual is not None
            previous_hist=histogram
        self.assertGreater(crosses,0)

    def test_prefix_is_unchanged_by_future_candles(self):
        data=rows()
        full=list(macd.walk(cfg(),data))
        prefix=list(macd.walk(cfg(),data[:80]))
        self.assertEqual(prefix,full[:80])

    def test_daily_open_requires_current_day_and_strict_direction(self):
        c=cfg()
        day=rows(1)[0]["time"]
        opening=dict(time=day,open=100)
        self.assertIsNone(macd.permission(c,day,110,opening))
        self.assertEqual(macd.permission(c,day+1800,101,opening),"Long")
        self.assertEqual(macd.permission(c,day+1800,99,opening),"Short")
        self.assertIsNone(macd.permission(c,day+1800,100,opening))
        self.assertIsNone(macd.permission(c,day+1800,101,None))
        self.assertIsNone(macd.permission(c,day+86400+1800,101,opening))
        c.macd_daily_open_filter=False
        self.assertIs(macd.permission(c,day,100,None),True)

    def test_counter_filter_cross_still_produces_exit(self):
        c=cfg()
        data=rows(48)
        data[0].update(open=1000,high=1001)
        observations=list(macd.walk(c,data))
        blocked=[item for item in observations
                 if item[3]=="Long" and item[4] is None]
        self.assertTrue(blocked)

    def test_thursday_only_and_editable_schedule_switch(self):
        c=cfg()
        zone=ZoneInfo("America/New_York")
        for day in (23,24,25):
            for hour in range(24):
                stamp=datetime(2026,12,day,hour,tzinfo=zone).timestamp()
                self.assertEqual(macd.schedule_block(c,stamp) is None,day==24)
        c.entry_profile.schedule_enabled=False
        self.assertIsNone(macd.schedule_block(c,datetime(2026,12,25,tzinfo=zone).timestamp()))

    def test_gap_is_rejected(self):
        data=rows(50)
        del data[20]
        with self.assertRaises(ValueError):
            list(macd.walk(cfg(),data))

    def test_invalid_prices_and_periods_are_rejected(self):
        for price in (float("nan"),float("inf"),0,-1):
            with self.assertRaises(ValueError):
                macd.step(macd.initial(),price,cfg())
        c=cfg()
        c.macd_fast=30
        with self.assertRaises(ValueError):
            macd.step(macd.initial(),100,c)
