"""Independent, bounded public-market cache for display-only volatility.

No supervisor, settings, credentials, execution client or order API is imported.
"""
from collections import OrderedDict
from threading import Lock
import json
from math import isfinite
from time import time
from urllib.parse import urlencode
from urllib.request import urlopen

from .market import candles
from .volatility import event_windows, measure


def event_candles(symbol, release):
    params = urlencode(dict(category='linear', symbol=symbol, interval='5', limit=24,
                           start=(release - 3600) * 1000, end=(release + 3600) * 1000 - 1))
    with urlopen('https://api.bybit.com/v5/market/kline?' + params, timeout=12) as response:
        body = json.loads(response.read(4 * 1024 * 1024))
    if body.get('retCode') != 0:
        raise ValueError('Public event candles unavailable')
    rows = [dict(time=int(row[0]) // 1000, **{key: float(value) for key, value in
            zip(('open', 'high', 'low', 'close', 'volume'), row[1:6])})
            for row in reversed(body['result']['list'])]
    return rows


def validate(rows):
    for row in rows:
        if (row['time'] % 300 or not all(isfinite(row[k]) for k in ('time', 'open', 'high', 'low', 'close', 'volume'))
                or min(row[k] for k in ('open', 'high', 'low', 'close')) <= 0
                or row['volume'] < 0 or row['high'] < max(row['open'], row['close'])
                or row['low'] > min(row['open'], row['close'])):
            raise ValueError('Invalid public five-minute candle')
    if any(b['time'] <= a['time'] for a, b in zip(rows, rows[1:])):
        raise ValueError('Invalid public candle order')
    return rows


class VolatilityDisplay:
    def __init__(self, fetch=candles, fetch_event=event_candles, clock=time):
        self.fetch = fetch
        self.fetch_event = fetch_event
        self.clock = clock
        self.cache = OrderedDict()
        self.lock = Lock()

    def read(self, symbol, release=None):
        now = self.clock()
        key = symbol, release
        # Display requests share their own cache, never a trading checkpoint.
        with self.lock:
            cached = self.cache.get(key)
            if cached and now - cached[0] < 60:
                rows = cached[1]
                self.cache.move_to_end(key)
            else:
                rows = (self.fetch(symbol, '5') if release is None else
                        self.fetch_event(symbol, release) if now >= release - 3300 else [])
                rows = validate(rows)
                self.cache[key] = now, rows
                while len(self.cache) > 64:
                    self.cache.popitem(last=False)
        result = measure(rows, now) if release is None else {'windows': event_windows(rows, release, now)}
        return dict(result, symbol=symbol, timeframe='5', display_only=True, source='Bybit public')
