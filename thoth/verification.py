"""Reference-comparison receipts invalidate when code or strategy changes."""
from .rejection_profiles import OB175, SMA_FIRST
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
STRATEGY_FIELDS=('strategy','timeframe','pivot_long','pivot_short','major','minor','sma_enabled','sma_length','sma_7_50_filter_enabled','rsi','inverse_entry_delay_seconds','volume_delta','order_block','sr_volume_period','early_max_opposing_wick_pct','early_min_distance_atr','early_max_distance_atr')


def source_fingerprint():
    h=hashlib.sha256()
    for relative in ('thoth/entry_profiles.py','thoth/macd_daily_open.py','thoth/combined_exit_selection.py','thoth/selective_basket.py','thoth/entry_profile_runner.py','thoth/combined_ob_sma.py','thoth/ob_volatility.py','thoth/volatility.py','thoth/indicator.py','thoth/indicator_core.py','thoth/indicator_stream.py','thoth/sma_cross.py','thoth/price_sma50.py','thoth/crypto_ob_strength.py','thoth/crypto_ob_all50.py','thoth/crypto_ob_hours.py','thoth/crypto_ob_daily.py','thoth/ob_second_rejection.py','thoth/rejection_profiles.py','thoth/sma50_rejection.py','thoth/trend_pullback.py','thoth/trend_pullback_live.py','thoth/trend_breakout_live.py','thoth/major_pullback_intrabar.py','thoth/sma_intrabar.py','thoth/intrabar_entry.py','thoth/sr_volume.py','thoth/sr_unfiltered.py','thoth/sr_bounce.py','thoth/inverse_entry_delay.py','thoth/volume_delta.py','thoth/staged_entry.py','thoth/two_direction_gate.py','thoth/closed_two_direction.py','thoth/closed_sr_rsi.py','thoth/delayed_30m.py','thoth/sr_bounce.py','thoth/order_block.py','thoth/order_block_sr.py','thoth/closed_order_block_sr.py','thoth/entry_diagnostics.py','thoth/signal_stretch.py','thoth/order_block_exit.py','reference/order_block_salem_uploaded.pine','thoth/rsi.py','thoth/daily_sr_rsi.py','reference/volume_delta_vwap_uploaded.pine','reference/ml_rsi_900_uploaded.pine','thoth/early_hour.py','thoth/volume_delta_midpoint.py','thoth/volume_delta_windows.py','thoth/late_hour_comparison.py','thoth/timeframes.py','reference/support_resistance.pine'):
        path=ROOT/relative
        h.update(relative.encode());h.update(path.read_bytes())
    return h.hexdigest()



def execution_fingerprint():
    h=hashlib.sha256()
    for path in sorted((ROOT/'thoth').glob('*.py')):
        h.update(path.name.encode());h.update(path.read_bytes())
    return h.hexdigest()

def strategy_fingerprint(cfg):
    values=cfg.model_dump() if hasattr(cfg,'model_dump') else cfg
    parameters={k:values.get(k,'sr_breakout') if k=='strategy' else values.get(k,{}) if k in ('rsi','volume_delta','order_block') else values.get(k,20) if k=='sr_volume_period' else values.get(k,{'early_max_opposing_wick_pct':30,'early_min_distance_atr':.05,'early_max_distance_atr':.5}[k]) if k.startswith('early_') else values[k] for k in STRATEGY_FIELDS}
    if values.get('strategy') in ('combined_sma_trend_30m','macd_daily_open_thursday','combined_sma_trend_15m','combined_sweep_choch_30m'):
        parameters['entry_profile_v1']=values.get('entry_profile',{})
    if values.get('strategy') in ('combined_ob1h_sma50200_30m', 'ob_strength_1h_60h','combined_ob_sma_72h_cake_ena','ob_strength_72h_50'):
        from .combined_ob_sma import policy
        parameters['combined_ob_sma_v1']=policy(values['strategy'])
        parameters['combined_entry_components']={k:values.get(k,True) for k in ('combined_ob_entries_enabled','combined_sma_entries_enabled')}
        parameters['combined_sma_timing']={'mode':values.get('combined_sma_entry_mode','cross'),'expiry_bars':values.get('combined_sma_retest_bars',8)}
        if values['strategy'] in ('combined_ob_sma_72h_cake_ena','ob_strength_72h_50'):parameters['hybrid72_all_week_symbols']=values.get('hybrid72_all_week_symbols',['CAKEUSDT','ENAUSDT'])
    if values.get('strategy')=='crypto_ob_strength_1h_volatility5m':
        parameters['volatility_v1']={k:values.get(k,True) for k in ('ob_volatility_filter_enabled','ob_volatility_schedule_enabled')}
    if values.get('strategy')=='ob_4h_second_rejection_close':
        from .ob_second_rejection import POLICY
        parameters['ob_second_rejection_v1']=POLICY
    if values.get('strategy') in ('crypto_ob_strength_1h_all50_closeonly', 'crypto_ob_strength_1h_volatility5m', 'ob_strength_1h_standalone'):
        from .crypto_ob_all50 import POLICY
        parameters['crypto_ob_all50_v1']=POLICY
    if values.get('strategy') in (OB175,SMA_FIRST):
        from .rejection_profiles import policy
        parameters['rejection_profile_v1']=policy(values['strategy'])
    if values.get('strategy')=='order_block_sr_1h_early':parameters['direction_filter_version']='1h_closed_sma200_v1'
    if values.get('strategy')=='crypto_ob_strength_1h_close':
        from .crypto_ob_strength import THRESHOLDS
        parameters['crypto_ob_strength_v1']=THRESHOLDS
    if values.get('strategy')=='crypto_ob_strength_sma200_closeonly':
        from .crypto_ob_sma200 import POLICY
        parameters['crypto_ob_sma200_v1']=POLICY
    if values.get('strategy')=='crypto_ob_strength_daily_sma750_hours':
        from .crypto_ob_daily import POLICY
        parameters['crypto_ob_daily_v1']=POLICY
    if values.get('strategy')=='crypto_ob_strength_sma200_hours':
        from .crypto_ob_hours import POLICY
        parameters['crypto_ob_hours_v1']=POLICY
    return hashlib.sha256(json.dumps(parameters,sort_keys=True).encode()).hexdigest()


def reference_status(cfg,directory):
    result={'verified':False,'reason':'TradingView reference comparison has not been supplied','bars':0}
    try:
        paths=Path(directory).glob('*.json')
        for path in paths:
            if path.is_symlink():continue
            report=json.loads(path.read_text())
            if report.get('format')!=1:continue
            if report.get('strategy_fingerprint')!=strategy_fingerprint(cfg):continue
            if report.get('source_fingerprint')!=source_fingerprint():
                result['reason']='Indicator code changed; repeat the reference comparison';continue
            if report.get('mismatch_count')!=0:
                result['reason']='Reference comparison contains mismatches';continue
            coverage=report.get('coverage',{})
            values=cfg.model_dump() if hasattr(cfg,'model_dump') else cfg
            minimum=max(500,values['sma_length'],2*values['pivot_long']+1,2*values['pivot_short']+1)
            if report.get('bars',0)<minimum or coverage.get('long_signals',0)<1 or coverage.get('short_signals',0)<1 or not {family+'_'+direction+'_'+kind for family in ('long','short') for direction in ('support','resistance') for kind in ('major','minor')}.issubset(set(coverage.get('level_types',[]))):
                result['reason']='Reference comparison lacks enough bars, levels or both signal directions';continue
            return {'verified':True,'reason':'Matching supplied reference dataset; not a profitability guarantee',
                    'bars':report['bars'],'created_at':report.get('created_at')}
    except (OSError,ValueError,KeyError,TypeError):
        result['reason']='Reference comparison receipt is invalid or unreadable'
    return result
