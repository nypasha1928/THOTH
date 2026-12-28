"""Exit-only strategy sessions for positions retained across an entry-profile switch.

The account supervisor remains the sole order owner and risk manager. Session
views cannot submit entries or replace account settings. Their native signal
processing can request only an ownership-checked reduce-only close.
"""
from copy import deepcopy
import hashlib
import json
import threading
from .models import Settings, TestnetSettings
from .testnet import TestnetSupervisor

RUNTIME_KEYS=('cursors','entry_gates','delayed_30m','early_entry_windows',
              'sr_volume_entry_windows','minute_hour_entries')
ACCOUNT_FIELDS=('daily_loss_pct','daily_resume_automatic','portfolio_loss_enabled','portfolio_loss_pct',
 'portfolio_loss_basis','loss_streak_scope','consecutive_losses','pause_minutes',
 'pnl_trailing_enabled','pnl_trailing_activation_dollars','pnl_trailing_drop_dollars','pnl_trailing_close_scope','pnl_trailing_min_gain_percent','pnl_trailing_fee_bps','pnl_trailing_slippage_bps',
 'equity_trailing_resume_automatic','daily_equity_trailing_enabled','daily_equity_trailing_drop_dollars',
 'three_day_equity_trailing_enabled','three_day_equity_trailing_drop_dollars',
 'weekly_equity_trailing_enabled','weekly_equity_trailing_drop_dollars')

def signal_settings(config):
    cfg=Settings(**{k:v for k,v in config.items() if k in Settings.model_fields}).model_dump()
    cfg['automatic_paper']=False
    return cfg

def namespace(config):
    return hashlib.sha256(json.dumps(signal_settings(config),sort_keys=True).encode()).hexdigest()[:16]

def owner_settings(owner, fallback):
    if owner.get('retained_group') and owner.get('management_config'):
        return TestnetSettings(**owner['management_config'])
    return fallback

def pin(supervisor, config):
    """Called under the account lock after protection/journal preflight."""
    groups=supervisor.state.setdefault('retained_management',{})
    candidates=[o for o in supervisor.state['owned'].values() if not o.get('retained_group')]
    if not candidates:return
    key=next((k for k,g in groups.items() if g['config']==config),None)
    if key is None:
        material=json.dumps(config,sort_keys=True)+'|'+','.join(sorted(o['link'] for o in candidates))
        key=hashlib.sha256(material.encode()).hexdigest()[:16]
    if key not in groups:
        groups[key]=dict(config=deepcopy(config),namespace=namespace(config),
            runtime={k:deepcopy(supervisor.state.get(k,{})) for k in RUNTIME_KEYS},
            created_at=supervisor.clock(),health={'status':'pending','last_cycle':None})
    # Joining an existing session must not replay candles already consumed by
    # the active strategy for newly retained symbols.
    runtime=groups[key]['runtime']
    joining={s for s,o in supervisor.state['owned'].items() if not o.get('retained_group')}
    for name in RUNTIME_KEYS:
        source=supervisor.state.get(name,{})
        target=runtime.setdefault(name,{})
        if name=='cursors':
            prefix=groups[key]['namespace']+':'
            for k,value in source.items():
                if any(k==prefix+s or k.startswith(prefix+s+':') for s in joining):target[k]=deepcopy(value)
        else:
            for symbol in joining:
                if symbol in source:target[symbol]=deepcopy(source[symbol])
    for owner in candidates:
        owner['retained_group']=key
        owner['management_config']=deepcopy(config)
    supervisor.event('Strategy switch: existing positions retain '+config['strategy']+
                     ' exit rules and protection; new strategy applies to new entries only')


def seed_indicator_state(path,session,symbols):
    """Share fact candles, but isolate all stateful detector/price trackers.

    Copy existing checkpoints and the latest analysis so a retained profile can
    continue without colliding with a later selection of that same profile.
    """
    from .database import connect
    if not symbols:return
    quote=lambda value:'"'+value.replace('"','""')+'"'
    with connect(path) as db:
        tables=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        for table in tables:
            cols=[r[1] for r in db.execute('PRAGMA table_info('+quote(table)+')')]
            if 'symbol' not in cols or 'strategy' not in cols:continue
            names=','.join(quote(c) for c in cols)
            expressions=','.join("substr(strategy,1,64)||':retained:'||?||substr(strategy,65)" if c=='strategy' else quote(c) for c in cols)
            where="symbol IN ("+','.join('?' for _ in symbols)+") AND length(strategy)>=64 AND instr(strategy,':retained:')=0"
            source=quote(table)
            if table=='analyses':
                source='(SELECT *,row_number() OVER (PARTITION BY symbol,interval,strategy,source ORDER BY stamp DESC) AS retained_rank FROM '+source+')'
                where+=' AND retained_rank=1'
            db.execute('INSERT OR IGNORE INTO '+quote(table)+' ('+names+') SELECT '+expressions+' FROM '+source+' WHERE '+where,[session,*symbols])

class RetainedView(TestnetSupervisor):
    """Reuse native exits/gates without constructing a second account engine."""
    def __init__(self,root,key):
        self.root=root;self.key=key;self.path=root.path;self.clock=root.clock
        self.lock=root.lock;self.environment=root.environment;self.label=root.label
        self._retained_view=True
        self.refresh()

    def refresh(self):
        self.client=self.root.client;self.journal=self.root.journal
        group=self.root.state.get('retained_management',{}).get(self.key)
        if not group:raise ValueError('Retained strategy session no longer exists')
        owned={s:o for s,o in self.root.state['owned'].items() if o.get('retained_group')==self.key}
        config=deepcopy(group['config']);config['symbols']=sorted(owned)
        # Never construct a profile with no positions or allow a stale worker
        # to act on a coin that has since been adopted under a different owner.
        if not owned:raise ValueError('Retained strategy has no positions')
        config=TestnetSettings(**config).model_dump()
        self._signal_namespace=group['namespace']
        self.state={**self.root.state,**deepcopy(group['runtime']),
            'config':config,'owned':owned,'entries':False,'pending_signals':{},'reversals':{},
            'last_monitor':self.clock()}
        return self.state

    def load(self):
        with self.root.lock:
            self.root.state=self.root.load()
            return self.refresh()

    def save(self,state=None):
        group=self.root.state.get('retained_management',{}).get(self.key)
        if not group:return
        source=state or self.state
        group['runtime']={k:deepcopy(source.get(k,{})) for k in RUNTIME_KEYS}
        # pending_signals/reversals are intentionally never transferred.
        self.root.save()

    def event(self,message):self.root.event('Retained '+self.state['config']['strategy']+': '+message)
    def monitor(self):self.state['last_monitor']=self.clock()
    def _entry(self,*args,**kwargs):raise RuntimeError('Retained strategy sessions are exit-only')
    def configure(self,*args,**kwargs):raise RuntimeError('Configure the account supervisor, not a retained session')
    def activate(self,*args,**kwargs):raise RuntimeError('Retained sessions cannot activate entries')
    def _cancel_entries(self):raise RuntimeError('Retained sessions cannot cancel the entry profile orders')
    def _monitor_failure(self,exc):self.root._monitor_failure(exc)
    def _reversal_block_reason(self,symbol):
        owner=self.root.state['owned'].get(symbol)
        return 'Retained position closing' if (not owner or owner.get('close_link') or self.root.state.get('flatten_reason')) else None
    def positions(self):return self.root.positions()
    def _close(self,symbol,position,reason):
        current=self.root.state['owned'].get(symbol);expected=self.state['owned'].get(symbol)
        if (not current or not expected or current.get('retained_group')!=self.key
                or current['link']!=expected['link']):raise ValueError('Retained position identity changed')
        self.root.state['pending_signals'].pop(symbol,None);self.root.state['reversals'].pop(symbol,None)
        self.root._close(symbol,position,reason)

    def apply_signals(self,cfg,observations,*,monitor_account=True):
        with self.root.lock:
            self.root.state=self.root.load()
            if not self.root.state['management'] or not self.root.client:return
            self.refresh()
            valid={s:o for s,o in observations.items() if s in self.state['owned']}
            if not valid:return
            super().apply_signals(cfg,valid,monitor_account=False)
            self.save()

    def release_delayed(self):
        with self.root.lock:
            self.root.state=self.root.load();self.refresh()
            self._release_delayed_30m(TestnetSettings(**self.state['config']))
            self.save()

class RetainedManager:
    def __init__(self,root):
        self.root=root;self.sessions={};self.stop_event=threading.Event();self.thread=None
        self.health={'status':'idle','last_cycle':None};root.retained_worker_health=self.health
    def cycle(self):
        from .testnet_feed import FeedAdapter
        from .runner import Runner
        class ExitFeed(FeedAdapter):
            def entry_delay_allowed(self,symbol):
                state=self.supervisor.load();owner=state['owned'].get(symbol)
                return bool(state['management'] and owner and not owner.get('close_link') and not state.get('flatten_reason'))
        with self.root.lock:
            self.root.state=self.root.load()
            active={o['retained_group'] for o in self.root.state['owned'].values() if o.get('retained_group')}
            for key in list(self.root.state.setdefault('retained_management',{})):
                if key not in active:self.root.state['retained_management'].pop(key)
            self.root.save()
            ready=bool(self.root.state['management'] and self.root.client)
        for key in list(self.sessions):
            if key not in active:
                self.sessions.pop(key)[2].stop()
        if not ready:return
        for key in sorted(active):
            if self.stop_event.is_set():break
            try:
                if key not in self.sessions:
                    view=RetainedView(self.root,key);adapter=ExitFeed(view)
                    runner=Runner(adapter,fetch=adapter.fetch);runner.management_session=key
                    runner.confirmation_runner=Runner(adapter,fetch=adapter.fetch,confirmation_only=True)
                    runner.confirmation_runner.management_session=key
                    seed_indicator_state(runner.history_path,key,list(view.state['owned']))
                    self.sessions[key]=(view,adapter,runner)
                view,adapter,runner=self.sessions[key]
                view.release_delayed()
                runner.cycle(paced=True)
                runner.confirmation_runner.cycle()
                health=deepcopy(runner.health)
                health['priority_minute_checks']=deepcopy(runner.confirmation_runner.health)
            except Exception as exc:
                health=dict(status='degraded',error=type(exc).__name__+': '+str(exc)[:300],last_cycle=self.root.clock())
            with self.root.lock:
                self.root.state=self.root.load()
                group=self.root.state.get('retained_management',{}).get(key)
                if group:group['health']=health;self.root.save()
    def run(self):
        while not self.stop_event.is_set():
            try:
                self.cycle();self.health.update(status='running',last_cycle=self.root.clock(),error=None)
            except Exception as exc:
                self.health.update(status='degraded',last_cycle=self.root.clock(),error=type(exc).__name__+': '+str(exc)[:300])
            self.stop_event.wait(5)
    def start(self):
        self.thread=threading.Thread(target=self.run,name='thoth-retained-exits',daemon=True);self.thread.start()
    def stop(self):
        self.stop_event.set()
        if self.thread:self.thread.join(timeout=30)
        for view,adapter,runner in self.sessions.values():runner.stop()
