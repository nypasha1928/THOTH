# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. https://mozilla.org/MPL/2.0/
# Derived from the TFlab Pine indicator in reference/support_resistance.pine.
"""Causal replay of confirmed pivots and source major/minor promotion logic.

Experimental port: TradingView parity requires external reference exports.
No future bars are used at the historical pivot's chart timestamp.
"""
from .rejection_profiles import STRATEGIES as REJECTION_STRATEGIES
from .timeframes import interval_seconds
from math import nan, isfinite
from time import time

from .indicator_core import ZigZag


TYPES = {'MHL': 'support_major', 'MLL': 'support_major',
         'MHH': 'resistance_major', 'MLH': 'resistance_major',
         'mHL': 'support_minor', 'mLL': 'support_minor',
         'mHH': 'resistance_minor', 'mLH': 'resistance_minor'}


def extract_levels(points):
    found = {}
    for kind, value, index, stamp in reversed(points):
        key = TYPES.get(kind)
        if key and key not in found:
            found[key] = {'value': value, 'pivot_time': stamp}
    return found


def confirmed_pivot(rows, i, period, field, high):
    """Rightmost equal extreme wins: ties on the right delay confirmation."""
    if i < 2 * period:
        return nan, None
    center = i - period
    value = rows[center][field]
    left = [r[field] for r in rows[center-period:center]]
    right = [r[field] for r in rows[center+1:i+1]]
    valid = (all(value >= v for v in left) and all(value > v for v in right)) if high else (
        all(value <= v for v in left) and all(value < v for v in right))
    return (value, (value, center, rows[center]['time'])) if valid else (nan, None)


def evaluate(rows, cfg, now=None, *, symbol=None):
    now = time() if now is None else now
    duration = interval_seconds(cfg.timeframe)
    rows = sorted(rows, key=lambda r:r['time'])
    if len({r['time'] for r in rows}) != len(rows):
        raise ValueError('Duplicate candle timestamps')
    for r in rows:
        if any(not isfinite(r[k]) or r[k] <= 0 for k in ('open','high','low','close')):
            raise ValueError('Invalid candle price')
        if not (r['low'] <= min(r['open'],r['close']) <= max(r['open'],r['close']) <= r['high']):
            raise ValueError('Invalid candle range')
    if cfg.strategy in ('combined_sma_trend_30m','macd_daily_open_thursday','combined_sma_trend_15m','combined_sweep_choch_30m'):
        from .entry_profiles import reference
        return reference(cfg,rows,cfg.timeframe,now)
    if cfg.strategy in ('combined_ob1h_sma50200_30m', 'ob_strength_1h_60h','combined_ob_sma_72h_cake_ena','ob_strength_72h_50'):
        from .combined_ob_sma import reference
        if symbol is None:raise ValueError('Combined strategy chart reference requires symbol')
        return reference(rows,symbol,cfg.timeframe,now)
    if cfg.strategy in REJECTION_STRATEGIES:
        from .rejection_profiles import reference
        symbol=symbol or (cfg.symbols[0] if len(cfg.symbols)==1 else None)
        if symbol is None:raise ValueError('Order Block retest requires a symbol')
        return reference(rows,symbol,now,cfg.strategy)
    if cfg.strategy in ('crypto_ob_strength_1h_close', 'crypto_ob_strength_1h_all50_closeonly', 'crypto_ob_strength_1h_volatility5m', 'crypto_ob_strength_sma200_closeonly', 'crypto_ob_strength_sma200_hours', 'crypto_ob_strength_daily_sma750_hours', 'ob_strength_1h_standalone'):
        from .crypto_ob_strength import StrengthState
        if cfg.strategy in ('crypto_ob_strength_sma200_closeonly', 'crypto_ob_strength_sma200_hours', 'crypto_ob_strength_daily_sma750_hours', 'crypto_ob_strength_1h_all50_closeonly', 'crypto_ob_strength_1h_volatility5m', 'ob_strength_1h_standalone'):
            from .crypto_ob_sma200 import StrengthState
            if cfg.strategy=='crypto_ob_strength_sma200_hours':
                from .crypto_ob_hours import StrengthState
            if cfg.strategy=='crypto_ob_strength_daily_sma750_hours':
                from .crypto_ob_daily import StrengthState
            if cfg.strategy in ('crypto_ob_strength_1h_all50_closeonly', 'crypto_ob_strength_1h_volatility5m', 'ob_strength_1h_standalone'):
                from .crypto_ob_all50 import StrengthState
            if cfg.strategy=='crypto_ob_strength_1h_volatility5m':
                from .ob_volatility import StrengthState
        symbol=symbol or (cfg.symbols[0] if len(cfg.symbols)==1 else None)
        if symbol is None:raise ValueError('Per-coin Order Block strength requires a symbol')
        state=StrengthState(symbol,interval=cfg.timeframe)
        return [state.step(row) for row in rows if row['time']+duration<=now]
    if cfg.strategy=='rsi_hourly_intrabar':
        from .rsi import RSIState
        state=RSIState(cfg.rsi)
        return [state.step(row,duration) for row in rows if row['time']+duration<=now]
    if cfg.strategy in ('volume_delta_intrabar','volume_delta_1h_midpoint','volume_delta_1h_midpoint_sma7_exit','volume_delta_1h_windows_sma7_14_exit','volume_delta_1h_windows_no_sma_exit'):
        from .volume_delta import signal
        output=[]
        for i,row in enumerate(rows):
            if row['time']+duration>now:break
            item=dict(time=row['time'],levels={},sma=None,signal=None,conflict=False,close=row['close'],entry_sources=[])
            if duration==60:
                v=cfg.volume_delta
                result=signal(rows[max(0,i-49):i+1],[],cfg.timeframe,row['time']+59,
                    sma_filter=v.sma_filter,bull_type=v.bull_type,bear_type=v.bear_type,bullish_enabled=v.bullish,bearish_enabled=v.bearish)
                item.update(signal=result['signal'],entry_sources=result['entry_sources'])
            output.append(item)
        return output
    if cfg.strategy=='sr_rsi_daily':
        from .rsi import RSIState
        from .daily_sr_rsi import combine
        sr=evaluate(rows,cfg.model_copy(update={'strategy':'sr_breakout'}),now)
        rsi=RSIState(cfg.rsi)
        return [combine(bar,rsi.step(row,duration)) for bar,row in zip(sr,rows)]
    if cfg.strategy=='sr_sma_7_50':
        from .sma_cross import SMACross,combine_sr_sma
        sr=evaluate(rows,cfg.model_copy(update={'strategy':'sr_breakout'}),now)
        cross=SMACross(slow_period=50)
        return [combine_sr_sma(a,cross.step(row,duration)) for a,row in zip(sr,rows)]
    if cfg.strategy=='price_sma50_30m_close':
        from .price_sma50 import PriceSMACross
        cross=PriceSMACross()
        return [cross.step(row,duration) for row in rows if row['time']+duration<=now]
    if cfg.strategy in ('sma_cross','sma_7_50'):
        from .sma_cross import SMACross
        cross=SMACross(slow_period=50 if cfg.strategy=='sma_7_50' else 200)
        return [cross.step(row,duration) for row in rows if row['time']+duration<=now]
    machines = [ZigZag(), ZigZag()]
    high_info = [(nan, nan, nan), (nan, nan, nan)]
    low_info = [(nan, nan, nan), (nan, nan, nan)]
    previous = {}
    output = []
    total = 0.0
    for i, row in enumerate(rows):
        if row['time'] + duration > now:
            break  # Forming candles never modify indicator state.
        total += row['close']
        if i >= cfg.sma_length:
            total -= rows[i-cfg.sma_length]['close']
        average = total/cfg.sma_length if i >= cfg.sma_length-1 else None
        levels = {}
        for j, period in enumerate((cfg.pivot_long, cfg.pivot_short)):
            hi, info = confirmed_pivot(rows, i, period, 'high', True)
            if info: high_info[j] = info
            lo, info = confirmed_pivot(rows, i, period, 'low', False)
            if info: low_info[j] = info
            points = machines[j].step(hi, lo, high_info[j], low_info[j], row['close'])
            for key, value in extract_levels(points).items():
                levels[('long_' if j == 0 else 'short_')+key] = value
        bullish = bearish = False
        crossed=[]
        if i and rows[i-1]['time']+duration == row['time']:
            for key, level in levels.items():
                if key.endswith('_major') and not cfg.major: continue
                if key.endswith('_minor'): continue
                old = previous.get(key)
                if old is None: continue
                if 'resistance' in key and rows[i-1]['close'] <= old['value'] and row['close'] > level['value']:
                    bullish = True;crossed.append((key,'Long'))
                if 'support' in key and rows[i-1]['close'] >= old['value'] and row['close'] < level['value']:
                    bearish = True;crossed.append((key,'Short'))
        if cfg.sma_enabled:
            bullish = bullish and average is not None and row['close'] > average
            bearish = bearish and average is not None and row['close'] < average
        if cfg.sma_7_50_filter_enabled:
            window=rows[max(0,i-49):i+1]
            ready=len(window)==50 and all(b['time']-a['time']==duration for a,b in zip(window,window[1:]))
            fast=sum(r['close'] for r in window[-7:])/7 if ready else None
            slow=sum(r['close'] for r in window)/50 if ready else None
            bullish=bullish and ready and fast>slow
            bearish=bearish and ready and fast<slow
        # Conflicting signals are visible but do not silently choose a direction.
        signal = 'Long' if bullish and not bearish else 'Short' if bearish and not bullish else None
        if cfg.strategy in ('sr_hourly_intrabar','sr_inverse_intrabar','sr_volume_intrabar'):signal=None  # OHLC replay cannot reconstruct sampled live crossings.
        output.append(dict(time=row['time'], levels=levels, sma=average, signal=signal,
                           conflict=bullish and bearish, close=row['close'],entry_sources=['sr:'+key for key,side in crossed if side==signal]))
        previous = levels
    return output
