"""Closed 1h OB entry with closed 5m ATR permission. Original THOTH testing profile."""
from datetime import datetime
from zoneinfo import ZoneInfo
from math import isfinite
from . import crypto_ob_all50 as base
STRATEGY='crypto_ob_strength_1h_volatility5m'
NAME='OB Strength 1h · 5m Volatility Filter'
THRESHOLDS=dict(base.THRESHOLDS)
POLICY={**base.POLICY,'strategy':STRATEGY,'volatility_timeframe':'5','volatility_permission':['normal','high'],
        'entry_hour_block':True,'timezone':'America/New_York','weekly_hours':60,
        'initial_preset':dict(position_value=50,max_positions=10,stop_dollars=1,activation=2,drop=.1)}

def apply_preset(cfg):
    if cfg.strategy!=STRATEGY or cfg.ob_volatility_preset_applied:return cfg
    return type(cfg)(**{**cfg.model_dump(),'ob_volatility_preset_applied':True,'position_value':50,
        'max_positions':10,'stop_dollars':1,'coin_pnl_trailing_enabled':True,
        'coin_pnl_trailing_activation_dollars':2,'coin_pnl_trailing_drop_dollars':.1,
        'pnl_trailing_enabled':False,'coin_breakeven_enabled':False,'take_profit_enabled':False,
        'trailing_enabled':False,'ob_volatility_filter_enabled':True,'ob_volatility_schedule_enabled':True})

class StrengthState(base.StrengthState):
    def __init__(self,symbol,checkpoint=None,interval='60'):
        if checkpoint:
            if checkpoint.get('identity',{}).get('strategy')!=STRATEGY:raise ValueError('Volatility OB checkpoint identity mismatch')
            checkpoint={**checkpoint,'identity':{**checkpoint['identity'],'strategy':base.STRATEGY}}
        super().__init__(symbol,checkpoint,interval)
        self.identity['strategy']=STRATEGY
    def step(self,row):
        result=super().step(row)
        result['crypto_ob_strength']['strategy']=STRATEGY
        result['crypto_ob_strength']['basis']='closed1h formed OB; closed5m ATR permission; 60-hour New York entry schedule'
        if result.get('signal_diagnostic'):result['signal_diagnostic']['strategy']=STRATEGY
        return result

def schedule_block(now):
    d=datetime.fromtimestamp(now,ZoneInfo('America/New_York'));day=d.weekday();hour=d.hour
    allowed=day in (2,3) or (day in (0,1,4) and hour in (16,21)) or (day in (5,6) and hour in (4,8,23))
    return None if allowed else 'Outside the 60-hour New York OB volatility entry schedule'

def _context(context):
    d=(context or {}).get('crypto_ob_strength') or {}
    if d.get('strategy')!=STRATEGY:raise ValueError('Volatility OB strategy context required')
    return {**context,'crypto_ob_strength':{**d,'strategy':base.STRATEGY}}

def validate_entry(symbol,side,context,now,filter_enabled=True):
    result=base.validate_entry(symbol,side,_context(context),now)
    if filter_enabled:
        v=(context or {}).get('ob_volatility') or {};stamp=v.get('as_of');expected=int(now)//300*300
        if (v.get('symbol')!=symbol or v.get('timeframe')!='5' or v.get('status') not in ('normal','high')
            or not isinstance(stamp,(int,float)) or not isfinite(stamp) or stamp!=expected):
            raise ValueError('Latest CLOSED 5m Normal/High volatility permission required')
    return result

def validate_exit(symbol,side,context,now,filter_enabled=True):
    return base.validate_exit(symbol,side,_context(context),now)
