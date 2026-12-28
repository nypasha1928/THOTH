"""Experimental multi-clock presets. Closed inputs, bounded structure state, explicit proofs."""
from copy import deepcopy
from math import isfinite
import hashlib,json
from .timeframes import interval_seconds
from .combined_ob_sma import DEFAULTS,schedule_block

SMA30='combined_sma_trend_30m'
SMA15='combined_sma_trend_15m'
SWEEP='combined_sweep_choch_30m'
STRATEGIES=(SMA30,SMA15,SWEEP)
NAMES={SMA30:'SMA cross + Trend Alignment · 30m preset · 60h default',SMA15:'SMA cross + Trend Alignment · 15m preset · 60h default',SWEEP:'Sweep → CHoCH → Retest · 30m preset · 60h default'}
CLOCKS={'5':('1','15'),'15':('3','60'),'30':('5','60'),'60':('15','240'),'240':('60','D')}
VERSION=1
PARAM_DEFAULTS=dict(fast=50,slow=200,trend=200,pivot_bars=3,sweep_bars=6,expiry_bars=8,schedule_enabled=True,trend_filter_enabled=True,sma_entry_mode='cross')

def apply_preset(cfg):
    if cfg.strategy == 'macd_daily_open_thursday':
        from . import macd_daily_open as _macd
        return _macd.apply_preset(cfg)
    if cfg.strategy not in STRATEGIES or cfg.entry_profile_preset_applied:return cfg
    return type(cfg)(**{**cfg.model_dump(),**DEFAULTS,'timeframe':'15' if cfg.strategy==SMA15 else '30',
                       'entry_profile':dict(PARAM_DEFAULTS),'entry_profile_preset_applied':True})

    if cfg.strategy == 'macd_daily_open_thursday':
        from . import macd_daily_open as _macd
        return _macd.parameters(cfg)
def parameters(cfg):return cfg.entry_profile.model_dump()
def identity(cfg):
    return dict(version=VERSION,strategy=cfg.strategy,timeframe=cfg.timeframe,parameters=parameters(cfg))
def setup_id(cfg,symbol,stamp,side):
    return hashlib.sha256(json.dumps([identity(cfg),symbol,stamp,side],sort_keys=True).encode()).hexdigest()

def closed_rows(rows,interval,now,minimum=1):
    duration=interval_seconds(interval);expected=int(now)//duration*duration-duration;out=[];previous=None
    for r in rows:
        t=r['time']
        if type(t) not in (int,float) or not isfinite(t) or t%duration:raise ValueError('Off-grid '+interval+' candle')
        if previous is not None and t!=previous+duration:raise ValueError('Nonconsecutive '+interval+' candles')
        previous=t
        for k in ('open','high','low','close'):
            if not isfinite(r[k]) or r[k]<=0:raise ValueError('Invalid candle price')
        if not r['low']<=min(r['open'],r['close'])<=max(r['open'],r['close'])<=r['high']:raise ValueError('Invalid candle range')
        if t+duration<=now:out.append(dict(r))
    if len(out)<minimum or out[-1]['time']!=expected:raise ValueError('Latest CLOSED'+interval+' history unavailable or warming up')
    return out

def compact(rows):return [dict(time=r['time'],close=r['close']) for r in rows]
def closes(proof,interval,now,minimum):
    rows=[dict(time=r['time'],open=r['close'],high=r['close'],low=r['close'],close=r['close']) for r in proof]
    return closed_rows(rows,interval,now,minimum)
def cross(rows,fast,slow):
    values=[r['close'] for r in rows[-slow-1:]]
    if len(values)<slow+1:raise ValueError('SMA history warming up')
    before=sum(values[-fast-1:-1])/fast-sum(values[:-1])/slow
    after=sum(values[-fast:])/fast-sum(values[-slow:])/slow
    return 'Long' if before<=0<after else 'Short' if before>=0>after else None

def alignment(rows,period,side):
    values=[r['close'] for r in rows[-period-1:]]
    if len(values)<period+1:return False
    current=sum(values[-period:])/period;previous=sum(values[:-1])/period
    direction=1 if side=='Long' else -1
    return direction*(values[-1]-current)>0 and direction*(current-previous)>0

def pullback_signal(rows,p,duration):
    """A closed cross arms a later SMA-fast retest; never enter on the cross bar."""
    latest=len(rows)-1
    for i in range(latest-1,max(p['slow']-1,latest-p['expiry_bars']-1),-1):
        side=cross(rows[:i+1],p['fast'],p['slow'])
        if not side:continue
        # Any later cross replaces the setup, including a cross on the current bar.
        if any(cross(rows[:j+1],p['fast'],p['slow']) for j in range(i+1,latest+1)):return None,None
        direction=1 if side=='Long' else -1
        for j in range(i+1,latest+1):
            bar=rows[j];level=sum(x['close'] for x in rows[j-p['fast']+1:j+1])/p['fast']
            hit=(bar['low']<=level<bar['close'] and bar['close']>bar['open']) if side=='Long' else (bar['high']>=level>bar['close'] and bar['close']<bar['open'])
            # First rejection consumes this setup even if trading was paused or filtered.
            if hit:return (side,rows[i]['time']+duration) if j==latest else (None,None)
            slow=sum(x['close'] for x in rows[j-p['slow']+1:j+1])/p['slow']
            if direction*(bar['close']-slow)<=0:return None,None
        return None,None
    return None,None


def sma_observation(cfg,symbol,source,higher,now,higher_error=None):
    if cfg.strategy == 'macd_daily_open_thursday':
        from . import macd_daily_open as _macd
        return _macd.observation(cfg,symbol,source,now)
    p=parameters(cfg);rows=closed_rows(source,cfg.timeframe,now,p['slow']+1);duration=interval_seconds(cfg.timeframe)
    raw_side=cross(rows,p['fast'],p['slow']);boundary=rows[-1]['time']+duration
    side,origin=pullback_signal(rows,p,duration) if p['sma_entry_mode']=='pullback' else (raw_side,boundary)
    proof=dict(identity=identity(cfg),symbol=symbol,closed_at=boundary,source=compact(rows[-p['slow']-1:]),higher=[])
    if p['sma_entry_mode']=='pullback':proof.update(retest_rows=rows[-p['slow']-p['expiry_bars']-1:],origin=origin)
    allowed=False
    try:
        h=closed_rows(higher,CLOCKS[cfg.timeframe][1],now,p['trend']+1)
        proof['higher']=compact(h[-p['trend']-1:]);allowed=bool(side and alignment(h,p['trend'],side))
    except (ValueError,TypeError,KeyError) as exc:higher_error=str(exc)
    if not p['trend_filter_enabled']:
        allowed=bool(side);higher_error=None
    proof.update(entry_side=side if allowed else None,exit_side=raw_side,setup_id=setup_id(cfg,symbol,origin,side))
    return dict(time=boundary,mark=source[-1]['close'],signal=None,entry_side=proof['entry_side'],exit_side=raw_side,
                entry_context={'entry_profile':proof},source_errors={'higher':higher_error} if higher_error else {})

class StructureState:
    """Native equivalent of the research3/3 pivot and sweep detector, with a bounded checkpoint."""
    def __init__(self,interval='30',pivot=3,sweeps=6,checkpoint=None):
        self.interval=interval;self.duration=interval_seconds(interval);self.pivot=pivot;self.sweeps=sweeps
        self.s=deepcopy(checkpoint) if checkpoint else dict(count=0,last_time=None,bars=[],highs=[],lows=[],trend=0,broken={},low_sweep=None,high_sweep=None)
    def checkpoint(self):return deepcopy(self.s)
    def step(self,row):
        s=self.s;t=row['time'];p=self.pivot
        if t%self.duration or (s['last_time'] is not None and t!=s['last_time']+self.duration):raise ValueError('Structure checkpoint gap or off-grid bar')
        j=s['count'];b=dict(row);b['j']=j
        prior_high=s['highs'][-1] if s['highs'] else None;prior_low=s['lows'][-1] if s['lows'] else None
        low_sweep=bool(prior_low and b['low']<prior_low['value']<b['close'])
        high_sweep=bool(prior_high and b['high']>prior_high['value']>b['close'])
        previous=s['bars'][-1]['close'] if s['bars'] else b['close']
        window=(s['bars']+[b])[-(2*p+1):]
        if len(window)==2*p+1:
            c=window[p];left=window[:p];right=window[p+1:]
            if all(c['high']>=r['high'] for r in left) and all(c['high']>r['high'] for r in right):s['highs']=(s['highs']+[dict(value=c['high'],center=c['j'],known_at=t+self.duration)])[-2:]
            if all(c['low']<=r['low'] for r in left) and all(c['low']<r['low'] for r in right):s['lows']=(s['lows']+[dict(value=c['low'],center=c['j'],known_at=t+self.duration)])[-2:]
        if s['trend']==0 and len(s['highs'])>=2 and len(s['lows'])>=2:
            h=s['highs'];l=s['lows']
            if h[-1]['value']>h[-2]['value'] and l[-1]['value']>l[-2]['value']:s['trend']=1
            elif h[-1]['value']<h[-2]['value'] and l[-1]['value']<l[-2]['value']:s['trend']=-1
        h=s['highs'][-1] if s['highs'] else None;l=s['lows'][-1] if s['lows'] else None
        up=bool(h and previous<=h['value']<b['close'] and s['broken'].get('H')!=h['center'])
        down=bool(l and previous>=l['value']>b['close'] and s['broken'].get('L')!=l['center']);event=None
        if s['trend']==-1 and up:
            event=dict(side='Long',level=h['value'],invalidation=l['value'] if l else None,source_j=j,sweep=s['low_sweep'] is not None and j-self.sweeps<=s['low_sweep']<j);s['trend']=1
        elif s['trend']==1 and down:
            event=dict(side='Short',level=l['value'],invalidation=h['value'] if h else None,source_j=j,sweep=s['high_sweep'] is not None and j-self.sweeps<=s['high_sweep']<j);s['trend']=-1
        if up:s['broken']['H']=h['center']
        if down:s['broken']['L']=l['center']
        if low_sweep:s['low_sweep']=j
        if high_sweep:s['high_sweep']=j
        s.update(count=j+1,last_time=t,bars=window[-2*p:])
        return event

def rejection(row,level,side):
    return row['low']<=level<row['close'] and row['close']>row['open'] if side=='Long' else row['high']>=level>row['close'] and row['close']<row['open']

def sweep_observation(cfg,symbol,source,lower,now,tracker=None):
    p=parameters(cfg);interval=cfg.timeframe;duration=interval_seconds(interval);confirm=CLOCKS[interval][0];small=interval_seconds(confirm)
    src=closed_rows(source,interval,now);low=closed_rows(lower,confirm,now)
    track=deepcopy(tracker) if tracker else dict(identity=identity(cfg),detector=None,last_lower=None,armed=None,latest_exit=None)
    if track['identity']!=identity(cfg):raise ValueError('Entry profile checkpoint identity mismatch')
    new_lower=[r for r in low if track['last_lower'] is None or r['time']+small>track['last_lower']]
    if track['last_lower'] is not None and new_lower and new_lower[0]['time']+small!=track['last_lower']+small:
        return sweep_source_only(cfg,symbol,source,now,track,'Confirmation checkpoint gap; entry setups discarded')
    machine=StructureState(interval,p['pivot_bars'],p['sweep_bars'],track['detector'])
    pending=[r for r in src if machine.s['last_time'] is None or r['time']>machine.s['last_time']];index=0;entry=None;proof=None
    for row in low:
        end=row['time']+small
        if track['last_lower'] is not None and end<=track['last_lower']:continue
        while index<len(pending) and pending[index]['time']+duration<=end:
            bar=pending[index];before=machine.checkpoint();event=machine.step(bar);index+=1
            track['latest_exit']=dict(before=before,row=bar,side=event['side'] if event else None,closed_at=bar['time']+duration)
            arm=track['armed']
            if arm:
                arm['followup'].append(bar)
                invalid=arm['invalidation'] is not None and (1 if arm['side']=='Long' else -1)*(bar['close']-arm['invalidation'])<0
                if invalid:track['armed']=None
            if event:
                track['armed']=None
                if event['sweep']:
                    track['armed']=dict(**event,before=before,row=bar,followup=[],closed_at=bar['time']+duration,
                                        expires=bar['time']+duration*(p['expiry_bars']+1))
        arm=track['armed']
        if arm and end>arm['expires']:track['armed']=None;arm=None
        if arm and end>arm['closed_at'] and rejection(row,arm['level'],arm['side']):
            if end==int(now)//small*small:
                entry=arm['side'];proof=dict(arm=deepcopy(arm),confirmation=row)
            track['armed']=None # Consume even if hours/capacity/freshness later block admission.
        track['last_lower']=end
    # A cached source must never silently outrun the available confirmation stream.
    if index<len(pending):raise ValueError('Confirmation stream does not cover latest source close')
    track['detector']=machine.checkpoint();latest=track['latest_exit'];boundary=int(now)//small*small
    evidence=dict(identity=identity(cfg),symbol=symbol,closed_at=boundary,entry_side=entry,exit_side=(latest or {}).get('side'),
                  exit_proof=latest,entry_proof=proof,setup_id=setup_id(cfg,symbol,proof['arm']['closed_at'],entry) if proof else None)
    return dict(time=boundary,mark=lower[-1]['close'],signal=None,entry_side=entry,exit_side=evidence['exit_side'],entry_context={'entry_profile':evidence},source_errors={}),track

def validate(cfg,symbol,side,context,now,*,exit=False):
    if cfg.strategy == 'macd_daily_open_thursday':
        from . import macd_daily_open as _macd
        return _macd.validate(cfg,symbol,side,context,now,exit=exit)
    d=(context or {}).get('entry_profile') or {};p=parameters(cfg);duration=interval_seconds(cfg.timeframe)
    if d.get('identity')!=identity(cfg) or d.get('symbol')!=symbol or side not in ('Long','Short'):raise ValueError('Entry profile evidence mismatch')
    if cfg.strategy in (SMA30,SMA15):
        rows=closes(d.get('source',[]),cfg.timeframe,now,p['slow']+1)
        if d.get('closed_at')!=rows[-1]['time']+duration:raise ValueError('SMA decision clock mismatch')
        origin=rows[-1]['time']+duration
        if not exit and p['sma_entry_mode']=='pullback':
            witness=closed_rows(d.get('retest_rows',[]),cfg.timeframe,now,p['slow']+2)
            calculated,origin=pullback_signal(witness,p,duration)
            if calculated!=side or d.get('origin')!=origin:raise ValueError('No matching completed SMA pullback rejection')
            if compact(witness[-p['slow']-1:])!=d.get('source'):raise ValueError('SMA retest/source evidence mismatch')
        elif cross(rows,p['fast'],p['slow'])!=side:raise ValueError('No matching completed SMA cross')
        if not exit:
            if p['trend_filter_enabled']:
                higher=closes(d.get('higher',[]),CLOCKS[cfg.timeframe][1],now,p['trend']+1)
                if not alignment(higher,p['trend'],side):raise ValueError('Higher timeframe direction/slope blocks entry')
            if d.get('setup_id')!=setup_id(cfg,symbol,origin,side):raise ValueError('SMA setup identity mismatch')
    else:
        witness=d.get('exit_proof') if exit else (d.get('entry_proof') or {}).get('arm')
        if not witness:raise ValueError('Sweep/CHoCH proof unavailable')
        machine=StructureState(cfg.timeframe,p['pivot_bars'],p['sweep_bars'],witness['before']);bar=witness['row']
        closed_rows([bar],cfg.timeframe,bar['time']+duration)
        event=machine.step(bar)
        if not event or event['side']!=side or (not exit and not event['sweep']):raise ValueError('No qualifying confirmed sweep/CHoCH')
        if exit:
            if bar['time']+duration!=int(now)//duration*duration:raise ValueError('CHoCH exit source expired')
        else:
            level=event['level'];invalid=event['invalidation'];origin=bar['time']+duration
            for following in witness['followup']:
                closed_rows([following],cfg.timeframe,following['time']+duration)
                new=machine.step(following)
                if new or (invalid is not None and (1 if side=='Long' else -1)*(following['close']-invalid)<0):raise ValueError('Sweep setup cancelled')
            if machine.s['last_time']+duration!=int(now)//duration*duration:raise ValueError('Sweep setup source history incomplete')
            small=interval_seconds(CLOCKS[cfg.timeframe][0]);row=(d['entry_proof'])['confirmation']
            closed_rows([row],CLOCKS[cfg.timeframe][0],now)
            closed_at=row['time']+small
            if d.get('closed_at')!=closed_at:raise ValueError('Retest decision clock mismatch')
            if not origin<closed_at<=origin+p['expiry_bars']*duration or not rejection(row,level,side):raise ValueError('Sweep retest missing or expired')
            if d.get('setup_id')!=setup_id(cfg,symbol,origin,side):raise ValueError('Sweep setup identity mismatch')
    if not exit and (not 0<=now-d.get('closed_at',-1)<=90):raise ValueError('Entry profile decision expired')
    return d

def ordered(cfg,observations,owned,now):
    result={};rank={s:i for i,s in enumerate(cfg.symbols)}
    for symbol,packet in sorted(observations.items(),key=lambda x:(x[0] not in owned,rank.get(x[0],len(rank)),x[0])):
        owner=owned.get(symbol);side=packet.get('exit_side') if owner else packet.get('entry_side')
        if not owner and (packet.get('block_entries') or (cfg.entry_profile.schedule_enabled and profile_schedule_block(cfg,now))):side=None
        if side:
            try:validate(cfg,symbol,side,packet.get('entry_context'),now,exit=bool(owner))
            except (ValueError,KeyError,TypeError):side=None
        result[symbol]={**packet,'signal':side}
    return result

def sweep_source_only(cfg,symbol,source,now,tracker=None,error='Retest feed unavailable'):
    """Retain raw CHoCH exits; discard entry setups across a confirmation outage."""
    p=parameters(cfg);duration=interval_seconds(cfg.timeframe);rows=closed_rows(source,cfg.timeframe,now)
    track=deepcopy(tracker) if tracker else dict(identity=identity(cfg),detector=None,last_lower=None,armed=None,latest_exit=None)
    if track['identity']!=identity(cfg):raise ValueError('Entry profile checkpoint identity mismatch')
    machine=StructureState(cfg.timeframe,p['pivot_bars'],p['sweep_bars'],track['detector'])
    for row in rows:
        if machine.s['last_time'] is not None and row['time']<=machine.s['last_time']:continue
        before=machine.checkpoint();event=machine.step(row)
        track['latest_exit']=dict(before=before,row=row,side=event['side'] if event else None,closed_at=row['time']+duration)
    small=interval_seconds(CLOCKS[cfg.timeframe][0]);boundary=int(now)//small*small
    track.update(detector=machine.checkpoint(),armed=None,last_lower=boundary)
    latest=track['latest_exit'];proof=dict(identity=identity(cfg),symbol=symbol,closed_at=boundary,entry_side=None,
        exit_side=(latest or {}).get('side'),exit_proof=latest,entry_proof=None,setup_id=None)
    return dict(time=boundary,mark=source[-1]['close'],signal=None,entry_side=None,exit_side=proof['exit_side'],
                entry_context={'entry_profile':proof},source_errors={'confirmation':error}),track

def reference(cfg,rows,interval,now):
    if cfg.strategy == 'macd_daily_open_thursday':
        from . import macd_daily_open as _macd
        return _macd.reference(cfg,rows,interval,now)
    """Display-only source arrows. HTF permission and retests are not invented on a single chart."""
    duration=interval_seconds(interval);closed=[r for r in rows if r['time']+duration<=now];out=[]
    p=parameters(cfg);machine=StructureState(interval,p['pivot_bars'],p['sweep_bars']) if cfg.strategy==SWEEP else None
    for i,row in enumerate(closed):
        side=None
        if interval==cfg.timeframe:
            if machine:
                event=machine.step(row);side=event['side'] if event else None
            elif i>=p['slow']:side=cross(closed[max(0,i-p['slow']):i+1],p['fast'],p['slow'])
        out.append(dict(time=row['time'],close=row['close'],levels={},sma=None,signal=side,conflict=False,
                        entry_sources=['entry_profile:source_reference'] if side else [],entry_profile_reference=True))
    return out

ALL_STRATEGIES = (*STRATEGIES, "macd_daily_open_thursday")
NAMES["macd_daily_open_thursday"] = "MACD 30m + Daily Open · Thursday"

def profile_schedule_block(cfg, now):
    if cfg.strategy == "macd_daily_open_thursday":
        from .macd_daily_open import schedule_block as macd_schedule
        return macd_schedule(cfg,now)
    return schedule_block(now)
