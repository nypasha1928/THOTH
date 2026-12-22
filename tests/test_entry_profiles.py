"""Experimental presets: causal evidence, immutable ownership, recovery; fake exchange only."""
import json,random,tempfile,unittest
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import patch
from thoth.models import Settings,TestnetSettings
from thoth.entry_profiles import *
from thoth.testnet import TestnetSupervisor
from thoth.retained_management import signal_settings,RetainedView
from test_testnet import Exchange

NOW=datetime(2026,12,16,12,tzinfo=ZoneInfo('America/New_York')).timestamp()+5

def rows(interval,values,now):
    step=interval_seconds(interval);end=int(now)//step*step
    return [dict(time=end-(len(values)-i)*step,open=v,high=v+.01,low=v-.01,close=v,volume=1.) for i,v in enumerate(values)]

def sma_packet(cfg,now=NOW,side='Long',symbol='ETHUSDT',aligned=True):
    v=[101.]*150+[99.]*50+[1000.]
    if side=='Short':v=[1100-x for x in v]
    h=[100+i*.01 for i in range(201)]
    if (side=='Short')==aligned:h=[103-i*.01 for i in range(201)]
    return sma_observation(cfg,symbol,rows(cfg.timeframe,v,now),rows(CLOCKS[cfg.timeframe][1],h,now),now)

@lru_cache(maxsize=1)
def sweep_fixture():
    rng=random.Random(19);price=100.;minute=[];start=int(NOW)//86400*86400
    for i in range(18000):
        previous=price;price+=rng.gauss(0,.15)
        minute.append(dict(time=start+i*60,open=previous,high=max(previous,price)+.1,low=min(previous,price)-.1,close=price,volume=1.))
    def aggregate(step):
        return [dict(time=minute[i]['time'],open=minute[i]['open'],high=max(r['high'] for r in minute[i:i+step]),low=min(r['low'] for r in minute[i:i+step]),close=minute[i+step-1]['close'],volume=step) for i in range(0,len(minute)-step+1,step)]
    source=aggregate(30);lower=aggregate(5);cfg=apply_preset(TestnetSettings(strategy=SWEEP,symbols=['ETHUSDT']))
    found=[];original=rejection
    def record(row,level,side):
        result=original(row,level,side)
        if result:found.append((row['time']+300,side))
        return result
    with patch('thoth.entry_profiles.rejection',side_effect=record):sweep_observation(cfg,'ETHUSDT',source,lower,minute[-1]['time']+65)
    selected=next((x for x in found if not schedule_block(x[0]+5)),None)
    assert selected, 'Synthetic fixture must produce a scheduled sweep retest'
    stamp,side=selected;now=stamp+5
    source=[r for r in source if r['time']+1800<=stamp];lower=[r for r in lower if r['time']+300<=stamp]
    packet,track=sweep_observation(cfg,'ETHUSDT',source,lower,now)
    assert packet['entry_side']==side
    return cfg,source,lower,now,packet,track

class Rules(unittest.TestCase):
    def test_defaults_and_edits_survive_normalization(self):
        for strategy in STRATEGIES:
            cfg=apply_preset(TestnetSettings(strategy=strategy,symbols=['ETHUSDT'],daily_loss_pct=41,leverage=18))
            self.assertEqual(cfg.timeframe,'15' if strategy==SMA15 else '30')
            self.assertEqual((cfg.position_value,cfg.stop_dollars,cfg.max_positions),(50,.5,10))
            changed=TestnetSettings(**{**cfg.model_dump(),'position_value':75,'stop_dollars':.75,'timeframe':'60',
                'entry_profile':{**parameters(cfg),'fast':20,'slow':100,'trend':100,'sweep_bars':9,'schedule_enabled':False}})
            self.assertEqual(apply_preset(changed),changed)
            self.assertEqual((changed.leverage,changed.daily_loss_pct),(18,41))
    def test_invalid_parameters_and_timeframes_fail(self):
        cfg=apply_preset(Settings(strategy=SMA30,symbols=['ETHUSDT']))
        for change in ({'fast':200},{'pivot_bars':0},{'expiry_bars':100}):
            with self.assertRaises(ValueError):Settings(**{**cfg.model_dump(),'entry_profile':{**parameters(cfg),**change}})
        with self.assertRaises(ValueError):Settings(**{**cfg.model_dump(),'timeframe':'D'})
    def test_sma_entry_and_exit_permission_are_independent(self):
        for strategy in (SMA15,SMA30):
            cfg=apply_preset(Settings(strategy=strategy,symbols=['ETHUSDT']))
            p=sma_packet(cfg);validate(cfg,'ETHUSDT','Long',p['entry_context'],NOW)
            p=sma_packet(cfg,aligned=False)
            self.assertIsNone(p['entry_side']);validate(cfg,'ETHUSDT','Long',p['entry_context'],NOW,exit=True)
            with self.assertRaises(ValueError):validate(cfg,'ETHUSDT','Long',p['entry_context'],NOW)
            with self.assertRaises(ValueError):validate(cfg,'SOLUSDT','Long',p['entry_context'],NOW,exit=True)
    def test_sma_freshness_and_forming_exclusion(self):
        cfg=apply_preset(Settings(strategy=SMA30,symbols=['ETHUSDT']));p=sma_packet(cfg)
        with self.assertRaises(ValueError):validate(cfg,'ETHUSDT','Long',p['entry_context'],NOW+91)
        validate(cfg,'ETHUSDT','Long',p['entry_context'],NOW+91,exit=True)
        source=rows('30',[100.]*201,NOW);source.append(dict(time=int(NOW)//1800*1800,open=1000.,high=1001.,low=999.,close=1000.,volume=1))
        packet=sma_observation(cfg,'ETHUSDT',source,rows('60',[100+i*.01 for i in range(201)],NOW),NOW)
        self.assertIsNone(packet['entry_side'])
    def test_higher_feed_failure_keeps_raw_exit(self):
        cfg=apply_preset(Settings(strategy=SMA30,symbols=['ETHUSDT']))
        packet=sma_observation(cfg,'ETHUSDT',rows('30',[101.]*150+[99.]*50+[1000.],NOW),[],NOW,'fixture outage')
        self.assertIsNone(packet['entry_side']);self.assertEqual(packet['exit_side'],'Long')
        validate(cfg,'ETHUSDT','Long',packet['entry_context'],NOW,exit=True)
    def test_sweep_proof_and_checkpoint_do_not_replay_retest(self):
        cfg,src,low,now,packet,track=deepcopy(sweep_fixture())
        validate(cfg,'ETHUSDT',packet['entry_side'],packet['entry_context'],now)
        repeated,again=sweep_observation(cfg,'ETHUSDT',src,low,now,json.loads(json.dumps(track)))
        self.assertIsNone(repeated['entry_side']);self.assertEqual(again,track)
        self.assertLessEqual(len(track['detector']['bars']),6)
        broken=deepcopy(packet['entry_context']);broken['entry_profile']['entry_proof']['confirmation']['close']=1
        with self.assertRaises(ValueError):validate(cfg,'ETHUSDT',packet['entry_side'],broken,now)
    def test_structure_prefix_recovery_matches_continuous(self):
        cfg,src,*_=deepcopy(sweep_fixture());machine=StructureState();a=[]
        for row in src:
            a.append(machine.step(row));machine=StructureState(checkpoint=json.loads(json.dumps(machine.checkpoint())))
        other=StructureState();self.assertEqual(a,[other.step(row) for row in src])
    def test_schedule_can_be_explicitly_disabled(self):
        now=datetime(2026,12,21,12,tzinfo=ZoneInfo('America/New_York')).timestamp()+5
        cfg=apply_preset(Settings(strategy=SMA30,symbols=['ETHUSDT']));p=sma_packet(cfg,now)
        self.assertIsNone(ordered(cfg,{'ETHUSDT':p},{},now)['ETHUSDT']['signal'])
        changed=Settings(**{**cfg.model_dump(),'entry_profile':{**parameters(cfg),'schedule_enabled':False}})
        self.assertEqual(ordered(changed,{'ETHUSDT':sma_packet(changed,now)},{},now)['ETHUSDT']['signal'],'Long')

class Execution(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'live.sqlite';self.now=[NOW]
        self.exchange=Exchange(lambda:self.now[0]);self.live=self.create()
        self.live.configure(TestnetSettings(strategy=SMA30,symbols=['ETHUSDT','SOLUSDT'],dedicated_account=True,daily_loss_pct=90,consecutive_losses=99))
        self.live.activate(self.live.confirmation);self.seed()
    def tearDown(self):self.tmp.cleanup()
    def create(self):return TestnetSupervisor(self.path,enabled=True,password_configured=True,client_factory=lambda *a,**k:self.exchange,credentials=lambda:('fixture','fixture'),clock=lambda:self.now[0])
    def cfg(self):return TestnetSettings(**self.live.state['config'])
    def send(self,p):self.live.apply_signals(signal_settings(self.live.state['config']),p)
    def seed(self):
        p=sma_packet(self.cfg(),self.now[0]);p['time']-=1800;p['entry_side']=p['exit_side']=None
        self.send({'ETHUSDT':p,'SOLUSDT':deepcopy(p)})
    def enter(self):
        self.send({'ETHUSDT':sma_packet(self.cfg(),self.now[0])})
        self.assertEqual(len(self.exchange.orders),1,self.live.snapshot()['events']);link=next(iter(self.exchange.orders));self.exchange.fill(link);self.live.monitor();return link
    def test_default_fill_stop_trailing_and_journal_source(self):
        self.enter();o=self.live.state['owned']['ETHUSDT']
        self.assertEqual(float(o['stop_dollars']),.5);self.assertEqual(o['coin_trailing_config']['activation'],2)
        self.assertEqual(o['entry_profile']['identity']['strategy'],SMA30)
        self.exchange.prices['ETHUSDT']=104.02;self.live.monitor();self.assertTrue(o['coin_pnl_trailing']['active'])
    def test_opposite_exit_while_paused_and_higher_permission_blocked(self):
        self.enter();self.live.pause();self.now[0]+=1800
        self.send({'ETHUSDT':sma_packet(self.cfg(),self.now[0],'Short',aligned=False)})
        self.assertEqual(sum(bool(o.get('reduceOnly')) for o in self.exchange.orders.values()),1)
        self.assertFalse(self.live.state['reversals'])
    def test_signal_parameter_change_pins_original_position(self):
        link=self.enter();self.live.pause();before=deepcopy(self.exchange.active);old=deepcopy(self.live.state['config'])
        cfg={**old,'entry_profile':{**old['entry_profile'],'fast':20}}
        self.live.configure(TestnetSettings(**cfg));o=self.live.state['owned']['ETHUSDT']
        self.assertEqual(o['link'],link);self.assertEqual(self.exchange.active,before)
        self.assertEqual(o['management_config']['entry_profile']['fast'],50)
        view=RetainedView(self.live,o['retained_group']);self.now[0]+=1800
        view.apply_signals(signal_settings(view.state['config']),{'ETHUSDT':sma_packet(TestnetSettings(**view.state['config']),self.now[0],'Short',aligned=False)})
        self.assertEqual(sum(bool(x.get('reduceOnly')) for x in self.exchange.orders.values()),1)
    def test_switch_away_keeps_position_and_margin(self):
        link=self.enter();self.live.pause();before=deepcopy(self.exchange.active)
        self.live.configure(TestnetSettings(**{**self.live.state['config'],'strategy':'sr_breakout','symbols':['SOLUSDT'],'retain_open_positions':False}))
        self.assertEqual(self.exchange.active,before);self.assertEqual(self.live.state['owned']['ETHUSDT']['link'],link)
        self.assertIn('retained_group',self.live.state['owned']['ETHUSDT'])
    def test_restart_and_readoption_preserve_proof_and_trailing(self):
        link=self.enter();old=deepcopy(self.live.state['owned']['ETHUSDT']);self.live.state['owned'].clear();self.live.save()
        self.live=self.create();self.assertFalse(self.live.state['entries']);self.live.activate(self.live.confirmation);self.live.monitor()
        o=self.live.state['owned']['ETHUSDT'];self.assertEqual(o['link'],link);self.assertEqual(o['entry_profile'],old['entry_profile'])
        self.assertEqual(o['coin_trailing_config'],old['coin_trailing_config'])
    def test_sweep_retest_submits_one_protected_order_and_keeps_proof(self):
        cfg,src,low,now,packet,tracker=deepcopy(sweep_fixture())
        self.live.pause();self.now[0]=now
        self.live.configure(TestnetSettings(**{**cfg.model_dump(),'dedicated_account':True,'daily_loss_pct':90,'consecutive_losses':99}))
        self.live.establish_baseline();self.live.activate(self.live.confirmation)
        baseline=deepcopy(packet);baseline.update(time=packet['time']-300,entry_side=None,exit_side=None)
        self.send({'ETHUSDT':baseline});self.send({'ETHUSDT':packet})
        self.assertEqual(len(self.exchange.orders),1,self.live.snapshot()['events'])
        link=next(iter(self.exchange.orders));self.exchange.fill(link);self.live.monitor()
        owner=self.live.state['owned']['ETHUSDT']
        self.assertTrue(owner['protection_confirmed']);self.assertEqual(float(owner['stop_dollars']),.5)
        self.assertEqual(owner['entry_profile']['setup_id'],packet['entry_context']['entry_profile']['setup_id'])
        self.send({'ETHUSDT':packet});self.assertEqual(len(self.exchange.orders),1)

    def test_same_setup_cannot_submit_twice(self):
        self.enter();self.live.state['owned'].clear();self.exchange.active.clear();self.live.save()
        self.live._entry('ETHUSDT','Long',int(NOW)//1800*1800,'new-identity',self.cfg(),sma_packet(self.cfg())['entry_context'])
        self.assertEqual(len(self.exchange.orders),1)

class Worker(unittest.TestCase):
    def setUp(self):
        from types import SimpleNamespace
        from thoth.runner import Runner
        self.tmp=tempfile.TemporaryDirectory();self.calls=[];self.packets=[]
        self.engine=SimpleNamespace(path=Path(self.tmp.name)/'live.sqlite',market_cycle=lambda cfg,p:self.packets.append(p))
        self.runner=Runner(self.engine,fetch=self.fetch)
        self.cfg=apply_preset(Settings(strategy=SMA30,symbols=['ETHUSDT']))
        self.source=rows('30',[101.]*150+[99.]*50+[1000.],NOW)
        self.higher=rows('60',[100+i*.01 for i in range(201)],NOW)
    def tearDown(self):self.tmp.cleanup()
    def fetch(self,symbol,interval):
        self.calls.append((symbol,interval));return self.source if interval=='30' else self.higher
    def run_cycle(self,positions=None):
        from thoth.entry_profile_runner import cycle
        with patch('thoth.entry_profile_runner.time.time',return_value=NOW):cycle(self.runner,self.cfg,{'positions':positions or []},paced=False)
    def test_two_clocks_and_retained_foreign_symbol_excluded(self):
        self.run_cycle([{'symbol':'SOLUSDT','retained':True}])
        self.assertEqual(self.calls,[('ETHUSDT','30'),('ETHUSDT','60')])
        self.assertEqual(self.packets[-1]['ETHUSDT']['entry_side'],'Long')
        self.assertEqual(self.runner.health['status'],'ok')
    def test_bad_higher_clock_preserves_raw_exit_and_blocks_entries(self):
        self.higher=self.higher[:-1];self.run_cycle([{'symbol':'ETHUSDT'}])
        p=self.packets[-1]['ETHUSDT'];self.assertEqual(p['exit_side'],'Long')
        self.assertIsNone(p['entry_side']);self.assertTrue(p['block_entries'])
        self.assertEqual(self.runner.health['status'],'degraded')
    def test_gapped_source_is_rejected(self):
        self.source.pop(30);self.run_cycle()
        self.assertEqual(self.packets[-1],{});self.assertEqual(self.runner.health['status'],'degraded')
    def test_sweep_checkpoint_durable_without_replayed_retest(self):
        from thoth.runner import Runner
        from thoth.entry_profile_runner import cycle
        cfg,src,low,now,packet,tracker=deepcopy(sweep_fixture())
        def fetch(symbol,interval):return src if interval=='30' else low
        for _ in range(2):
            runner=Runner(self.engine,fetch=fetch)
            with patch('thoth.entry_profile_runner.time.time',return_value=now):cycle(runner,cfg,{'positions':[]},paced=False)
        self.assertEqual(self.packets[-2]['ETHUSDT']['entry_side'],packet['entry_side'])
        self.assertIsNone(self.packets[-1]['ETHUSDT']['entry_side'])
    def test_confirmation_outage_discards_pending_entry_not_structure(self):
        cfg,src,low,now,packet,tracker=deepcopy(sweep_fixture())
        degraded,new=sweep_source_only(cfg,'ETHUSDT',src,now,tracker)
        self.assertIsNone(degraded['entry_side']);self.assertIsNone(new['armed'])
        self.assertEqual(new['detector'],tracker['detector'])
        replay,_=sweep_observation(cfg,'ETHUSDT',src,low,now,new)
        self.assertIsNone(replay['entry_side'])
    def test_decision_clock_cannot_be_forged(self):
        packet=sma_packet(self.cfg);packet['entry_context']['entry_profile']['closed_at']+=1
        with self.assertRaises(ValueError):validate(self.cfg,'ETHUSDT','Long',packet['entry_context'],NOW)
    def test_feed_bootstraps_full_sma_history_before_incremental_refresh(self):
        from types import SimpleNamespace
        from thoth.testnet_feed import FeedAdapter
        calls=[]
        def candles(symbol,interval,limit=1000,**kwargs):calls.append((interval,limit));return self.source
        service=SimpleNamespace(path=self.engine.path,load=lambda:{'config':self.cfg.model_dump()},clock=lambda:NOW,client=SimpleNamespace(candles=candles))
        adapter=FeedAdapter(service)
        self.runner.history('ETHUSDT','30',self.source[-150:])
        with patch('thoth.history_backfill.recover',side_effect=lambda path,symbol,interval,rows,*a:(rows,{})):
            adapter.fetch('ETHUSDT','30');self.assertEqual(calls[-1],('30',1000))
            self.runner.history('ETHUSDT','30',self.source)
            adapter.fetch('ETHUSDT','30');self.assertLess(calls[-1][1],10)
            with self.assertRaises(ValueError):adapter.fetch('ETHUSDT','5')

    def test_missing_confirmation_bridge_discards_entry_and_advances_raw_source(self):
        cfg,src,low,now,packet,tracker=deepcopy(sweep_fixture())
        tracker['last_lower']-=600
        result,track=sweep_observation(cfg,'ETHUSDT',src,low[-1:],now,tracker)
        self.assertIsNone(result['entry_side']);self.assertTrue(result['source_errors'])
        self.assertIsNone(track['armed']);self.assertEqual(track['last_lower'],int(now)//300*300)
