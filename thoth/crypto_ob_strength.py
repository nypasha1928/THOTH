"""Fixed research-candidate crypto universe; closed formations only, raw quote widths."""
from .rejection_profiles import STRATEGIES as REJECTION_STRATEGIES
STRATEGY='crypto_ob_strength_1h_close'
LIST='crypto_ob_candidates'
STOP_DOLLARS=.5
TRAILING_ACTIVATION_DOLLARS=5
TRAILING_DROP_DOLLARS=.1
NAME='Crypto Order Block · 1h Close · Per-coin Strength · $0.50 Stop'
THRESHOLDS={'LDOUSDT':.005,'UNIUSDT':.1,'WIFUSDT':.0019,'LINKUSDT':.107,
    'JASMYUSDT':.000052,'GRTUSDT':.00033,'JUPUSDT':.0045,'GALAUSDT':.000021,
    'ETHUSDT':7.45,'SEIUSDT':.00081,
    'BNBUSDT':2.58,'AVAXUSDT':.07,'OPUSDT':.00235,'POLUSDT':.00087,'ENAUSDT':.004}
DISABLED_EXITS=('sma_exit_enabled','sma_ob_exit_enabled','trailing_enabled',
    'coin_breakeven_enabled','take_profit_enabled')

class StrengthState:
    def __init__(self,symbol,checkpoint=None,interval='60'):
        from .order_block import OrderBlockState
        from .timeframes import interval_seconds
        self.symbol=symbol;self.interval=interval;self.duration=interval_seconds(interval)
        self.minimum=THRESHOLDS.get(symbol)
        if checkpoint and (checkpoint.get('symbol')!=symbol or checkpoint.get('interval')!=interval
                or checkpoint.get('minimum')!=self.minimum):raise ValueError('Crypto strength checkpoint identity mismatch')
        self.machine=OrderBlockState((checkpoint or {}).get('ob'),interval=interval,
            formation_filter=False,minimum_strength=self.minimum or 0)
        self.count=self.machine.s['count'];self.last_time=self.machine.s['last_time']
    def checkpoint(self):
        return dict(symbol=self.symbol,interval=self.interval,minimum=self.minimum,ob=self.machine.checkpoint())
    def step(self,row):
        result=self.machine.step(row);self.count=self.machine.s['count'];self.last_time=row['time']
        events=[e for e in result['events'] if e in ('bullish_formed','bearish_formed')]
        sides={'Long' if e=='bullish_formed' else 'Short' for e in events}
        signal=next(iter(sides)) if len(sides)==1 and result['ready'] and self.minimum is not None and self.interval=='60' else None
        diagnostic=None
        if signal:
            zone=result['zones']['demand' if signal=='Long' else 'supply'][0]
            diagnostic=dict(reason='closed Order Block formation passed per-coin raw strength',
                symbol=self.symbol,timeframe=self.interval,signal_bar=row['time'],closed_at=row['time']+self.duration,
                side=signal,minimum_strength=self.minimum,block_high=zone['high'],block_low=zone['low'],
                block_width=abs(zone['high']-zone['low']),basis='raw quote-price width; not ATR or volume')
        return dict(time=row['time'],close=row['close'],levels={},sma=None,signal=signal,
            conflict=len(sides)>1,entry_sources=['ob:'+e for e in events] if signal else [],
            signal_diagnostic=diagnostic,crypto_ob_strength=diagnostic)

def validate_entry(symbol,side,context,now):
    """Reject injected/expired/incorrect-symbol contexts before any exchange order."""
    from math import isfinite
    details=(context or {}).get('crypto_ob_strength') or {}
    expected=int(now)//3600*3600-3600
    if symbol not in THRESHOLDS:raise ValueError('Symbol is outside Crypto OB Strength candidates')
    if (details.get('symbol')!=symbol or details.get('timeframe')!='60'
            or details.get('signal_bar')!=expected or details.get('closed_at')!=expected+3600
            or details.get('side')!=side or details.get('minimum_strength')!=THRESHOLDS[symbol]):
        raise ValueError('Latest CLOSED 1h per-coin strength context required')
    try:width=abs(float(details['block_high'])-float(details['block_low']))
    except (KeyError,TypeError,ValueError):raise ValueError('Recorded Order Block boundaries required') from None
    if not isfinite(width) or width<THRESHOLDS[symbol]:raise ValueError('Order Block below per-coin strength')
    return details


def apply_exit_preset(cfg):
    """Apply the agreed profit protection on explicit first settings save only.

    Once saved, trailing controls remain editable and later saves preserve them.
    Existing owner stops are not rewritten and no entry permission is changed.
    """
    from .ob_strength_standalone import STRATEGY as OB_STANDALONE, apply_preset as standalone_preset
    if cfg.strategy == OB_STANDALONE:
        return standalone_preset(cfg)
    from .entry_profiles import ALL_STRATEGIES as ENTRY_PROFILES,apply_preset as entry_preset
    if cfg.strategy in ENTRY_PROFILES:return entry_preset(cfg)
    from .combined_ob_sma import STRATEGIES as COMBINED, apply_preset as combined_preset
    if cfg.strategy in COMBINED:return combined_preset(cfg)
    from .ob_volatility import STRATEGY as VOL,apply_preset as vol_preset
    if cfg.strategy==VOL:return vol_preset(cfg)
    from .crypto_ob_all50 import STRATEGY as ALL50,apply_preset as all50_preset
    if cfg.strategy==ALL50:return all50_preset(cfg)
    from .rejection_profiles import apply_preset
    if cfg.strategy in REJECTION_STRATEGIES:return apply_preset(cfg)
    from .crypto_ob_sma200 import STRATEGY as SMA200_STRATEGY
    from .crypto_ob_hours import STRATEGY as HOURS_STRATEGY
    from .crypto_ob_daily import STRATEGY as DAILY_STRATEGY
    if cfg.strategy in (HOURS_STRATEGY,DAILY_STRATEGY):
        flag='crypto_ob_daily_preset_applied' if cfg.strategy==DAILY_STRATEGY else 'crypto_ob_hours_preset_applied'
        if getattr(cfg,flag):return cfg
        return type(cfg)(**{**cfg.model_dump(),flag:True,
            'coin_pnl_trailing_enabled':True,'coin_pnl_trailing_activation_dollars':2.5,
            'coin_pnl_trailing_drop_dollars':.1,'pnl_trailing_enabled':False,
            'coin_breakeven_enabled':False,'position_value':50,'max_positions':10})
    flag='crypto_ob_sma200_preset_applied' if cfg.strategy==SMA200_STRATEGY else 'crypto_ob_exit_preset_applied'
    if cfg.strategy not in (STRATEGY,SMA200_STRATEGY) or getattr(cfg,flag):return cfg
    return type(cfg)(**{**cfg.model_dump(),
        flag:True,'coin_pnl_trailing_enabled':True,
        'coin_pnl_trailing_activation_dollars':TRAILING_ACTIVATION_DOLLARS,
        'coin_pnl_trailing_drop_dollars':TRAILING_DROP_DOLLARS,
        'pnl_trailing_enabled':False,
        'coin_breakeven_enabled':cfg.coin_breakeven_enabled if cfg.strategy==SMA200_STRATEGY else False})
