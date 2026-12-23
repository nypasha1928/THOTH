"""Optional per-position ATR Dynamic Action; completed candles, durable one-way price stop."""
from copy import deepcopy
from decimal import ROUND_UP,ROUND_DOWN
from math import isfinite
from .bybit_testnet import dec,grid
from .portfolio_trailing import new_state
from .timeframes import interval_seconds

FIELDS=('coin_pnl_trailing_action','coin_atr_timeframe','coin_atr_period','coin_atr_multiplier')

def measure(rows,interval,period,now):
    duration=interval_seconds(interval);closed=[]
    for r in rows:
        t=r['time']
        if not isinstance(t,(int,float)) or not isfinite(t):raise ValueError('Invalid ATR candle timestamp')
        if t+duration<=now:closed.append(r)
    if len(closed)<period+1:raise ValueError('ATR history warming up')
    if closed[-1]['time']!=int(now)//duration*duration-duration:raise ValueError('ATR closed candle is stale')
    previous=None;value=None;seed=[];bars=[]
    for r in closed:
        t=r['time'];h=dec(r['high']);l=dec(r['low']);c=dec(r['close']);o=dec(r['open'])
        if t%duration or (bars and t!=bars[-1][0]+duration):raise ValueError('ATR candles are off-grid, duplicated or gapped')
        if not all(v.is_finite() and v>0 for v in (o,h,l,c)) or not l<=min(o,c)<=max(o,c)<=h:raise ValueError('Invalid ATR OHLC')
        tr=max(h-l,abs(h-previous),abs(l-previous)) if previous is not None else h-l
        if value is None:
            seed.append(tr)
            if len(seed)==period:value=sum(seed)/period
        else:value=(value*(period-1)+tr)/period
        previous=c;bars.append((t,h,l))
    if value is None or not value.is_finite() or value<=0:raise ValueError('ATR requires non-flat completed candles')
    return dict(atr=str(value),as_of=closed[-1]['time']+duration,interval=interval,period=period,bars=tuple(bars))

def advance(state,config,position,opened_at,price_state,base_stop,tick,now,packet=None,error=None):
    result={**new_state(),**deepcopy(state)}
    if result['triggered']:return result,result.get('stop_price')
    mark=dec(position['markPrice']);qty=dec(position['size']);entry=dec(position['avgPrice']);current=dec(position['unrealisedPnl'])
    if not all(v.is_finite() for v in (mark,qty,entry,current)) or min(mark,qty,entry)<=0:raise ValueError('Invalid ATR position sample')
    long=position['side']=='Buy';direction=1 if long else -1
    start=result.setdefault('cycle_started_at',opened_at)
    extreme=dec(result.get('peak_price') or mark);extreme=max(extreme,mark) if long else min(extreme,mark)
    ready=bool(packet and packet.get('interval')==config['atr_timeframe'] and packet.get('period')==config['atr_period'] and packet['as_of']==int(now)//interval_seconds(config['atr_timeframe'])*interval_seconds(config['atr_timeframe']))
    if ready:
        for stamp,high,low in packet['bars']:
            if stamp>=start and stamp>result.get('last_bar',-1):extreme=max(extreme,dec(high)) if long else min(extreme,dec(low))
        result['last_bar']=packet['as_of']-interval_seconds(config['atr_timeframe'])
    peak=max(dec(result.get('peak') or 0),current,dec(direction)*(extreme-entry)*qty)
    result.update(current=str(current),peak=str(peak),peak_price=str(extreme),last_sample=now,status='ready' if ready else 'waiting_data',data_error=None if ready else (error or 'Waiting for latest completed ATR candles'))
    if current>=dec(config['activation']) and not result['active']:result.update(active=True,activated_at=now)
    if not result['active']:return result,None
    limits=[dec(base_stop)]
    for value in (price_state.get('stop'),price_state.get('pending_stop'),result.get('stop_price')):
        if value is not None:limits.append(dec(value))
    if ready:
        distance=dec(packet['atr'])*dec(config['atr_multiplier'])
        limits.append(grid(extreme-direction*distance,dec(tick),ROUND_UP if long else ROUND_DOWN))
        result.update(atr=packet['atr'],atr_as_of=packet['as_of'],distance_price=str(distance),distance_dollars=str(distance*qty),distance_pct=str(distance/extreme*100))
    target=max(limits) if long else min(limits)
    if not target.is_finite() or target<=0:raise ValueError('Invalid ATR stop target')
    previous=result.get('stop_price')
    if previous is not None and direction*(target-dec(previous))<0:raise ValueError('ATR cannot loosen a stop')
    result.update(stop_price=str(target),threshold=str(direction*(target-entry)*qty))
    if direction*(mark-target)<=0:result.update(triggered=True,triggered_at=now)
    return result,format(target,'f')
