"""Standalone all-week OB Strength profile; shared tested per-coin rules."""
from .crypto_ob_all50 import THRESHOLDS, validate_entry, validate_exit

STRATEGY = 'ob_strength_1h_standalone'
NAME = 'OB Strength 1h'

def apply_preset(cfg):
    if cfg.strategy != STRATEGY:
        return cfg
    values = cfg.model_dump()
    if not cfg.ob_standalone_preset_applied:
        values.update(
            position_value=50, max_positions=10, stop_dollars=1,
            coin_pnl_trailing_enabled=True,
            coin_pnl_trailing_activation_dollars=2,
            coin_pnl_trailing_drop_dollars=.1,
            coin_pnl_trailing_action='fixed',
            pnl_trailing_enabled=False,
            coin_breakeven_enabled=False,
            take_profit_enabled=False,
            trailing_enabled=False,
            ob_standalone_preset_applied=True)
    values.update(
        timeframe='60',
        combined_ob_entries_enabled=False,
        combined_sma_entries_enabled=False,
        hybrid72_all_week_symbols=[],
        ob_volatility_filter_enabled=False,
        ob_volatility_schedule_enabled=False)
    return type(cfg)(**values)
