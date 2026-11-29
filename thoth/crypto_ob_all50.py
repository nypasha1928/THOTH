"""All50 research-strength CLOSED1h entries, no trend filter, relaxed close-only exits."""
from math import isfinite
from .crypto_ob_hours import THRESHOLDS as RESEARCH_THRESHOLDS
STRATEGY='crypto_ob_strength_1h_all50_closeonly'
NAME='Crypto OB · 1h Close · All 50 Strength · No SMA · 3% Lower Exit · $2 Preset'
LIST='crypto_ob_all50_candidates'
THRESHOLDS=dict(RESEARCH_THRESHOLDS)
# Exact floating-point ratio from the matched raw-width research simulator.
EXIT_THRESHOLDS={s:v*32/33 for s,v in THRESHOLDS.items()}
POLICY=dict(strategy=STRATEGY,timeframe='60',entry_thresholds=THRESHOLDS,exit_thresholds=EXIT_THRESHOLDS,
    exit_ratio='32/33',opposite_action='close_only',sma200=False,daily_confirmation=False,
    sma7_50=False,volume_filter=False,entry_hour_block=False,zero_minima='INJ/WLD allowed as in all50 research',
    initial_preset=dict(position_value=50,max_positions=10,stop_dollars=.5,activation=2,drop=.1))
OFF_FIELDS=('sma_enabled','sma_7_50_filter_enabled','sma_exit_enabled','sma_ob_exit_enabled')

def apply_preset(cfg):
    if cfg.strategy!=STRATEGY or cfg.crypto_ob_all50_preset_applied:return cfg
    return type(cfg)(**{**cfg.model_dump(),'crypto_ob_all50_preset_applied':True,'position_value':50,
        'max_positions':10,'stop_dollars':.5,'coin_pnl_trailing_enabled':True,
        'coin_pnl_trailing_activation_dollars':2,'coin_pnl_trailing_drop_dollars':.1,
        'pnl_trailing_enabled':False,'coin_breakeven_enabled':False,'take_profit_enabled':False,'trailing_enabled':False})

class StrengthState:
    def __init__(self,symbol,checkpoint=None,interval='60'):
        from .order_block import OrderBlockState
        if interval!='60':raise ValueError('All50 OB Strength requires CLOSED1h candles')
        if symbol not in THRESHOLDS:raise ValueError('No saved all50 OB strength for '+symbol)
        self.identity=dict(strategy=STRATEGY,symbol=symbol,interval=interval,entry_minimum=THRESHOLDS[symbol],exit_minimum=EXIT_THRESHOLDS[symbol])
        if checkpoint and checkpoint.get('identity')!=self.identity:raise ValueError('All50 OB checkpoint identity mismatch')
        self.symbol=symbol;self.machine=OrderBlockState((checkpoint or {}).get('native'),interval=interval,formation_filter=False,minimum_strength=0)
        self.count=self.machine.s['count'];self.last_time=self.machine.s['last_time']
    def checkpoint(self):return dict(identity=self.identity,native=self.machine.checkpoint())
    def step(self,row):
        if row['time']%3600 or (self.last_time is not None and row['time']!=self.last_time+3600):raise ValueError('Consecutive UTC-aligned CLOSED1h candles required')
        raw=self.machine.step(row);self.count=self.machine.s['count'];self.last_time=row['time']
        events=[e for e in raw['events'] if e in ('bullish_formed','bearish_formed')];formed=None
        if raw['ready'] and len(events)==1:
            side='Long' if events[0]=='bullish_formed' else 'Short';z=raw['zones']['demand' if side=='Long' else 'supply'][0]
            if z['high']>z['low']>0:formed=dict(side=side,block_high=z['high'],block_low=z['low'],block_width=z['high']-z['low'])
        def qualified(minimum):return {**formed,'minimum_strength':minimum} if formed and formed['block_width']>=minimum else None
        entry=qualified(THRESHOLDS[self.symbol]);exit=qualified(EXIT_THRESHOLDS[self.symbol]);signal=exit['side'] if exit else None
        d=dict(strategy=STRATEGY,symbol=self.symbol,timeframe='60',signal_bar=row['time'],closed_at=row['time']+3600,
            entry_minimum=THRESHOLDS[self.symbol],exit_minimum=EXIT_THRESHOLDS[self.symbol],exit_ratio='32/33',
            entry_formation=entry,exit_formation=exit,close=row['close'],sma200=None,basis='raw quote width; no SMA or entry-hour filter')
        return dict(time=row['time'],close=row['close'],levels={},sma=None,signal=signal,conflict=False,
            entry_sources=['ob:'+('bullish_formed' if signal=='Long' else 'bearish_formed')] if signal else [],crypto_ob_strength=d,
            signal_diagnostic={**d,'reason':'CLOSED1h All50 OB; entry and relaxed close-only exit checked separately'} if signal else None)

def _validate(symbol,side,context,now,kind):
    d=(context or {}).get('crypto_ob_strength') or {};expected=int(now)//3600*3600-3600
    if (symbol not in THRESHOLDS or side not in ('Long','Short') or d.get('strategy')!=STRATEGY or d.get('symbol')!=symbol
            or d.get('timeframe')!='60' or d.get('signal_bar')!=expected or d.get('closed_at')!=expected+3600
            or d.get('entry_minimum')!=THRESHOLDS[symbol] or d.get('exit_minimum')!=EXIT_THRESHOLDS[symbol] or d.get('exit_ratio')!='32/33'):
        raise ValueError('Latest CLOSED1h all50 OB context required')
    f=d.get(kind+'_formation') or {};minimum=(THRESHOLDS if kind=='entry' else EXIT_THRESHOLDS)[symbol]
    try:
        high=float(f['block_high']);low=float(f['block_low'])
        valid=f.get('side')==side and f.get('minimum_strength')==minimum and isfinite(high) and isfinite(low) and high>low>0 and high-low>=minimum
    except (KeyError,TypeError,ValueError):valid=False
    if not valid:raise ValueError('No matching '+kind+' OB at the configured per-coin strength')
    return d

def validate_entry(symbol,side,context,now):return _validate(symbol,side,context,now,'entry')
def validate_exit(symbol,side,context,now):return _validate(symbol,side,context,now,'exit')
