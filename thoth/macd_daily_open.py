"""Closed-candle MACD with a causal UTC daily-open permission filter."""
import math
from datetime import datetime
from zoneinfo import ZoneInfo

STRATEGY = "macd_daily_open_thursday"
NAME = "MACD 30m + Daily Open · Thursday"
SECONDS = {"5":300, "15":900, "30":1800, "60":3600, "240":14400}

def parameters(cfg):
    return dict(fast=cfg.macd_fast, slow=cfg.macd_slow,
                signal=cfg.macd_signal,
                daily_open_filter=cfg.macd_daily_open_filter,
                schedule_enabled=cfg.entry_profile.schedule_enabled)

def schedule_block(cfg, now):
    if not cfg.entry_profile.schedule_enabled:
        return None
    if datetime.fromtimestamp(now, ZoneInfo("America/New_York")).weekday() == 3:
        return None
    return "Outside the Thursday New York MACD entry schedule"

def apply_preset(cfg):
    if cfg.macd_preset_applied:
        return cfg
    from .entry_profiles import DEFAULTS, PARAM_DEFAULTS
    profile = dict(PARAM_DEFAULTS)
    profile["schedule_enabled"] = True
    values = dict(DEFAULTS)
    values.update(
        timeframe="30", position_value=50, max_positions=10,
        stop_dollars=.5, coin_pnl_trailing_enabled=True,
        coin_pnl_trailing_activation_dollars=2,
        coin_pnl_trailing_drop_dollars=.1,
        coin_pnl_trailing_action="fixed",
        pnl_trailing_enabled=False, pnl_trailing_close_scope="all",
        retain_open_positions=True, opposite_action="close_only",
        entry_profile=profile, entry_profile_preset_applied=True,
        macd_fast=12, macd_slow=26, macd_signal=9,
        macd_daily_open_filter=True, macd_preset_applied=True)
    return type(cfg)(**{**cfg.model_dump(), **values})

def initial():
    return dict(count=0, fast=None, slow=None, signal=None, histogram=None)

def step(before, close, cfg):
    close = float(close)
    if not math.isfinite(close) or close <= 0:
        raise ValueError("Invalid MACD source price")
    fast, slow, period = cfg.macd_fast, cfg.macd_slow, cfg.macd_signal
    if not (1 <= fast < slow <= 500 and 1 <= period <= 500):
        raise ValueError("Invalid MACD periods")
    count = before["count"]
    if not isinstance(count, int) or count < 0:
        raise ValueError("Invalid MACD checkpoint count")
    if count == 0:
        after = dict(count=1, fast=close, slow=close, signal=0., histogram=0.)
        return after, None
    for key in ("fast","slow","signal","histogram"):
        if not math.isfinite(float(before[key])):
            raise ValueError("Invalid MACD checkpoint")
    f = before["fast"] + 2/(fast+1)*(close-before["fast"])
    s = before["slow"] + 2/(slow+1)*(close-before["slow"])
    line = f-s
    signal = before["signal"] + 2/(period+1)*(line-before["signal"])
    histogram = line-signal
    side = None
    if count >= slow+period-1:
        if before["histogram"] <= 0 < histogram:
            side = "Long"
        elif before["histogram"] >= 0 > histogram:
            side = "Short"
    return dict(count=count+1, fast=f, slow=s, signal=signal,
                histogram=histogram), side

def permission(cfg, boundary, close, daily):
    if not cfg.macd_daily_open_filter:
        return True
    day = int(boundary)//86400*86400
    if boundary == day or not daily or daily.get("time") != day:
        return None
    opening = float(daily["open"])
    if not math.isfinite(opening) or opening <= 0:
        raise ValueError("Invalid daily opening price")
    if close > opening:
        return "Long"
    if close < opening:
        return "Short"
    return None

def walk(cfg, rows):
    seconds = SECONDS[cfg.timeframe]
    state = initial()
    opens = {}
    previous = None
    for row in rows:
        stamp = int(row["time"])
        if previous is not None and stamp != previous+seconds:
            raise ValueError("Gap in MACD source candles")
        previous = stamp
        if stamp % 86400 == 0:
            opens[stamp] = dict(time=stamp, open=row["open"])
        before = dict(state)
        state, raw_side = step(state, row["close"], cfg)
        boundary = stamp+seconds
        daily = opens.get(boundary//86400*86400)
        allowed = permission(cfg, boundary, row["close"], daily)
        entry = raw_side if allowed is True or allowed == raw_side else None
        yield row, before, state, raw_side, entry, daily

def observation(cfg, symbol, source, now):
    from .entry_profiles import closed_rows, identity, setup_id
    if cfg.timeframe not in SECONDS:
        raise ValueError("Unsupported MACD source timeframe")
    rows = closed_rows(source, cfg.timeframe, now,
                       minimum=cfg.macd_slow+cfg.macd_signal)
    final = None
    for item in walk(cfg, rows):
        final = item
    if final is None:
        raise ValueError("MACD source unavailable")
    row, before, after, raw, entry, daily = final
    seconds = SECONDS[cfg.timeframe]
    boundary = int(row["time"])+seconds
    if boundary != int(now)//seconds*seconds:
        raise ValueError("Latest completed MACD candle unavailable")
    proof = dict(identity=identity(cfg), strategy=cfg.strategy,
                 symbol=symbol, timeframe=cfg.timeframe,
                 time=boundary, before=before, row=dict(row),
                 daily_open=daily, entry_side=entry, exit_side=raw,
                 setup_id=setup_id(cfg,symbol,boundary,entry or raw))
    return dict(time=boundary, mark=source[-1]["close"], signal=None,
                entry_side=entry, exit_side=raw,
                entry_context={"entry_profile":proof}, source_errors={})

def validate(cfg, symbol, side, context, now, *, exit=False):
    from .entry_profiles import closed_rows, identity, setup_id
    proof = (context or {}).get("entry_profile")
    if not isinstance(proof, dict):
        raise ValueError("Missing MACD source proof")
    if proof.get("identity") != identity(cfg) or proof.get("symbol") != symbol:
        raise ValueError("MACD configuration or symbol mismatch")
    row = closed_rows([proof["row"]],cfg.timeframe,now)[0]
    seconds = SECONDS[cfg.timeframe]
    boundary = int(row["time"])+seconds
    if proof.get("time") != boundary or boundary != int(now)//seconds*seconds:
        raise ValueError("Stale MACD source proof")
    if not exit and not 0 <= now-boundary <= 90:
        raise ValueError("MACD entry proof expired")
    after, raw = step(proof["before"],row["close"],cfg)
    allowed = permission(cfg,boundary,row["close"],proof.get("daily_open"))
    entry = raw if allowed is True or allowed == raw else None
    if proof.get("entry_side") != entry or proof.get("exit_side") != raw:
        raise ValueError("Altered MACD source proof")
    expected = raw if exit else entry
    if expected not in ("Long","Short") or side != expected:
        raise ValueError("MACD direction not confirmed")
    if proof.get("setup_id") != setup_id(cfg,symbol,boundary,entry or raw):
        raise ValueError("MACD setup identity mismatch")
    return proof

def reference(cfg, rows, interval, now):
    from .entry_profiles import closed_rows
    if interval != cfg.timeframe:
        return []
    source = closed_rows(rows,interval,now)
    out = []
    for row, before, after, raw, entry, daily in walk(cfg,source):
        out.append(dict(time=row["time"],close=row["close"],levels={},
                        sma=None,signal=entry,conflict=False,
                        entry_sources=["entry_profile:source_reference"] if entry else [],
                        entry_profile_reference=True))
    return out
