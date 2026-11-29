"""Unfiltered CLOSED4h second separate revisit of an original formed OB zone.

Original bounds are frozen independently of native chart overlap edits. Position
exits are protections only; this module produces entry opportunities, never exits.
"""
from copy import deepcopy
from math import isfinite

STRATEGY = 'ob_4h_second_rejection_close'
NAME = 'Order Block · 4h Close · Second Rejection · No Filters'
DURATION = 14400
OFF_FIELDS = ('sma_enabled','sma_7_50_filter_enabled','sma_exit_enabled',
              'sma_ob_exit_enabled','trailing_enabled','coin_breakeven_enabled','take_profit_enabled')
POLICY = dict(strategy=STRATEGY,version=1,timeframe='240',visit=2,
              zone_bounds='original formed boundaries frozen until far-edge wick break',
              separation='one later completed candle entirely outside the zone',
              confirmation='first touching candle of second visit closes beyond proximal edge',
              opposite_action='ignore',strength_filter=False,sma_filter=False,
              volume_filter=False,entry_only=True,exits='configured protections and account controls')

def apply_preset(cfg):
    if cfg.strategy!=STRATEGY or cfg.ob_second_rejection_preset_applied:return cfg
    return type(cfg)(**{**cfg.model_dump(),'ob_second_rejection_preset_applied':True,
        'position_value':50,'max_positions':10,'stop_dollars':.5,
        'coin_pnl_trailing_enabled':True,'coin_pnl_trailing_activation_dollars':2.5,
        'coin_pnl_trailing_drop_dollars':.1,'pnl_trailing_enabled':False,
        'coin_breakeven_enabled':False})

class RetestState:
    def __init__(self,symbol,checkpoint=None,interval='240',strategy=STRATEGY):
        from .rejection_profiles import OB_STRATEGIES
        if strategy not in OB_STRATEGIES:raise ValueError('Invalid OB rejection strategy')
        from .order_block import OrderBlockState
        if interval!='240':raise ValueError('Second OB rejection requires CLOSED4h candles')
        self.identity=dict(strategy=strategy,version=1,symbol=symbol,interval=interval)
        if checkpoint and checkpoint.get('identity')!=self.identity:
            raise ValueError('OB second-rejection checkpoint identity mismatch')
        self.symbol=symbol
        self.native=OrderBlockState((checkpoint or {}).get('native'),interval=interval,
                                    formation_filter=False,minimum_strength=0)
        self.zones=deepcopy((checkpoint or {}).get('zones',[]))
        self.serial=(checkpoint or {}).get('serial',0)
        self.count=self.native.s['count'];self.last_time=self.native.s['last_time']

    def checkpoint(self):
        return dict(identity=self.identity,native=self.native.checkpoint(),zones=deepcopy(self.zones),serial=self.serial)

    def step(self,row):
        # Native validation/clock check runs before any retest state mutation.
        from .indicator_stream import validate
        validate(row)
        if row['time']%DURATION or (self.last_time is not None and row['time']!=self.last_time+DURATION):
            raise ValueError('Consecutive UTC-aligned CLOSED4h candles required')
        if self.last_time is not None and row['time']<=self.last_time:
            raise ValueError('Order Block candle already processed')
        high,low,close=(float(row[k]) for k in ('high','low','close'))
        real=float(row['volume'])>0;candidates=[];keep=[]
        for z in self.zones:
            side=z['side'];zh=z['high'];zl=z['low']
            if real and (low<zl if side=='Long' else high>zh):continue
            overlap=low<=zh and high>=zl
            if real and z['armed'] and overlap:
                z['visits']+=1;z['armed']=False
                if z['visits']==1:z['first_visit']=deepcopy(row)
                if z['visits']==2 and (close>zh if side=='Long' else close<zl):
                    candidates.append(dict(strategy=self.identity['strategy'],version=1,symbol=self.symbol,timeframe='240',
                        side=side,signal_bar=row['time'],closed_at=row['time']+DURATION,
                        zone_id=z['id'],zone_formed_at=z['formed_at'],zone_pivot_time=z['pivot_time'],
                        zone_high=zh,zone_low=zl,visit=2,first_visit=deepcopy(z['first_visit']),
                        separation=deepcopy(z['separation']),rejection=deepcopy(row),filters='none'))
            clear=low>zh if side=='Long' else high<zl
            if real and clear and not z['armed']:
                z['armed']=True
                if z['visits']==1:z['separation']=deepcopy(row)
            keep.append(z)
        self.zones=keep
        native=self.native.step(row)
        self.count=self.native.s['count'];self.last_time=row['time']
        if native['ready']:
            for event,side,kind in [('bullish_formed','Long','demand'),('bearish_formed','Short','supply')]:
                if event not in native['events']:continue
                box=native['zones'][kind][0];zh=float(box['high']);zl=float(box['low'])
                if not zh>=zl>0:continue
                self.serial+=1
                self.zones.append(dict(id=f'{self.symbol}:240:{self.serial}',side=side,high=zh,low=zl,
                    formed_at=row['time']+DURATION,pivot_time=box['time'],visits=0,
                    armed=close>zh if side=='Long' else close<zl,first_visit=None,separation=None))
        sides={d['side'] for d in candidates};conflict=len(sides)>1
        selected=max(candidates,key=lambda d:(d['zone_formed_at'],d['zone_id'])) if len(sides)==1 else None
        signal=selected['side'] if selected else None
        source='ob:bullish_second_rejection' if signal=='Long' else 'ob:bearish_second_rejection'
        zones={kind:[dict(high=z['high'],low=z['low'],time=z['pivot_time'],formed_at=z['formed_at'],
                         zone_id=z['id'],visits=z['visits'],bounced=z['visits']>0)
                     for z in reversed(self.zones) if z['side']==side][:23]
               for kind,side in [('demand','Long'),('supply','Short')]}
        diagnostic=({**selected,'reason':'Second separate CLOSED4h OB rejection; entry only'} if selected else
                    dict(reason='Conflicting second OB rejection directions; skipped') if conflict else None)
        return dict(time=row['time'],close=close,levels={},sma=None,signal=signal,conflict=conflict,
            entry_sources=[source] if signal else [],ob_second_rejection=selected,
            signal_diagnostic=diagnostic,zones=zones,
            events=[dict(kind='bullish_second_rejection' if signal=='Long' else 'bearish_second_rejection',side=signal)] if signal else [])

def validate_entry(symbol,side,context,now,price=None,*,strategy=STRATEGY):
    d=(context or {}).get('ob_second_rejection') or {}
    expected=int(now)//DURATION*DURATION-DURATION
    if (d.get('strategy')!=strategy or d.get('version')!=1 or d.get('symbol')!=symbol
            or d.get('timeframe')!='240' or side not in ('Long','Short') or d.get('side')!=side
            or d.get('signal_bar')!=expected or d.get('closed_at')!=expected+DURATION
            or d.get('visit')!=2 or d.get('filters')!='none'):
        raise ValueError('Latest CLOSED4h second OB rejection context required')
    try:
        high=float(d['zone_high']);low=float(d['zone_low']);formed=d['zone_formed_at'];pivot=d['zone_pivot_time']
        first=d['first_visit'];separation=d['separation'];rejection=d['rejection']
        from .indicator_stream import validate
        for r in (first,separation,rejection):
            validate(r)
            if r['time']%DURATION or float(r['volume'])<=0:raise ValueError('Invalid retest candle')
        if not(isfinite(high) and isfinite(low) and high>=low>0
               and isinstance(formed,(int,float)) and isfinite(formed) and formed%DURATION==0
               and isinstance(pivot,(int,float)) and isfinite(pivot) and pivot<=formed-DURATION
               and formed<=first['time'] and first['time']+DURATION<=separation['time']
               and separation['time']+DURATION<=rejection['time'] and rejection['time']==expected
               and first['low']<=high and first['high']>=low
               and rejection['low']<=high and rejection['high']>=low):raise ValueError('Invalid visit sequence')
        if side=='Long':
            valid=first['low']>=low and separation['low']>high and rejection['low']>=low and rejection['close']>high
        else:
            valid=first['high']<=high and separation['high']<low and rejection['high']<=high and rejection['close']<low
        if not valid:raise ValueError('Invalid rejection/separation')
        if not isinstance(d['zone_id'],str) or not d['zone_id'].startswith(symbol+':240:'):
            raise ValueError('Invalid zone identity')
        if price is not None:
            quote=float(price)
            if not isfinite(quote) or quote<=0 or (quote<low if side=='Long' else quote>high):
                raise ValueError('Entry price beyond the Order Block far edge')
    except (KeyError,TypeError,ValueError,OverflowError) as exc:
        raise ValueError('Invalid second OB rejection evidence or entry price beyond the zone') from exc
    return d


def reference(rows,symbol,now):
    state=RetestState(symbol);out=[]
    for row in rows:
        if row['time']+DURATION>now:break
        out.append(state.step(row))
    return out
