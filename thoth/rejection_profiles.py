"""Separate tested entry-only profiles; never select or activate a profile here."""
OB_ORIGINAL='ob_4h_second_rejection_close'
OB175='ob_4h_second_rejection_trailing175'
SMA_FIRST='sma50_4h_first_rejection_close'
OB_STRATEGIES=(OB_ORIGINAL,OB175)
STRATEGIES=(*OB_STRATEGIES,SMA_FIRST)
OFF_FIELDS=('sma_enabled','sma_7_50_filter_enabled','sma_exit_enabled','sma_ob_exit_enabled','trailing_enabled','coin_breakeven_enabled','take_profit_enabled')

def policy(strategy):
    if strategy==SMA_FIRST:
        from .sma50_rejection import POLICY
    else:
        from .ob_second_rejection import POLICY
    return {**POLICY,'strategy':strategy}

def context_key(strategy):return 'sma50_rejection' if strategy==SMA_FIRST else 'ob_second_rejection'

def state(symbol,checkpoint=None,interval='240',strategy=OB_ORIGINAL):
    if strategy==SMA_FIRST:
        from .sma50_rejection import SMA50State
        return SMA50State(symbol,checkpoint,interval=interval)
    from .ob_second_rejection import RetestState
    return RetestState(symbol,checkpoint,interval=interval,strategy=strategy)

def reference(rows,symbol,now,strategy):
    machine=state(symbol,strategy=strategy);out=[]
    for row in rows:
        if row['time']+14400>now:break
        out.append(machine.step(row))
    return out

def validate_entry(symbol,side,context,now,price=None,*,strategy):
    if strategy==SMA_FIRST:
        from .sma50_rejection import validate_entry as check
        return check(symbol,side,context,now,price)
    from .ob_second_rejection import validate_entry as check
    return check(symbol,side,context,now,price,strategy=strategy)

def apply_preset(cfg):
    if cfg.strategy==SMA_FIRST:
        flag='sma50_first_rejection_preset_applied';activation=2
    elif cfg.strategy==OB175:
        flag='ob_second_rejection175_preset_applied';activation=1.75
    else:
        from .ob_second_rejection import apply_preset as original
        return original(cfg)
    if getattr(cfg,flag):return cfg
    return type(cfg)(**{**cfg.model_dump(),flag:True,'position_value':50,'max_positions':10,
        'stop_dollars':.5,'coin_pnl_trailing_enabled':True,'coin_pnl_trailing_activation_dollars':activation,
        'coin_pnl_trailing_drop_dollars':.1,'pnl_trailing_enabled':False,'coin_breakeven_enabled':False})


def entry_validator(strategy):
    from functools import partial
    return partial(validate_entry,strategy=strategy)

def sources(strategy,side):
    if strategy==SMA_FIRST:return ['sma50:bullish_first_rejection' if side=='Long' else 'sma50:bearish_first_rejection']
    return ['ob:bullish_second_rejection' if side=='Long' else 'ob:bearish_second_rejection']
