"""Bounded multi-clock scan; durable causal structure checkpoints use retained namespaces."""
import json,time,threading
from concurrent.futures import ThreadPoolExecutor
from .database import connect
from .timeframes import interval_seconds
from .entry_profiles import CLOCKS,SWEEP,NAMES,closed_rows,sma_observation,sweep_observation,sweep_source_only

def cycle(runner,cfg,state,paced=True):
    from .runner import bounded_downloads
    secondary=CLOCKS[cfg.timeframe][0 if cfg.strategy==SWEEP else 1]
    symbols=list(dict.fromkeys([*cfg.symbols,*(p['symbol'] for p in state['positions'] if not p.get('retained'))]))
    observations={};statuses={};request_lock=threading.Lock();next_request=[time.monotonic()]
    def fetch(symbol):
        result=[]
        for interval in (cfg.timeframe,secondary):
            try:
                if paced:
                    with request_lock:
                        slot=max(time.monotonic(),next_request[0]);next_request[0]=slot+.125
                    if runner.stop_event.wait(max(0,slot-time.monotonic())):raise ValueError('Worker stopping')
                result.append(runner.fetch(symbol,interval))
            except Exception as exc:result.append(exc)
        return result
    with ThreadPoolExecutor(max_workers=4) as pool:
        for symbol,future in bounded_downloads(pool,symbols,fetch,runner.stop_event):
            try:
                raw,extra=future.result();now=time.time()
                if isinstance(raw,Exception):raise raw
                closed_rows(raw,cfg.timeframe,now)
                source=runner.history(symbol,cfg.timeframe,raw)
                secondary_error=str(extra)[:240] if isinstance(extra,Exception) else None
                try:
                    if isinstance(extra,Exception):raise extra
                    closed_rows(extra,secondary,now)
                    extra=runner.history(symbol,secondary,extra)
                except Exception as exc:secondary_error=str(exc)[:240];extra=[]
                if cfg.strategy==SWEEP:
                    key=runner.strategy_fingerprint(cfg)
                    with connect(runner.history_path) as db:
                        saved=db.execute('SELECT payload FROM intrabar_observations WHERE symbol=? AND strategy=?',(symbol,key)).fetchone()
                        tracker=json.loads(saved[0]) if saved else None
                        if tracker and tracker.get('session') in ('hourly-cache-repaired','higher-cache-repaired'):raise ValueError('Repaired source history requires profile checkpoint recovery')
                        if secondary_error:packet,tracker=sweep_source_only(cfg,symbol,source,now,tracker,secondary_error)
                        else:packet,tracker=sweep_observation(cfg,symbol,source,extra,now,tracker)
                        db.execute('INSERT OR REPLACE INTO intrabar_observations VALUES(?,?,?)',(symbol,key,json.dumps(tracker,allow_nan=False)))
                else:packet=sma_observation(cfg,symbol,source,extra,now,secondary_error)
                observations[symbol]=packet
                statuses[symbol]=dict(status='degraded' if packet['source_errors'] else 'ok',bar=packet['time'],source_errors=packet['source_errors'])
            except Exception as exc:statuses[symbol]=dict(status='error',message=str(exc)[:240])
    if any(statuses.get(p['symbol'],{}).get('status')!='ok' for p in state['positions'] if not p.get('retained')):
        for packet in observations.values():packet['block_entries']=True
    runner.engine.market_cycle(cfg.model_dump(),observations)
    runner.health=dict(status='ok' if len(observations)==len(symbols) and all(v['status']=='ok' for v in statuses.values()) else 'degraded',
                       symbols=statuses,last_cycle=time.time(),note=NAMES[cfg.strategy]+'; experimental; closed signals; original exits retained')
