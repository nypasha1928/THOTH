"""Synthetic transport only: source arbitration, execution ownership and handover."""
import tempfile,unittest
from pathlib import Path
from copy import deepcopy
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from thoth.models import Settings,TestnetSettings
from thoth.crypto_ob_strength import apply_exit_preset
from thoth.combined_ob_sma import STRATEGY,DEFAULTS,sma_signal,validate,select,ordered,schedule_block
from thoth.testnet import TestnetSupervisor
from thoth.retained_management import signal_settings,RetainedView
from test_testnet import Exchange
from test_crypto_ob_all50 import context


def sma(now,side='Long',symbol='ETHUSDT'):
    # First 200 closes place fast below slow; last close crosses strictly above.
    values=[101.]*150+[99.]*50+[1000.]
    if side=='Short':values=[1100.-v for v in values]
    rows=[dict(time=int(now)//1800*1800-(201-i)*1800,close=v) for i,v in enumerate(values)]
    return {'combined':{**sma_signal(rows,now),'symbol':symbol,'strategy':STRATEGY}}


def packet(now,ob='Long',cross=None,width=8,symbol='ETHUSDT'):
    ob_context=context(now,ob or 'Long',width,symbol)
    ob_context['combined']={'component':'OB','closed_at':int(now)//1800*1800,'strategy':STRATEGY,'symbol':symbol}
    return dict(time=int(now)//1800*1800,mark=100,signal=None,combined_candidates={
        'OB':dict(side=ob,entry_context=ob_context),
        'SMA':dict(side=cross,entry_context=sma(now,cross,symbol) if cross else {})})

class Rules(unittest.TestCase):
    def setUp(self):self.now=datetime(2026,12,16,12,tzinfo=ZoneInfo('America/New_York')).timestamp()+5
    def test_preset_is_editable_without_resetting_account_controls(self):
        cfg=apply_exit_preset(Settings(strategy=STRATEGY,symbols=['ETHUSDT'],daily_loss_pct=41,leverage=18))
        for k,v in DEFAULTS.items():self.assertEqual(getattr(cfg,k),v)
        changed=Settings(**{**cfg.model_dump(),'position_value':60,'stop_dollars':.75,'coin_pnl_trailing_activation_dollars':1.5})
        self.assertEqual(apply_exit_preset(changed),changed)
        self.assertEqual((changed.leverage,changed.daily_loss_pct),(18,41))
    def test_exact_60_hours_winter_and_summer(self):
        for month in (7,12):
            monday=datetime(2026,month,6 if month==7 else 7,tzinfo=ZoneInfo('America/New_York'))
            allowed=[monday+timedelta(hours=i) for i in range(168) if not schedule_block((monday+timedelta(hours=i)).timestamp())]
            self.assertEqual(len(allowed),60)
    def test_true_50_200_cross_not_7_200_and_no_forming_data(self):
        for side in ('Long','Short'):validate('ETHUSDT',side,sma(self.now,side),self.now)
        with self.assertRaises(ValueError):validate('ETHUSDT','Short',sma(self.now),self.now)
        values=[dict(time=int(self.now)//1800*1800-(201-i)*1800,close=100) for i in range(201)]
        values.append(dict(time=int(self.now)//1800*1800,close=10000))
        self.assertIsNone(sma_signal(values,self.now)['side'])
    def test_conflict_and_agreement(self):
        self.assertIsNone(select('ETHUSDT',packet(self.now,cross='Short'),None,self.now)['signal'])
        result=select('ETHUSDT',packet(self.now,cross='Long'),None,self.now)
        self.assertEqual(result['entry_context']['combined']['component'],'OB')
    def test_weak_ob_only_exits_ob_owner(self):
        p=packet(self.now,ob='Short',width=7.3)
        self.assertIsNone(select('ETHUSDT',p,None,self.now)['signal'])
        self.assertEqual(select('ETHUSDT',p,{'combined':{'component':'OB'}},self.now)['signal'],'Short')
        self.assertIsNone(select('ETHUSDT',p,{'combined':{'component':'SMA'}},self.now)['signal'])
    def test_schedule_and_expiry_do_not_block_exits(self):
        now=datetime(2026,12,21,12,tzinfo=ZoneInfo('America/New_York')).timestamp()+5
        p=packet(now,ob='Short')
        self.assertIsNone(select('ETHUSDT',p,None,now)['signal'])
        self.assertEqual(select('ETHUSDT',p,{'combined':{'component':'OB'}},now)['signal'],'Short')
        self.assertIsNone(select('ETHUSDT',packet(self.now),None,self.now+91)['signal'])
    def test_hourly_exit_remains_valid_at_half_hour_but_entry_does_not(self):
        ctx=packet(self.now)['combined_candidates']['OB']['entry_context']
        validate('ETHUSDT','Long',ctx,self.now+1800,exit=True)
        with self.assertRaises(ValueError):validate('ETHUSDT','Long',ctx,self.now+1800)

    def test_order_and_data_failure_block(self):
        p=packet(self.now,ob=None,cross='Long');q=packet(self.now,symbol='SOLUSDT',width=8)
        result=ordered({'ETHUSDT':p,'SOLUSDT':q},{},self.now,['ETHUSDT','SOLUSDT'])
        self.assertEqual(list(result),['SOLUSDT','ETHUSDT'])
        q['combined_block_entries']=True
        self.assertIsNone(select('SOLUSDT',q,None,self.now)['signal'])

class Execution(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'live.sqlite'
        self.now=[datetime(2026,12,16,12,tzinfo=ZoneInfo('America/New_York')).timestamp()+5]
        self.exchange=Exchange(lambda:self.now[0]);self.live=self.create()
        self.live.configure(TestnetSettings(strategy=STRATEGY,combined_sma_entries_enabled=True,symbols=['ETHUSDT','SOLUSDT'],dedicated_account=True,daily_loss_pct=90,consecutive_losses=99))
        self.live.activate(self.live.confirmation)
        self.send({'ETHUSDT':packet(self.now[0]-1800,ob=None),'SOLUSDT':packet(self.now[0]-1800,ob=None,symbol='SOLUSDT')})
    def tearDown(self):self.tmp.cleanup()
    def create(self):
        return TestnetSupervisor(self.path,enabled=True,password_configured=True,client_factory=lambda *a,**k:self.exchange,credentials=lambda:('fixture','fixture'),clock=lambda:self.now[0])
    def send(self,p):self.live.apply_signals(signal_settings(self.live.state['config']),p)
    def enter(self,source='OB'):
        self.send({'ETHUSDT':packet(self.now[0],ob='Long' if source=='OB' else None,cross='Long' if source=='SMA' else None)})
        self.assertEqual(len(self.exchange.orders),1,self.live.snapshot()['events'])
        link=next(iter(self.exchange.orders));self.exchange.fill(link);self.live.monitor()
        self.assertEqual(self.live.state['owned']['ETHUSDT']['combined']['component'],source)
        return link
    def test_journal_re_adopts_source_and_protection_after_crash(self):
        link=self.enter('SMA');owner=deepcopy(self.live.state['owned']['ETHUSDT'])
        self.live.state['owned'].clear();self.live.save()
        self.live=self.create();self.live.activate(self.live.confirmation);self.live.monitor()
        recovered=self.live.state['owned']['ETHUSDT']
        self.assertEqual(recovered['combined'],owner['combined'])
        self.assertEqual(recovered['coin_trailing_config'],owner['coin_trailing_config'])
        self.assertEqual(recovered['link'],link)
    def test_other_source_cannot_close_then_own_opposite_closes_only(self):
        self.enter();self.now[0]+=1800
        self.send({'ETHUSDT':packet(self.now[0],ob=None,cross='Short')})
        self.assertEqual(len(self.exchange.orders),1)
        self.now[0]+=1800;self.send({'ETHUSDT':packet(self.now[0],ob='Short',width=7.3)})
        self.assertEqual(sum(bool(o.get('reduceOnly')) for o in self.exchange.orders.values()),1)
        self.assertFalse(self.live.state['reversals'])
    def test_switch_away_keeps_position_then_original_exit(self):
        link=self.enter('SMA');self.live.pause();before=deepcopy(self.exchange.active)
        from thoth.crypto_ob_all50 import STRATEGY as OB
        self.live.configure(TestnetSettings(**{**self.live.state['config'],'strategy':OB,'symbols':['SOLUSDT'],'retain_open_positions':False}))
        self.assertEqual(self.exchange.active,before)
        self.assertEqual(self.live.state['owned']['ETHUSDT']['link'],link)
        group=self.live.state['owned']['ETHUSDT']['retained_group'];view=RetainedView(self.live,group)
        self.now[0]+=1800
        view.apply_signals(signal_settings(view.state['config']),{'ETHUSDT':packet(self.now[0],ob=None,cross='Short')})
        self.assertEqual(sum(bool(o.get('reduceOnly')) for o in self.exchange.orders.values()),1)
    def test_shared_cap_one_blocks_other_component(self):
        self.live.pause();cfg={**self.live.state['config'],'max_positions':1}
        self.live.configure(TestnetSettings(**cfg));self.live.activate(self.live.confirmation)
        self.send({'ETHUSDT':packet(self.now[0]-1800,ob=None),'SOLUSDT':packet(self.now[0]-1800,ob=None,symbol='SOLUSDT')})
        self.enter();self.now[0]+=1800
        self.send({'SOLUSDT':packet(self.now[0],ob=None,cross='Long',symbol='SOLUSDT')})
        self.assertEqual(len(self.exchange.orders),1)
        self.assertFalse(self.live.state['pending_signals'])

    def test_ten_slots_shared_no_reserved_slots_and_no_capacity_replay(self):
        from thoth.crypto_ob_all50 import THRESHOLDS
        self.live.pause();symbols=list(THRESHOLDS)
        self.exchange.prices.update({s:100. for s in symbols})
        self.live.configure(TestnetSettings(**{**self.live.state['config'],'symbols':symbols}))
        self.live.activate(self.live.confirmation)
        # A settings edit establishes a new baseline; no historical orders replay.
        self.send({s:packet(self.now[0]-1800,ob=None,symbol=s) for s in symbols})
        self.send({s:packet(self.now[0],ob=None,cross='Long',symbol=s) for s in symbols})
        for _ in range(12):
            for link,o in list(self.exchange.orders.items()):
                if o['orderStatus']=='New':self.exchange.fill(link)
            self.live.monitor()
        self.assertEqual(len(self.live.state['owned']),10)
        self.assertEqual(len(self.exchange.orders),10)
        self.assertTrue(all(o['combined']['component']=='SMA' for o in self.live.state['owned'].values()))
        self.assertFalse(self.live.state['pending_signals'])
    def test_close_then_same_decision_does_not_reopen(self):
        self.enter();p=self.exchange.active['ETHUSDT']
        self.live._close('ETHUSDT',p,'Manual close position')
        for link,o in list(self.exchange.orders.items()):
            if o.get('reduceOnly') and o['orderStatus']=='New':self.exchange.fill(link)
        self.live.monitor();before=len(self.exchange.orders)
        # Even if the signal cursor has to be restored, the consumed decision persists.
        self.live.state['cursors']={k:v-1800 for k,v in self.live.state['cursors'].items()};self.live.save()
        self.send({'ETHUSDT':packet(self.now[0])})
        self.assertEqual(len(self.exchange.orders),before)
    def test_stop_and_trailing_defaults_frozen_on_position(self):
        self.enter();owner=deepcopy(self.live.state['owned']['ETHUSDT'])
        self.live.pause();self.live.configure(TestnetSettings(**{**self.live.state['config'],'stop_dollars':1,'coin_pnl_trailing_activation_dollars':3}))
        saved=self.live.state['owned']['ETHUSDT']
        self.assertEqual(float(saved['stop_dollars']),.5)
        self.assertEqual(saved['coin_trailing_config'],owner['coin_trailing_config'])
        self.assertEqual(self.live.state['config']['stop_dollars'],1)

    def test_fixed_trailing_arms_then_closes_only_its_coin(self):
        self.enter();self.exchange.prices['ETHUSDT']=104.02;self.live.monitor()
        self.assertTrue(self.live.state['owned']['ETHUSDT']['coin_pnl_trailing']['active'])
        self.exchange.prices['ETHUSDT']=103.8;self.live.monitor()
        closes=[o for o in self.exchange.orders.values() if o.get('reduceOnly')]
        self.assertEqual(len(closes),1)
        self.assertEqual(closes[0]['symbol'],'ETHUSDT')
    def test_real_runner_uses_two_closed_sources_and_recovers_checkpoints(self):
        import json
        from unittest.mock import patch
        from thoth.testnet_feed import FeedAdapter
        from thoth.runner import Runner
        data=json.loads((Path(__file__).parent/'fixtures/crypto_ob_all50_1h.json').read_text())
        hourly=data['rows'];self.now[0]=hourly[-1]['time']+3600+5
        end=int(self.now[0])//1800*1800
        half=[dict(time=end-(240-i)*1800,open=100.,high=101.,low=99.,close=100.,volume=1.) for i in range(241)]
        half[-1].update(open=10000.,high=10001.,low=9999.,close=10000.) # forming, must not cross
        self.live.pause();self.live.configure(TestnetSettings(**{**self.live.state['config'],'symbols':['SOLUSDT']}))
        feed=FeedAdapter(self.live);requests=[]
        def fetch(symbol,interval,**kwargs):
            requests.append(interval);return hourly if interval=='60' else half
        with patch.object(self.exchange,'candles',side_effect=fetch),patch('thoth.runner.time.time',side_effect=lambda:self.now[0]):
            runner=Runner(feed,fetch=feed.fetch);runner.cycle(paced=False)
            self.assertEqual(runner.health['status'],'ok',runner.health)
            runner=Runner(feed,fetch=feed.fetch);runner.cycle(paced=False)
            self.assertEqual(runner.health['status'],'ok',runner.health)
        self.assertEqual(set(requests),{'60','30'})
        self.assertFalse(self.exchange.orders)

    def test_ob_priority_takes_the_only_free_slot(self):
        self.live.pause();self.live.configure(TestnetSettings(**{**self.live.state['config'],'max_positions':1}));self.live.activate(self.live.confirmation)
        self.send({s:packet(self.now[0]-1800,ob=None,symbol=s) for s in ('ETHUSDT','SOLUSDT')})
        self.send({'ETHUSDT':packet(self.now[0],ob=None,cross='Long'),'SOLUSDT':packet(self.now[0],ob='Long',symbol='SOLUSDT')})
        self.assertEqual(next(iter(self.exchange.orders.values()))['symbol'],'SOLUSDT')
    def test_restart_pauses_entries_and_keeps_source_owner(self):
        self.enter('SMA');self.live=self.create()
        self.assertFalse(self.live.state['entries'])
        self.assertEqual(self.live.state['owned']['ETHUSDT']['combined']['component'],'SMA')
    def test_healthy_component_exit_survives_other_feed_failure(self):
        from thoth.combined_ob_sma import observation
        self.enter('SMA');self.now[0]+=1800
        proof=sma(self.now[0],'Short')['combined'];rows=[dict(time=proof['closed_at']-(201-i)*1800,close=c) for i,c in enumerate(proof['closes'])]
        p=observation('ETHUSDT',None,rows,self.now[0])
        self.assertTrue(p['combined_block_entries'])
        self.send({'ETHUSDT':p})
        self.assertEqual(sum(bool(o.get('reduceOnly')) for o in self.exchange.orders.values()),1)

    def test_retained_foreign_symbol_uses_its_own_worker_not_combined_feeds(self):
        import json
        from unittest.mock import patch
        from thoth.runner import Runner
        hourly=json.loads((Path(__file__).parent/'fixtures/crypto_ob_all50_1h.json').read_text())['rows']
        now=hourly[-1]['time']+3605;end=int(now)//1800*1800
        half=[dict(time=end-(240-i)*1800,open=100.,high=101.,low=99.,close=100.,volume=1.) for i in range(241)]
        cfg=apply_exit_preset(Settings(strategy=STRATEGY,symbols=['SOLUSDT'],automatic_paper=True))
        class Engine:
            path=str(Path(self.tmp.name)/'foreign.sqlite')
            def snapshot(self):return dict(settings=cfg.model_dump(),status='running',positions=[dict(symbol='NVDAUSDT',retained=True)])
            def market_cycle(self,cfg,observations):self.observations=observations
        engine=Engine();requested=[]
        def fetch(symbol,interval):
            requested.append(symbol);return hourly if interval=='60' else half
        runner=Runner(engine,fetch=fetch)
        with patch('thoth.runner.time.time',return_value=now):runner.cycle(paced=False)
        self.assertEqual(set(requested),{'SOLUSDT'})
        self.assertEqual(runner.health['status'],'ok')
        self.assertFalse(engine.observations['SOLUSDT']['combined_block_entries'])
