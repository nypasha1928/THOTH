"""One shared account book; source ownership is immutable until a position settles."""
from math import fsum, isfinite
from .crypto_ob_all50 import THRESHOLDS, validate_entry as ob_entry, validate_exit as ob_exit
from .ob_volatility import schedule_block as _schedule_block


STRATEGY = 'combined_ob1h_sma50200_30m'
HYBRID = 'combined_ob_sma_72h_cake_ena'
OB72 = 'ob_strength_72h_50'
OB72_NAME = 'OB Strength 1h · 72 Hours · 50 Positions'
OB60 = 'ob_strength_1h_60h'
OB60_NAME = 'OB Strength 1h'
STRATEGIES = (*(STRATEGY, HYBRID, OB72), OB60)
HYBRID_NAME = 'OB Strength 1h · 72 Hours'
NAME = 'OB Strength 1h · 60 Hours/Week'
POLICY = dict(version=1, strategy=STRATEGY, ob_timeframe='60', sma_timeframe='30',
              fast=50, slow=200, entry_hours=60, timezone='America/New_York',
              thresholds=THRESHOLDS, opposite_ratio='32/33', ownership='entry source',
              conflicts='skip', agreement='OB priority', allocation='shared', opposite_action='close_only')
DEFAULTS = dict(position_value=50, max_positions=10, stop_dollars=.5,
                coin_pnl_trailing_enabled=True, coin_pnl_trailing_action='fixed', coin_pnl_trailing_activation_dollars=2,
                coin_pnl_trailing_drop_dollars=.1, pnl_trailing_enabled=False,
                coin_breakeven_enabled=False, take_profit_enabled=False, trailing_enabled=False,
                retain_open_positions=True)


def policy(strategy):
    if strategy == OB60:
        return {**POLICY, 'strategy':OB60, 'entry_hours':168}
    if strategy == OB72:
        return {**POLICY, 'strategy':OB72, 'version':1, 'entry_hours':72,
                'all_week_defaults':[], 'schedule':'strict 72 New York hours',
                'exception_scope':'none'}
    if strategy == HYBRID:
        return {**POLICY, 'strategy':HYBRID, 'version':2, 'entry_hours':72,
                'all_week_defaults':['CAKEUSDT','ENAUSDT'],
                'schedule':'original60 + Tuesday/Friday 17-21 and22-24 New York',
                'exception_scope':'selected coins only; entry hours only; account risk gates remain'}
    return POLICY


def schedule_block(now, cfg=None, symbol=None):
    # OB168_SCHEDULE_FIX: no strategy-imposed entry-hour restriction.
    if cfg is not None and cfg.strategy == OB60:
        return None
    if cfg is not None and cfg.strategy == OB72:
        from datetime import datetime
        from zoneinfo import ZoneInfo
        d=datetime.fromtimestamp(now,ZoneInfo('America/New_York'))
        if not _schedule_block(now) or (d.weekday() in (1,4) and d.hour>=16):
            return None
        return 'Outside the strict 72-hour New York OB entry schedule'
    if cfg is None or cfg.strategy != HYBRID:
        return 'Outside the 60-hour New York combined-strategy entry schedule' if _schedule_block(now) else None
    from datetime import datetime
    from zoneinfo import ZoneInfo
    d=datetime.fromtimestamp(now,ZoneInfo('America/New_York'))
    if not _schedule_block(now) or (d.weekday() in (1,4) and d.hour>=16):return None
    return 'Outside the 72-hour New York entry schedule'


def apply_preset(cfg):
    if cfg.strategy == OB60:
        values = cfg.model_dump()
        if not cfg.ob60_preset_applied:
            values.update(DEFAULTS)
            values.update(position_value=50, max_positions=10, stop_dollars=1,
                          coin_pnl_trailing_enabled=True,
                          coin_pnl_trailing_activation_dollars=2,
                          coin_pnl_trailing_drop_dollars=.1,
                          coin_pnl_trailing_action='fixed',
                          pnl_trailing_enabled=False,
                          ob60_preset_applied=True)
        values.update(combined_ob_entries_enabled=True,
                      combined_sma_entries_enabled=False,
                      hybrid72_all_week_symbols=[],
                      ob_volatility_filter_enabled=False)
        return type(cfg)(**values)
    if cfg.strategy not in STRATEGIES:return cfg
    if cfg.strategy == OB72:
        if cfg.ob72_50_preset_applied:
            return type(cfg)(**{**cfg.model_dump(),
                                'combined_ob_entries_enabled':True,
                                'combined_sma_entries_enabled':False,
                                'hybrid72_all_week_symbols':[]})
        values={**DEFAULTS, 'position_value':100, 'max_positions':50,
                'stop_dollars':.5, 'coin_pnl_trailing_enabled':True,
                'coin_pnl_trailing_activation_dollars':2,
                'coin_pnl_trailing_drop_dollars':.1,
                'coin_pnl_trailing_action':'fixed',
                'combined_ob_entries_enabled':True,
                'combined_sma_entries_enabled':False,
                'hybrid72_all_week_symbols':[],
                'pnl_trailing_enabled':False,
                'pnl_trailing_close_scope':'all'}
        return type(cfg)(**{**cfg.model_dump(), **values,
                            'ob72_50_preset_applied':True})
    if cfg.strategy==HYBRID:
        cfg=type(cfg)(**{**cfg.model_dump(), 'hybrid72_all_week_symbols':[]})
    flag='hybrid72_preset_applied' if cfg.strategy==HYBRID else 'combined_ob_sma_preset_applied'
    if getattr(cfg,flag):return cfg
    defaults={**DEFAULTS}
    if cfg.strategy==HYBRID:
        defaults.update(coin_pnl_trailing_activation_dollars=1,
                        hybrid72_all_week_symbols=[])
    return type(cfg)(**{**cfg.model_dump(), **defaults, flag:True})


def sma_signal(rows, now):
    """Strict closed-bar cross; a touch/equality is not a cross. No forming data."""
    expected = int(now)//1800*1800-1800
    closed = [r for r in rows if r['time']+1800 <= now]
    if len(closed) < 201 or closed[-1]['time'] != expected:
        raise ValueError('Latest 201 CLOSED30m candles required for SMA50/200')
    tail = closed[-201:]
    if any(b['time']-a['time'] != 1800 for a,b in zip(tail,tail[1:])):
        raise ValueError('Consecutive CLOSED30m candles required')
    closes = [float(r['close']) for r in tail]
    if any(not isfinite(c) or c <= 0 for c in closes):
        raise ValueError('Invalid SMA close')
    before = fsum(closes[-51:-1])/50-fsum(closes[:-1])/200
    after = fsum(closes[-50:])/50-fsum(closes[-200:])/200
    side = 'Long' if before < 0 < after else 'Short' if before > 0 > after else None
    return dict(component='SMA', side=side, timeframe='30', signal_bar=expected,
                closed_at=expected+1800, closes=closes)


def observation(symbol, ob, rows, now, strategy=STRATEGY, cfg=None):
    boundary=int(now)//1800*1800
    candidates={};errors={}
    if ob is not None:
        evidence=ob['crypto_ob_strength']
        if evidence['closed_at']==int(now)//3600*3600:
            candidates['OB']=dict(side=ob['signal'],
                entry_context={'combined':dict(component='OB',closed_at=evidence['closed_at'],strategy=strategy,symbol=evidence['symbol']),
                               'crypto_ob_strength':evidence})
        else:errors['OB']='Latest CLOSED1h OB evidence unavailable'
    else:errors['OB']='Hourly source unavailable'
    try:
        sma={**sma_signal(rows,now),'strategy':strategy,'symbol':symbol}
        candidates['SMA']=dict(side=sma['side'],entry_context={'combined':sma})
        if cfg is not None and cfg.combined_sma_entry_mode=='pullback':
            from .entry_profiles import closed_rows,pullback_signal
            closed=closed_rows(rows,'30',now,201)
            side,origin=pullback_signal(closed,dict(fast=50,slow=200,expiry_bars=cfg.combined_sma_retest_bars),1800)
            proof={**sma,'side':side,'entry_mode':'pullback','origin':origin,
                   'retest_rows':closed[-201-cfg.combined_sma_retest_bars:]}
            candidates['SMA']=dict(side=side,entry_context={'combined':proof},
                                   exit_side=sma['side'],exit_context={'combined':sma})
    except (ValueError,TypeError,KeyError) as exc:errors['SMA']=str(exc)
    if not candidates:raise ValueError('Both combined-strategy sources unavailable')
    return dict(time=boundary,mark=rows[-1]['close'] if rows else ob['close'],signal=None,
                combined_candidates=candidates,combined_block_entries=bool(errors),source_errors=errors)


def enabled_components(cfg):
    return {c for c,field in (('OB','combined_ob_entries_enabled'),('SMA','combined_sma_entries_enabled'))
            if cfg is None or getattr(cfg,field,True)}


def validate(symbol, side, context, now, *, exit=False, strategy=STRATEGY, cfg=None):
    source = (context or {}).get('combined') or {}
    if (source.get('component') not in ('OB','SMA') or side not in ('Long','Short')
            or source.get('strategy')!=strategy or strategy not in STRATEGIES or source.get('symbol')!=symbol):
        raise ValueError('Combined strategy source evidence required')
    if not exit and source['component'] not in enabled_components(cfg):
        raise ValueError(source['component']+' entries are disabled in saved settings')
    duration=3600 if source['component']=='OB' else 1800
    expected=int(now)//(duration if exit else 1800)*(duration if exit else 1800)
    if source.get('closed_at') != expected or not 0 <= now-source['closed_at'] <= (duration if exit else 90):
        raise ValueError('Combined strategy decision expired')
    if source['component'] == 'OB':
        return (ob_exit if exit else ob_entry)(symbol,side,context,now)
    closes = source.get('closes', [])
    if len(closes) != 201 or source.get('timeframe') != '30' or source.get('signal_bar') != source['closed_at']-1800:
        raise ValueError('SMA50/200 CLOSED30m evidence required')
    if not exit and cfg is not None and cfg.combined_sma_entry_mode=='pullback':
        from .entry_profiles import closed_rows,pullback_signal
        rows=closed_rows(source.get('retest_rows',[]),'30',now,202)
        calculated,origin=pullback_signal(rows,dict(fast=50,slow=200,expiry_bars=cfg.combined_sma_retest_bars),1800)
        if (source.get('entry_mode')!='pullback' or calculated!=side or source.get('side')!=side
                or source.get('origin')!=origin or [r['close'] for r in rows[-201:]]!=closes):
            raise ValueError('No matching CLOSED30m SMA50 pullback rejection')
        return source
    if source.get('entry_mode')=='pullback':raise ValueError('Saved SMA entry timing changed')
    calculated = sma_signal([dict(time=source['closed_at']-(201-i)*1800, close=c)
                             for i,c in enumerate(closes)],now)
    if calculated['side'] != side or source.get('side') != side:
        raise ValueError('No matching CLOSED30m SMA50/200 cross')
    return source


def select(symbol, packet, owner, now, cfg=None):
    """Choose exits by owner; flat conflicts skip, same-side agreement belongs to OB."""
    candidates = packet.get('combined_candidates') or {}
    eligible = {}
    for component in ('OB','SMA'):
        item = candidates.get(component) or {}
        if owner and 'exit_side' in item:
            item={**item,'side':item['exit_side'],'entry_context':item.get('exit_context')}
        if owner and (owner.get('combined') or {}).get('component') != component:
            continue
        try:
            validate(symbol,item.get('side'),item.get('entry_context'),now,exit=bool(owner),strategy=cfg.strategy if cfg else STRATEGY,cfg=cfg)
        except (ValueError,TypeError,KeyError):
            continue
        eligible[component] = item
    chosen = None
    if owner:
        chosen = next(iter(eligible.values()),None)
    elif not packet.get('combined_block_entries') and not schedule_block(now,cfg,symbol):
        sides = {item['side'] for item in eligible.values()}
        if len(sides) == 1:
            chosen = eligible.get('OB') or eligible.get('SMA')
    return {**packet,'signal':chosen['side'] if chosen else None,
            'entry_context':chosen.get('entry_context') if chosen else None}


def ordered(observations, owned, now, symbols, cfg=None):
    packets = {s:select(s,p,owned.get(s),now,cfg) for s,p in observations.items()}
    rank = {s:i for i,s in enumerate(symbols)}
    return dict(sorted(packets.items(),key=lambda item:(
        0 if item[0] in owned else 1 if (item[1].get('entry_context') or {}).get('combined',{}).get('component')=='OB' else 2,
        rank.get(item[0],len(rank)), item[0])))


def reference(rows, symbol, interval, now):
    """Single-source chart references; never a reconstructed portfolio/backtest."""
    from .crypto_ob_all50 import StrengthState
    from .timeframes import interval_seconds
    duration=interval_seconds(interval)
    closed=[r for r in rows if r['time']+duration<=now]
    if interval=='60' and symbol in THRESHOLDS:
        state=StrengthState(symbol)
        return [{**state.step(r),'combined_reference':'OB; reference only'} for r in closed]
    result=[]
    for i,row in enumerate(closed):
        side=None
        if interval=='30' and i>=200:
            side=sma_signal(closed[i-200:i+1],row['time']+1800)['side']
        result.append(dict(time=row['time'],close=row['close'],levels={},sma=None,
                           signal=side,conflict=False,entry_sources=['combined:SMA'] if side else [],
                           combined_reference='SMA50/200; reference only' if interval=='30' else 'Chart only; no source signals'))
    return result
