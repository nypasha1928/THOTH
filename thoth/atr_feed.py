"""Bounded asynchronous public-candle cache; risk monitoring never waits on candle IO."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import RLock
from .atr_trailing import measure
from .timeframes import interval_seconds

class ATRFeed:
    def __init__(self):
        self.lock=RLock();self.pool=None;self.cache=OrderedDict();self.pending={};self.closed=False
    def get(self,client,symbol,interval,period,clock):
        now=clock();boundary=int(now)//interval_seconds(interval)*interval_seconds(interval)
        key=(client,symbol,interval,period)
        with self.lock:
            # Drain every completed request, including positions closed before their next poll.
            for completed,future in list(self.pending.items()):
                if not future.done():continue
                try:item=dict(packet=future.result(),error=None,retry_after=0)
                except Exception as exc:item=dict(packet=None,error=str(exc)[:240],retry_after=now+15)
                self.pending.pop(completed);self.cache[completed]=item;self.cache.move_to_end(completed)
                while len(self.cache)>128:self.cache.popitem(last=False)
            item=self.cache.get(key,{})
            packet=item.get('packet')
            if packet and packet['as_of']==boundary:return packet,None
            if now<item.get('retry_after',0):return None,item['error']
            if not self.closed and key not in self.pending and len(self.pending)<4:
                if self.pool is None:self.pool=ThreadPoolExecutor(max_workers=2,thread_name_prefix='thoth-atr-candles')
                def fetch():return measure(client.candles(symbol,interval,limit=1000),interval,period,clock())
                self.pending[key]=self.pool.submit(fetch)
            return None,item.get('error') or 'ATR candles warming up'
    def close(self):
        with self.lock:
            self.closed=True
            if self.pool:self.pool.shutdown(wait=False,cancel_futures=True)
