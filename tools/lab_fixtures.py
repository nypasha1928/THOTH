# Synthetic I/O adapted from THOTH-customer commit 057c223; no customer UI or strategy logic.
"""Deterministic synthetic quotes. No exchange observations or network access."""
import hashlib
import math
import time
from functools import lru_cache

INTERVALS = {'1':60,'5':300,'15':900,'30':1800,'60':3600,'240':14400,'D':86400}

@lru_cache(maxsize=1024)
def base(symbol):
    # Per-symbol scaling makes quote-unit strength thresholds meaningful.
    from thoth.crypto_ob_hours import THRESHOLDS
    if symbol in THRESHOLDS:
        return max(.01, float(THRESHOLDS[symbol]) * 14)
    return 50 + int(hashlib.sha256(symbol.encode()).hexdigest()[:6],16)%200

def price(symbol, stamp):
    phase=int(hashlib.sha256(symbol.encode()).hexdigest()[:4],16)/65535*6
    x=stamp/3600
    return base(symbol)*(1+.12*math.sin(x*.8+phase)+.04*math.sin(x*.31+phase)+.03*math.sin(x/200))

def rows(symbol, interval, count=1000, end=None):
    seconds=INTERVALS[interval]
    last=int(time.time() if end is None else min(end,time.time()))//seconds*seconds
    return [bar(symbol,t,seconds) for t in range(last-(count-1)*seconds,last+1,seconds)]

def bar(symbol,stamp,seconds):
    # Same underlying deterministic path across all timeframes. Minute extrema
    # are evaluated analytically on a bounded sample for long synthetic bars.
    finish=min(stamp+seconds,time.time())
    points=[price(symbol,stamp+(finish-stamp)*i/16) for i in range(17)]
    return dict(time=stamp,open=points[0],close=points[-1],high=max(points),low=min(points),
                volume=max(.001,(finish-stamp)/60)*(100+30*math.sin(stamp/600)**2))

def candles(symbol, interval):return rows(symbol,interval)

def quote(symbol,environment='live'):
    now=time.time()
    return dict(symbol=symbol,environment=environment,price=price(symbol,now),observed_at=now,
                server_time=now,exchange_clock_offset=0,data_source='synthetic')

def chart_history(symbol,interval,bars,environment):return rows(symbol,interval,bars)

def public_marks():
    from pathlib import Path
    import json
    catalogue=json.loads((Path(__file__).resolve().parents[1]/'watchlist.json').read_text())
    symbols=[r['symbol'] for r in catalogue] if isinstance(catalogue,list) else catalogue.get('symbols',[])
    return {s:price(s,time.time()) for s in symbols}

# Test-only fixture installation. Never used by the public Lab entry point.
def install():
    import io
    from thoth import lab_market,market,fed_calendar
    lab_market.rows=rows;lab_market.public_marks=public_marks
    def instrument(symbol):
        return dict(symbol=symbol,status='Trading',contractType='LinearPerpetual',settleCoin='USDT',
            lotSizeFilter=dict(qtyStep='.000001',minOrderQty='.000001',minNotionalValue='5',maxMktOrderQty='100000000'),
            priceFilter=dict(tickSize='.00000001'),leverageFilter=dict(minLeverage='1',maxLeverage='100',leverageStep='1'))
    lab_market.instrument=instrument
    market.candles=candles;market.quote=quote;market.chart_history=chart_history
    calendar='<h4>2026 FOMC Meetings</h4><div class="fomc-meeting__month">December</div><div class="fomc-meeting__date">8-9*</div><h4>2027 FOMC Meetings</h4><div class="fomc-meeting__month">January</div><div class="fomc-meeting__date">26-27</div>'
    statement='<h1>Federal Reserve issues FOMC statement</h1><p>maintain the target range for the federal funds rate at 3-1/2 to 3-3/4 percent.</p>'
    fed_calendar.urlopen=lambda req,**kw:io.BytesIO((calendar if req.full_url==fed_calendar.CALENDAR else statement).encode())
