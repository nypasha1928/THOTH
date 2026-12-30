"""Reuse causal market replay on testnet prices, with a separate account engine."""
from .rejection_profiles import STRATEGIES as REJECTION_STRATEGIES

from .database import connect
from .staged_entry import STAGED_STRATEGIES,ORDER_BLOCK_STRATEGY,HOUR_GATE,TWO_DIRECTION,CLOSED_TWO_DIRECTION,TWO_DIRECTION_STRATEGIES,DELAYED_30M,DELAYED_STRATEGIES,RSI_STRATEGY
from .models import Settings,TestnetSettings
import sqlite3
import json
from pathlib import Path


class FeedAdapter:
    def __init__(self,supervisor):
        self.supervisor=supervisor
        self.path=supervisor.path
        self.volatility_cache={}
        self.volume_delta_data={}
        self.volume_delta_25_data={}
        self.history_recovery={}
        self.minute_history_recovery={}
        self.primary_history_recovery={}
        self.primary_frame_recovery={}

    def snapshot(self):
        state=self.supervisor.load()
        cfg=Settings(**{k:v for k,v in state['config'].items() if k in Settings.model_fields})
        cfg.automatic_paper=bool(state['management'] and self.supervisor.client)
        # The feed continues observing selected symbols during pauses to avoid
        # replaying signals that happened while entries were blocked.
        return dict(settings=cfg.model_dump(),status='running' if cfg.automatic_paper else 'paused',positions=[{'symbol':s,**({'retained':bool(o.get('retained_group')) and not getattr(self.supervisor,'_retained_view',False)} if cfg.strategy in ('combined_ob_sma_72h_cake_ena','ob_strength_72h_50','combined_ob1h_sma50200_30m', 'ob_strength_1h_60h','combined_sma_trend_30m','macd_daily_open_thursday','combined_sma_trend_15m','combined_sweep_choch_30m') else {})} for s,o in state['owned'].items()])

    def market_cycle(self,cfg,observations):
        cfg={**cfg,'automatic_paper':False}
        self.supervisor.apply_signals(cfg,observations)

    def take_volume_delta_25_sample(self,symbol):
        packet=self.volume_delta_25_data.get(symbol)
        if not packet or not packet.get('pending'):return None
        packet['pending']=False
        return packet

    def volume_delta_inputs(self,symbol,interval,bar):
        data=self.volume_delta_data.get(symbol)
        if not data or data['interval']!=interval or data['bar']!=bar:raise ValueError('Volume Delta lower-timeframe sample unavailable')
        return data['rows']

    def entry_delay_allowed(self,symbol):
        state=self.supervisor.load()
        from .account_risk import symbol_paused
        cfg=TestnetSettings(**state['config'])
        from .entry_schedule import reason as schedule_reason
        return bool(not state.get('schedule_exit',{}).get('active') and not schedule_reason(cfg,self.supervisor.clock()) and state['entries'] and state['status']=='running' and not state.get('flatten_reason')
            and symbol not in state.get('blocked_symbols',{})
            and not symbol_paused(state['risk'],symbol,cfg,self.supervisor.clock()))

    def begin_market_scan(self):
        # The supervisor's independent management loop continues monitoring risk
        # during the scan. Do not repeat account polling for every watched coin.
        with self.supervisor.lock:
            try:self.supervisor.monitor()
            except Exception as exc:self.supervisor._monitor_failure(exc)

    def market_observation(self,cfg,symbol,observation):
        self.supervisor.apply_signals({**cfg,'automatic_paper':False},
            {symbol:observation},monitor_account=False)

    def staged_armed_symbols(self):
        state=self.supervisor.load()
        if state['config']['strategy'] not in STAGED_STRATEGIES or state['config']['strategy'] in DELAYED_STRATEGIES or not state['management']:return []
        return [symbol for symbol in state['config']['symbols']
            if state.get('entry_gates',{}).get(symbol,{}).get('phase')=='armed' or (state['config']['strategy'] in (HOUR_GATE,*TWO_DIRECTION_STRATEGIES) and symbol in state['owned'])]

    def minute_hour_position_open(self,symbol):
        return symbol in self.supervisor.load()['owned']

    def staged_permission_epoch(self,symbol):
        return self.supervisor.load().get('entry_gates',{}).get(symbol,{}).get('arm_id',0)

    def staged_minute_inputs(self,symbol,interval='1'):
        """Read only when the runner is ready to evaluate this coin, not in prefetch."""
        if not self.supervisor.client:raise ValueError('Account is not connected')
        limit=60
        cfg=Settings(**{k:v for k,v in self.supervisor.load()['config'].items() if k in Settings.model_fields})
        if cfg.strategy in (HOUR_GATE,*TWO_DIRECTION_STRATEGIES,ORDER_BLOCK_STRATEGY,'order_block_intrabar','ob_sr_minute_hourly','order_block_sr_intrabar','order_block_sr_1h','order_block_sr_1h_inverted_close','order_block_sr_1h_close'):
            interval='5' if cfg.strategy==ORDER_BLOCK_STRATEGY else cfg.timeframe;limit=1000
            path=Path(self.path).with_suffix('.candles.sqlite')
            if path.exists():
                from .verification import strategy_fingerprint
                try:
                    with connect(f'file:{path}?mode=ro',uri=True) as db:
                        row=db.execute('SELECT stamp FROM order_block_checkpoints WHERE symbol=? AND strategy=?',(symbol,strategy_fingerprint(cfg))).fetchone()
                        if cfg.strategy==CLOSED_TWO_DIRECTION:
                            saved=db.execute('SELECT payload FROM intrabar_observations WHERE symbol=? AND strategy=?',(symbol,strategy_fingerprint(cfg)+':closed-source:1')).fetchone()
                            row=(json.loads(saved[0])['last_time'],) if saved else None
                        count=db.execute("SELECT COUNT(*) FROM candles WHERE symbol=? AND interval=?",(symbol,interval)).fetchone()[0]
                    if row and count>=(200 if cfg.strategy==ORDER_BLOCK_STRATEGY else max(14,2*cfg.pivot_long+1) if cfg.strategy in (HOUR_GATE,*TWO_DIRECTION_STRATEGIES,'ob_sr_minute_hourly','order_block_sr_intrabar','order_block_sr_1h','order_block_sr_1h_inverted_close','order_block_sr_1h_close') else 14):
                        from .timeframes import interval_seconds
                        limit=min(1000,max(60,int((self.supervisor.clock()-row[0])//interval_seconds(interval))+3))
                except sqlite3.OperationalError:pass
        rows=self.supervisor.client.candles(symbol,interval,limit=limit)
        if cfg.strategy in TWO_DIRECTION_STRATEGIES:
            from .history_backfill import recover
            rows,status=recover(Path(self.path).with_suffix('.candles.sqlite'),symbol,interval,rows,
                self.supervisor.client.candles,self.supervisor.clock(),self.minute_history_recovery.get(symbol))
            self.minute_history_recovery[symbol]={'interval':interval,**status}
        return rows

    def staged_history_recovery_status(self,symbol):
        return self.minute_history_recovery.get(symbol)

    def staged_history_limit(self,symbol,interval):
        """Bootstrap once, then refresh overlap plus any elapsed higher candles."""
        from .timeframes import interval_seconds
        path=Path(self.path).with_suffix('.candles.sqlite')
        if not path.exists():return 1000
        try:
            with connect(f'file:{path}?mode=ro',uri=True) as db:
                count,last=db.execute('SELECT COUNT(*),MAX(time) FROM candles WHERE symbol=? AND interval=?',(symbol,interval)).fetchone()
            if count<(401 if interval=='30' and self.supervisor.load()['config']['strategy'] in ('trend_major_pullback_30m_close','trend_major_breakout_30m_close') else 50) or last is None or last>self.supervisor.clock():return 1000
            return min(1000,max(3,int((self.supervisor.clock()-last)//interval_seconds(interval))+3))
        except sqlite3.OperationalError:return 1000

    def staged_primary_inputs(self,symbol,timeframe):
        if not self.supervisor.client:raise ValueError('Account is not connected')
        rows=self.supervisor.client.candles(symbol,timeframe,limit=self.staged_history_limit(symbol,timeframe))
        if timeframe in ('30','240','D'):
            from .history_backfill import recover,quarantine_interval,validate_higher,has_mixed_interval
            key=(symbol,timeframe);path=Path(self.path).with_suffix('.candles.sqlite');repair={}
            if timeframe in ('240','D'):
                validate_higher(rows,timeframe)
                if has_mixed_interval(path,symbol,timeframe):
                    # Download before quarantine: failed bootstrap leaves the
                    # original cache intact so restart cannot skip this step.
                    rows=self.supervisor.client.candles(symbol,timeframe,limit=1000)
                    validate_higher(rows,timeframe)
                    if not rows:raise ValueError('Clean replacement '+timeframe+' candles unavailable; cache preserved')
                    repair={**quarantine_interval(path,symbol,timeframe,self.supervisor.clock()),'replacement_downloaded_bars':len(rows)}
            rows,status=recover(path,symbol,timeframe,rows,self.supervisor.client.candles,self.supervisor.clock(),self.primary_frame_recovery.get(key))
            self.primary_frame_recovery[key]={**status,**repair};status=self.primary_frame_recovery[key]
            frames={tf:report for (coin,tf),report in list(self.primary_frame_recovery.items()) if coin==symbol and (tf=='30')==(timeframe=='30')}
            self.primary_history_recovery[symbol]={'interval':timeframe,**status,'active':any(report.get('active') for report in frames.values()),'frames':frames}
        return rows

    def volatility_inputs(self,symbol,now):
        from .volatility import measure
        boundary=int(now)//300*300
        cached=self.volatility_cache.get(symbol)
        if cached and cached.get('as_of')==boundary:return dict(cached)
        # Include the forming candle without shortening the closed ATR window.
        rows=self.supervisor.client.candles(symbol,'5',limit=306)
        proof=dict(measure(rows,now),symbol=symbol,timeframe='5')
        if proof.get('as_of')==boundary and proof.get('status') in ('low','normal','high'):
            self.volatility_cache[symbol]=proof
        return dict(proof)

    def closed_hour_inputs(self,symbol):
        """Repair real missing candles in bounded download work, never on the order path."""
        from .history_backfill import recover,quarantine_hourly,validate_hourly
        rows=self.supervisor.client.candles(symbol,'60',limit=self.staged_history_limit(symbol,'60'))
        validate_hourly(rows,'60')
        repair=quarantine_hourly(Path(self.path).with_suffix('.candles.sqlite'),symbol,self.supervisor.clock())
        rows,status=recover(Path(self.path).with_suffix('.candles.sqlite'),symbol,'60',rows,
            self.supervisor.client.candles,self.supervisor.clock(),self.history_recovery.get(symbol))
        self.history_recovery[symbol]={**status,**repair}
        return rows

    def history_recovery_status(self,symbol):
        return self.primary_history_recovery.get(symbol) or self.history_recovery.get(symbol)

    def daily_confirmation_inputs(self,symbol):
        return self.staged_primary_inputs(symbol,'D')

    def fetch(self,symbol,interval):
        if not self.supervisor.client:raise ValueError('Testnet is not connected')
        cfg=Settings(**{k:v for k,v in self.supervisor.load()['config'].items() if k in Settings.model_fields})
        if cfg.strategy in ('combined_sma_trend_30m','macd_daily_open_thursday','combined_sma_trend_15m','combined_sweep_choch_30m'):
            from .entry_profiles import CLOCKS,SWEEP
            allowed=(cfg.timeframe,CLOCKS[cfg.timeframe][0 if cfg.strategy==SWEEP else 1])
            if interval not in allowed:raise ValueError('Wrong entry profile source clock')
            from .history_backfill import recover
            path=Path(self.path).with_suffix('.candles.sqlite')
            required=max(cfg.entry_profile.slow,cfg.entry_profile.trend)+1
            count=0
            if path.exists():
                with connect(f'file:{path}?mode=ro',uri=True) as db:
                    if db.execute("SELECT 1 FROM sqlite_master WHERE name='candles'").fetchone():count=db.execute('SELECT COUNT(*) FROM candles WHERE symbol=? AND interval=?',(symbol,interval)).fetchone()[0]
            limit=1000 if count<required else self.staged_history_limit(symbol,interval)
            rows=self.supervisor.client.candles(symbol,interval,limit=limit)
            rows,status=recover(path,symbol,interval,rows,self.supervisor.client.candles,self.supervisor.clock())
            self.history_recovery[symbol]=status
            return rows
        if cfg.strategy in ('combined_ob1h_sma50200_30m', 'ob_strength_1h_60h','combined_ob_sma_72h_cake_ena','ob_strength_72h_50'):
            if interval=='60':return self.closed_hour_inputs(symbol)
            if interval=='30':return self.staged_primary_inputs(symbol,'30')
            raise ValueError('Combined strategy requires 1h and 30m feeds')
        if cfg.timeframe!=interval:raise ValueError('Strategy timeframe changed during download; waiting for next scan')
        if cfg.strategy in ('crypto_ob_strength_1h_all50_closeonly', 'crypto_ob_strength_1h_volatility5m', 'ob_strength_1h_standalone'):return self.closed_hour_inputs(symbol)
        if cfg.strategy in REJECTION_STRATEGIES:return self.staged_primary_inputs(symbol,'240')
        if cfg.strategy in ('order_block_sr_1h_inverted_close','order_block_sr_1h_close','order_block_sr_1h_early'):
            return self.closed_hour_inputs(symbol)
        if cfg.strategy in ('order_block_intrabar','ob_sr_minute_hourly','order_block_sr_intrabar','order_block_sr_1h'):return self.staged_minute_inputs(symbol,cfg.timeframe)
        if cfg.strategy in ('sr_volume_intrabar','sr_4h_daily_unfiltered'):
            primary={};received={}
            for timeframe in ('240','D'):
                try:
                    primary[timeframe]=self.staged_primary_inputs(symbol,timeframe)
                    received[timeframe]=self.supervisor.clock()
                except Exception as exc:primary[timeframe]=exc
            return dict(primary=primary,sample_received_at=self.supervisor.clock(),primary_received_at=received)
        if cfg.strategy=='major_pullback_30m_intrabar':
            primary=self.staged_primary_inputs(symbol,'30');source_received=self.supervisor.clock()
            lower=self.supervisor.client.candles(symbol,'15',limit=3)
            return dict(primary={'30':primary},confirmation_15=lower,sample_received_at=min(source_received,self.supervisor.clock()))
        if cfg.strategy in ('trend_major_pullback_30m_close','trend_major_breakout_30m_close'):
            return dict(primary={'30':self.staged_primary_inputs(symbol,'30')},sample_received_at=self.supervisor.clock())
        if cfg.strategy in DELAYED_STRATEGIES:
            return dict(primary={'30':self.staged_primary_inputs(symbol,'30')},sample_received_at=self.supervisor.clock())
        if cfg.strategy in TWO_DIRECTION_STRATEGIES:
            primary={}
            frame='30' if cfg.strategy==CLOSED_TWO_DIRECTION else '60'
            try:primary[frame]=self.staged_primary_inputs(symbol,frame)
            except Exception as exc:primary[frame]=exc
            return dict(primary=primary,minute_not_needed=True,minute_on_demand=False,sample_received_at=self.supervisor.clock())
        if cfg.strategy in STAGED_STRATEGIES:
            gate=self.supervisor.load().get('entry_gates',{}).get(symbol,{})
            armed=gate.get('phase')=='armed' or (cfg.strategy in (HOUR_GATE,*TWO_DIRECTION_STRATEGIES) and symbol in self.supervisor.load()['owned'])
            packet=dict(primary={},minute_on_demand=armed,minute_not_needed=not armed,refresh_primary=True)
            needs_primary=gate.get('phase')!='armed' and (cfg.strategy in (HOUR_GATE,*TWO_DIRECTION_STRATEGIES) or self.supervisor.clock()>=(gate.get('cooldown_until') or 0))
            if needs_primary:
                for timeframe in (('60',) if cfg.strategy in (HOUR_GATE,*TWO_DIRECTION_STRATEGIES) else ('240','D')):
                    try:packet['primary'][timeframe]=self.staged_primary_inputs(symbol,timeframe)
                    except Exception as exc:packet['primary'][timeframe]=exc
            return packet
        rows=self.supervisor.client.candles(symbol,interval,limit=60) if cfg.strategy in ('volume_delta_intrabar','volume_delta_1h_midpoint','volume_delta_1h_midpoint_sma7_exit','volume_delta_1h_windows_sma7_14_exit','volume_delta_1h_windows_no_sma_exit','sma_7_50_intrabar') else self.supervisor.client.candles(symbol,interval)
        if cfg.strategy in ('volume_delta_1h_windows_sma7_14_exit','volume_delta_1h_windows_no_sma_exit'):
            from .volume_delta_windows import window_start
            lower=self.supervisor.client.candles(symbol,'1',limit=61) if window_start(self.supervisor.clock()) is not None else []
            self.volume_delta_data[symbol]=dict(interval=interval,bar=rows[-1]['time'],rows=lower)
            return rows
        if cfg.strategy in ('volume_delta_1h_midpoint','volume_delta_1h_midpoint_sma7_exit'):
            from .volume_delta_midpoint import window
            observer=getattr(self,'volume_delta_comparison',None)
            if observer is not None and observer.enabled:
                from .volume_delta_comparison import early_window
                from .verification import strategy_fingerprint
                identity=(rows[-1]['time'],strategy_fingerprint(cfg))
                previous=self.volume_delta_25_data.get(symbol,{})
                if early_window(self.supervisor.clock()) and previous.get('identity')!=identity:
                    try:early_lower=self.supervisor.client.candles(symbol,'1',limit=32);error=None
                    except Exception as exc:early_lower=[];error=type(exc).__name__+': observation minute data unavailable'
                    self.volume_delta_25_data[symbol]=dict(identity=identity,pending=True,rows=rows,lower=early_lower,observed_at=self.supervisor.clock(),error=error)
            lower=self.supervisor.client.candles(symbol,'1',limit=32) if window(self.supervisor.clock()) else []
            self.volume_delta_data[symbol]=dict(interval=interval,bar=rows[-1]['time'],rows=lower)
            return rows
        if cfg.strategy=='volume_delta_intrabar':
            from .volume_delta import lower_inputs
            lower=lower_inputs(self.supervisor.client.candles,symbol,interval,rows,self.supervisor.clock(),self.volume_delta_data.get(symbol,{}).get('rows',[]))
            self.volume_delta_data[symbol]=dict(interval=interval,bar=rows[-1]['time'],rows=lower)
            return rows
        if cfg.strategy!='rsi_hourly_intrabar' or not cfg.rsi.ml_signals or cfg.rsi.calculation_mode!='corrected':return rows
        required=cfg.rsi.max_data+cfg.rsi.rsi_length+6*cfg.rsi.smooth_period+2
        path=str(Path(self.path).with_suffix('.candles.sqlite'))
        with connect(path) as db:
            stored=[r[0] for r in db.execute('SELECT time FROM candles WHERE symbol=? AND interval=?',(symbol,interval))]
        known=set(stored)|{row['time'] for row in rows}
        if len(known)>=required:return rows
        merged={row['time']:row for row in rows}
        # Initial bootstrap only; later cycles reuse the durable history/checkpoint.
        for _ in range(4):
            if len(known)>=required or not merged:break
            oldest=min(known)
            older=self.supervisor.client.candles(symbol,interval,limit=1000,end=oldest*1000-1)
            new=[row for row in older if row['time']<oldest]
            if not new:break
            merged.update((row['time'],row) for row in new);known.update(row['time'] for row in new)
        return sorted(merged.values(),key=lambda row:row['time'])
