"""Causal first CLOSED4h price rejection of finalized SMA50, matching research."""
from copy import deepcopy
from math import fsum,isfinite
from .rejection_profiles import SMA_FIRST as STRATEGY
DURATION=14400
POLICY=dict(strategy=STRATEGY,version=1,timeframe='240',visit=1,sma_period=50,
    sma_basis='50 completed 4h closes including deciding candle',
    approach='prior closing side unchanged; complete clear candle before return',
    cycle='reset on changed or equal closing side; consecutive touches one visit',
    confirmation='first touch closes back on approach side of SMA50',
    opposite_action='ignore',entry_only=True,sma7_50_filter=False,sma200_filter=False,
    volume_filter=False,exits='configured protections and account controls')

def _window(rows):return [[r['time'],float(r['close'])] for r in rows]
def _average(window):return fsum(float(r[1]) for r in window)/50

class SMA50State:
    def __init__(self,symbol,checkpoint=None,interval='240'):
        if interval!='240':raise ValueError('SMA50 first rejection requires CLOSED4h candles')
        self.identity=dict(strategy=STRATEGY,version=1,symbol=symbol,interval=interval)
        if checkpoint and checkpoint.get('identity')!=self.identity:raise ValueError('SMA50 rejection checkpoint identity mismatch')
        s=deepcopy(checkpoint or {});self.rows=s.get('rows',[]);self.count=s.get('count',0);self.last_time=s.get('last_time')
        self.mode=s.get('mode',0);self.armed=s.get('armed',False);self.visits=s.get('visits',0);self.clear=s.get('clear')
    def checkpoint(self):
        return deepcopy(dict(identity=self.identity,rows=self.rows,count=self.count,last_time=self.last_time,
            mode=self.mode,armed=self.armed,visits=self.visits,clear=self.clear))
    def step(self,row):
        from .indicator_stream import validate
        validate(row)
        if row['time']%DURATION or (self.last_time is not None and row['time']!=self.last_time+DURATION):
            raise ValueError('Consecutive UTC-aligned CLOSED4h candles required')
        self.rows.append(deepcopy(row));self.rows=self.rows[-51:];self.count+=1;self.last_time=row['time']
        sma=_average(_window(self.rows[-50:])) if len(self.rows)>=50 else None
        signal=None;evidence=None
        if sma is not None and row['volume']>0:
            side=1 if row['close']>sma else -1 if row['close']<sma else 0
            changed=side!=self.mode
            if changed:self.mode=side;self.armed=False;self.visits=0;self.clear=None
            clear=row['low']>sma if side==1 else row['high']<sma if side==-1 else False
            touched=row['low']<=sma<=row['high']
            if not changed and side and self.armed and touched:
                self.visits+=1;self.armed=False
                if self.visits==1 and len(self.rows)==51:
                    signal='Long' if side==1 else 'Short'
                    evidence=dict(strategy=STRATEGY,version=1,symbol=self.identity['symbol'],timeframe='240',
                        side=signal,visit=1,signal_bar=row['time'],closed_at=row['time']+DURATION,
                        sma50=sma,closes=_window(self.rows),clear=deepcopy(self.clear),rejection=deepcopy(row))
            if clear and not self.armed:
                self.armed=True;self.clear=dict(bar=deepcopy(row),closes=_window(self.rows[-50:]),sma50=sma)
        source='sma50:bullish_first_rejection' if signal=='Long' else 'sma50:bearish_first_rejection'
        return dict(time=row['time'],close=row['close'],levels={},sma=sma,signal=signal,conflict=False,
            entry_sources=[source] if signal else [],sma50_rejection=evidence,
            signal_diagnostic={**evidence,'reason':'First CLOSED4h SMA50 price rejection; entry only'} if evidence else None)

def _checked_window(window,length,end):
    if not isinstance(window,list) or len(window)!=length:raise ValueError('Missing completed SMA50 history')
    for i,item in enumerate(window):
        if len(item)!=2 or item[0]!=end-(length-1-i)*DURATION or not isfinite(float(item[1])) or float(item[1])<=0:
            raise ValueError('Invalid completed SMA50 history')
    return fsum(float(item[1]) for item in window)/50

def validate_entry(symbol,side,context,now,price=None):
    d=(context or {}).get('sma50_rejection') or {};expected=int(now)//DURATION*DURATION-DURATION
    if (d.get('strategy')!=STRATEGY or d.get('version')!=1 or d.get('symbol')!=symbol or d.get('timeframe')!='240'
            or side not in ('Long','Short') or d.get('side')!=side or d.get('visit')!=1
            or d.get('signal_bar')!=expected or d.get('closed_at')!=expected+DURATION):
        raise ValueError('Latest CLOSED4h first SMA50 rejection context required')
    try:
        from .indicator_stream import validate
        r=d['rejection'];clear=d['clear'];c=clear['bar'];validate(r);validate(c)
        if r['time']!=expected or r['volume']<=0 or c['volume']<=0 or c['time']%DURATION or c['time']+DURATION>expected:
            raise ValueError('Invalid clear/rejection chronology')
        window=d['closes'];_checked_window(window,51,expected)
        sma=_average(window[-50:]);prior=_average(window[:50]);clear_sma=_checked_window(clear['closes'],50,c['time'])
        if (float(window[-1][1])!=r['close'] or float(clear['closes'][-1][1])!=c['close']
                or not isfinite(float(d['sma50'])) or abs(float(d['sma50'])-sma)>max(1e-12,abs(sma)*1e-12)
                or not isfinite(float(clear['sma50'])) or abs(float(clear['sma50'])-clear_sma)>max(1e-12,abs(clear_sma)*1e-12)):
            raise ValueError('Invalid SMA50 proof')
        if not r['low']<=sma<=r['high']:raise ValueError('SMA50 not touched')
        valid=(r['close']>sma and float(window[-2][1])>prior and c['low']>clear_sma) if side=='Long' else (r['close']<sma and float(window[-2][1])<prior and c['high']<clear_sma)
        if not valid:raise ValueError('Not a same-side closed rejection')
        if price is not None and (not isfinite(float(price)) or float(price)<=0):raise ValueError('Invalid entry quote')
    except (KeyError,ValueError,TypeError,OverflowError,IndexError) as exc:
        raise ValueError('Invalid first SMA50 rejection evidence or quote') from exc
    return d
