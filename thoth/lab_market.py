"""Read-only original public feeds for locally simulated Lab execution.

No keys, signed requests, synthetic fallback, or external order submissions.
"""
import threading,time
from .lab_cache import PublicCache
from .bybit_testnet import TestnetClient
from .trailing_observation import public_marks as fetch_public_marks

_PUBLIC=TestnetClient(armed=False)
_PUBLIC.BASE='https://api.bybit.com'
_marks_lock=threading.Lock()
_marks=None
_marks_at=0.


# Retain a single fresh value per request, bounded by total candle count.
# Time buckets must not become keys: that retained 256 generations of data.
_candles=PublicCache(max_entries=64,max_units=32000,ttl=5,weight=len)
_instruments=PublicCache(max_entries=128,max_units=128,ttl=300)


def rows(symbol,interval,count=1000,end=None):
    if not 1<=count<=1000:raise ValueError('Public candle page must contain 1 to 1000 bars')
    key=(symbol,str(interval),count,end)
    def load():
        return tuple(_PUBLIC.candles(symbol,str(interval),limit=count,end=None if end is None else int(end*1000)))
    return [dict(row) for row in _candles.get(key,load)]


def instrument(symbol):
    return dict(_instruments.get(symbol,lambda:_PUBLIC.instrument(symbol)))


def public_marks():
    global _marks,_marks_at
    with _marks_lock:
        now=time.monotonic()
        if _marks is None or now-_marks_at>=2:
            value=fetch_public_marks()  # Native public batch; rejects stale/invalid data.
            _marks=value;_marks_at=time.monotonic()
        return dict(_marks)


def price(symbol,stamp=None):
    marks=public_marks()
    if symbol not in marks:raise ValueError('Public mark unavailable for '+symbol)
    return marks[symbol]
