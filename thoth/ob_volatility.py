"""Customer OB Strength 1h rules under the existing THOTH profile identity."""
from . import crypto_ob_all50 as base

STRATEGY = 'crypto_ob_strength_1h_volatility5m'
NAME = 'OB Strength 1h'
THRESHOLDS = dict(base.THRESHOLDS)
POLICY = {
    **base.POLICY, 'strategy': STRATEGY, 'volatility_filter': False,
    'initial_preset': {**base.POLICY['initial_preset'], 'stop_dollars': 1},
}


def apply_preset(cfg):
    if cfg.strategy != STRATEGY or cfg.ob_volatility_preset_applied:
        return cfg
    return type(cfg)(**{
        **cfg.model_dump(), 'ob_volatility_preset_applied': True,
        'position_value': 50, 'max_positions': 10, 'stop_dollars': 1,
        'coin_pnl_trailing_enabled': True, 'coin_pnl_trailing_activation_dollars': 2,
        'coin_pnl_trailing_drop_dollars': .1, 'pnl_trailing_enabled': False,
        'coin_breakeven_enabled': False, 'take_profit_enabled': False, 'trailing_enabled': False,
    })


class StrengthState(base.StrengthState):
    def __init__(self,symbol,checkpoint=None,interval='60'):
        if checkpoint:
            if checkpoint.get('identity',{}).get('strategy')!=STRATEGY:raise ValueError('OB Strength 1h checkpoint identity mismatch')
            checkpoint={**checkpoint,'identity':{**checkpoint['identity'],'strategy':base.STRATEGY}}
        super().__init__(symbol,checkpoint,interval)
        self.identity['strategy']=STRATEGY
    def step(self,row):
        result=super().step(row)
        result['crypto_ob_strength']['strategy']=STRATEGY
        result['crypto_ob_strength']['basis']='raw quote width; no SMA or entry-hour filter'
        if result.get('signal_diagnostic'):result['signal_diagnostic']['strategy']=STRATEGY
        return result

def _context(context):
    d=(context or {}).get('crypto_ob_strength') or {}
    if d.get('strategy')!=STRATEGY:raise ValueError('OB Strength 1h strategy context required')
    return {**context,'crypto_ob_strength':{**d,'strategy':base.STRATEGY}}

def validate_entry(symbol, side, context, now):
    return base.validate_entry(symbol, side, _context(context), now)


def validate_exit(symbol, side, context, now):
    return base.validate_exit(symbol, side, _context(context), now)
