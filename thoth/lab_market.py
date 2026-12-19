"""Read-only original public feeds for locally simulated Lab execution.

No keys, signed requests, synthetic fallback, or external order submissions.
"""
import threading,time
from functools import lru_cache
from .bybit_testnet import TestnetClient
from .trailing_observation import public_marks as fetch_public_marks

_PUBLIC=TestnetClient(armed=False)
_PUBLIC.BASE='https://api.bybit.com'
_marks_lock=threading.Lock()
_marks=None
_marks_at=0.


@lru_cache(maxsize=256)
def _rows(symbol,interval,count,end,bucket):
    return tuple(_PUBLIC.candles(symbol,str(interval),limit=count,end=None if end is None else int(end*1000)))


def rows(symbol,interval,count=1000,end=None):
    if not 1<=count<=1000:raise ValueError('Public candle page must contain 1 to 1000 bars')
    return [dict(row) for row in _rows(symbol,str(interval),count,end,int(time.time()//5))]


@lru_cache(maxsize=256)
def _instrument(symbol,bucket):return _PUBLIC.instrument(symbol)


def instrument(symbol):return _instrument(symbol,int(time.time()//300))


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
