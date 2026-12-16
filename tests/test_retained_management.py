"""Strategy handover keeps one account owner and isolated, exit-only old signals."""
import tempfile,unittest,json
from copy import deepcopy
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import patch
from thoth.models import Settings,TestnetSettings
from thoth.testnet import TestnetSupervisor
from thoth.retained_management import RetainedView,RetainedManager,signal_settings,owner_settings,namespace
from thoth.ob_volatility import STRATEGY as VOL
from thoth.crypto_ob_all50 import STRATEGY as ALL
from test_testnet import Exchange
from test_crypto_ob_all50 import context

class HandoverTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.now=[datetime(2026,10,14,12,tzinfo=ZoneInfo('America/New_York')).timestamp()+5]
  self.exchange=Exchange(lambda:self.now[0]);self.factory=lambda *a,**k:self.exchange
  self.live=TestnetSupervisor(Path(self.tmp.name)/'live.sqlite',enabled=True,password_configured=True,client_factory=self.factory,credentials=lambda:('fixture','fixture'),clock=lambda:self.now[0])
  self.live.configure(TestnetSettings(strategy=ALL,symbols=['ETHUSDT'],dedicated_account=True,daily_loss_pct=90,consecutive_losses=99))
  self.live.activate(self.live.confirmation)
  cfg=TestnetSettings(**self.live.state['config']);stamp=int(self.now[0])//3600*3600-3600
  self.live._entry('ETHUSDT','Long',stamp,'entry',cfg,context(self.now[0]))
  self.assertEqual(len(self.exchange.orders),1,self.live.snapshot()['events']);link=next(iter(self.exchange.orders));self.exchange.fill(link);self.live.monitor()
  self.live.pause();self.original=deepcopy(self.live.state['config']);self.owner=deepcopy(self.live.state['owned']['ETHUSDT'])
 def tearDown(self):self.tmp.cleanup()
 def switch(self,strategy=VOL,symbols=None,**extra):
  cfg={**self.live.state['config'],'strategy':strategy,'symbols':symbols or ['BTCUSDT'],'retain_open_positions':True,**extra}
  result=self.live.configure(TestnetSettings(**cfg));self.key=self.live.state['owned']['ETHUSDT']['retained_group'];return result
 def test_switch_keeps_position_stop_owner_and_account_controls(self):
  before=deepcopy(self.exchange.active);self.switch(daily_loss_pct=3,pnl_trailing_enabled=False)
  self.assertEqual(self.exchange.active,before);self.assertEqual(len(self.exchange.orders),1)
  owner=self.live.state['owned']['ETHUSDT'];self.assertEqual(owner['link'],self.owner['link'])
  self.assertEqual(owner['strategy'],ALL);self.assertEqual(owner['coin_trailing_config'],self.owner['coin_trailing_config'])
  self.assertEqual(owner['management_config'],self.original);self.assertEqual(self.live.state['config']['strategy'],VOL)
  self.assertEqual(self.live.state['config']['daily_loss_pct'],90)
  self.assertFalse(self.live.state['entries']);self.assertIn('ETHUSDT',self.live.positions())
 def test_new_strategy_cannot_exit_retained_coin(self):
  self.switch(symbols=['ETHUSDT']);self.now[0]+=3600
  cfg=signal_settings(self.live.state['config']);ctx=context(self.now[0],'Short',8);ctx['crypto_ob_strength']['strategy']=VOL
  ctx['ob_volatility']={'symbol':'ETHUSDT','timeframe':'5','status':'high','as_of':int(self.now[0])//300*300}
  self.live.apply_signals(cfg,{'ETHUSDT':dict(time=int(self.now[0])//3600*3600-3600,mark=100,signal='Short',entry_context=ctx)})
  self.assertEqual(len(self.exchange.orders),1);self.assertFalse(self.live.state['owned']['ETHUSDT'].get('signal_exit'))
 def test_original_exit_closes_only_and_keeps_new_config(self):
  self.switch();view=RetainedView(self.live,self.key);cfg=signal_settings(view.state['config'])
  old=int(self.now[0])//3600*3600-7200
  view.apply_signals(cfg,{'ETHUSDT':dict(time=old,mark=100,signal=None)})
  self.now[0]+=3600
  cfg=signal_settings(view.load()['config']);stamp=int(self.now[0])//3600*3600-3600
  view.apply_signals(cfg,{'ETHUSDT':dict(time=stamp,mark=100,signal='Short',entry_context=context(self.now[0],'Short',7.3))})
  closes=[o for o in self.exchange.orders.values() if o['reduceOnly']]
  self.assertEqual(len(closes),1,self.live.snapshot()['events']);self.assertEqual(self.live.state['config']['strategy'],VOL)
  self.assertFalse(self.live.state['reversals']);self.assertFalse(self.live.state['pending_signals'])
  with self.assertRaises(RuntimeError):view._entry('ETHUSDT')
 def test_manager_replays_controlled_closed_candles_for_original_exit(self):
  from thoth.retained_management import namespace
  rows=json.loads((Path(__file__).parent/'fixtures/crypto_ob_all50_1h.json').read_text())['rows'][:37]
  rows=[{**r,**{k:r[k]*10 for k in ('open','high','low','close')}} for r in rows]
  self.now[0]+=3600
  offset=int(self.now[0])//3600*3600-rows[-1]['time']-3600
  rows=[{**r,'time':r['time']+offset} for r in rows]
  from thoth.runner import Runner
  from thoth.testnet_feed import FeedAdapter
  from thoth.verification import strategy_fingerprint
  from thoth.database import connect
  original_cfg=Settings(**signal_settings(self.original));active_runner=Runner(FeedAdapter(self.live))
  warm=active_runner.history('ETHUSDT','60',rows[:-1])
  active_runner.analysis('ETHUSDT',original_cfg,warm,self.now[0])
  self.live.state['cursors'][namespace(self.original)+':ETHUSDT']=rows[-1]['time']-3600;self.live.save()
  self.switch();manager=RetainedManager(self.live)
  with patch.object(self.exchange,'candles',return_value=rows),patch('thoth.runner.time.time',side_effect=lambda:self.now[0]),patch('thoth.runner.time.monotonic',side_effect=lambda:self.now[0]):
   manager.cycle()
  closes=[o for o in self.exchange.orders.values() if o['reduceOnly']]
  self.assertEqual(len(closes),1,(self.live.state['events'],self.live.state['retained_management'][self.key]['health']))
  self.assertEqual(self.live.state['config']['strategy'],VOL)
  retained_runner=manager.sessions[self.key][2]
  self.assertNotEqual(retained_runner.strategy_fingerprint(original_cfg),strategy_fingerprint(original_cfg))
  with connect(active_runner.history_path) as db:
   stamp=db.execute('SELECT stamp FROM checkpoints WHERE symbol=? AND strategy=?',('ETHUSDT',strategy_fingerprint(original_cfg))).fetchone()[0]
   retained_stamp=db.execute('SELECT stamp FROM checkpoints WHERE symbol=? AND strategy=?',('ETHUSDT',retained_runner.strategy_fingerprint(original_cfg))).fetchone()[0]
  self.assertEqual(stamp,rows[-2]['time']);self.assertEqual(retained_stamp,rows[-1]['time'])
  manager.stop()
 def test_staged_hour_profile_retains_its_closed_minute_exit(self):
  from thoth.staged_entry import HOUR_GATE
  self.live.state['config']=TestnetSettings(strategy=HOUR_GATE,symbols=['ETHUSDT'],dedicated_account=True,daily_loss_pct=90).model_dump()
  owner=self.live.state['owned']['ETHUSDT'];owner.update(strategy=HOUR_GATE,entry_timeframe='1',exit_timeframe='1')
  self.live.save();self.original=deepcopy(self.live.state['config']);self.switch()
  view=RetainedView(self.live,self.key);cfg=signal_settings(view.state['config'])
  view.apply_signals(cfg,{'ETHUSDT':dict(time=self.now[0],signal=None,mark=100,primary_events=[])})
  self.now[0]+=121;bar=int(self.now[0])//60*60-60
  view.apply_signals(cfg,{'ETHUSDT':dict(time=self.now[0],signal=None,mark=100,primary_events=[],exit_signal='Short',closed_exit_bar=bar,exit_sources=['closed-minute-fixture'])})
  self.assertEqual(len([o for o in self.exchange.orders.values() if o['reduceOnly']]),1,self.live.snapshot()['events'])
  self.assertEqual(self.live.state['config']['strategy'],VOL)
 def test_closed_retained_group_is_removed(self):
  self.switch();owner=self.live.state['owned']['ETHUSDT'];p=self.live.positions()['ETHUSDT'];self.live._close('ETHUSDT',p,'fixture close')
  close=next(o for o in self.exchange.orders.values() if o['reduceOnly']);self.exchange.fill(close['orderLinkId']);self.live.monitor()
  manager=RetainedManager(self.live);manager.cycle()
  self.assertFalse(self.live.state['retained_management'])
 def test_pending_or_unprotected_position_rejects_without_switch(self):
  self.live.state['owned']['ETHUSDT']['protection_confirmed']=False;self.live.save()
  with self.assertRaises(ValueError):self.switch()
  self.assertEqual(self.live.state['config']['strategy'],ALL);self.assertFalse(self.live.state.get('retained_management'))
 def test_source_config_and_protection_survive_recovery(self):
  self.switch();saved=deepcopy(self.live.state['owned']['ETHUSDT'])
  restored=TestnetSupervisor(self.live.path,enabled=True,password_configured=True,client_factory=self.factory,credentials=lambda:('fixture','fixture'),clock=lambda:self.now[0])
  restored.activate(restored.confirmation,recovery=True)
  self.assertFalse(restored.state['entries']);self.assertEqual(restored.state['owned']['ETHUSDT']['management_config'],self.original)
  self.assertEqual(restored.state['owned']['ETHUSDT']['link'],saved['link'])
  self.assertGreater(float(restored.positions()['ETHUSDT']['stopLoss']),0)
  view=RetainedView(restored,self.key);self.assertEqual(view.state['config']['strategy'],ALL)
 def test_breakeven_and_trailing_use_original_rules(self):
  cfg={**self.live.state['config'],'coin_breakeven_enabled':True,'coin_breakeven_trigger_dollars':1,'coin_breakeven_action_dollars':.1}
  self.live.configure(TestnetSettings(**cfg));self.original=deepcopy(self.live.state['config'])
  self.switch(coin_breakeven_enabled=False)
  effective=owner_settings(self.live.state['owned']['ETHUSDT'],TestnetSettings(**self.live.state['config']))
  self.assertTrue(effective.coin_breakeven_enabled)
  self.exchange.prices['ETHUSDT']=103;self.now[0]+=5;self.live.monitor()
  self.assertTrue(self.live.state['owned']['ETHUSDT']['coin_breakeven']['active'])
  self.exchange.prices['ETHUSDT']=100.1;self.now[0]+=5;self.live.monitor()
  self.assertTrue(any(o['reduceOnly'] for o in self.exchange.orders.values()))
 def test_new_profile_opens_other_coin_and_total_cap_includes_retained(self):
  self.switch(strategy='sr_breakout',symbols=['BTCUSDT','SOLUSDT'],max_positions=2)
  self.live.activate(self.live.confirmation)
  cfg=TestnetSettings(**self.live.state['config']);stamp=self.now[0]
  self.live._entry('BTCUSDT','Long',stamp,'new-profile-entry',cfg,None)
  self.assertEqual(len(self.exchange.orders),2,self.live.snapshot()['events'])
  link=next(k for k,o in self.exchange.orders.items() if o['symbol']=='BTCUSDT');self.exchange.fill(link);self.live.monitor()
  self.live._entry('SOLUSDT','Long',stamp,'over-cap',cfg,None)
  self.assertEqual(len(self.exchange.orders),2);self.assertEqual(len(self.live.state['owned']),2)
  self.assertEqual(self.live.state['owned']['ETHUSDT']['strategy'],ALL)
  self.assertEqual(self.live.state['owned']['BTCUSDT']['strategy'],'sr_breakout')
 def test_multiple_handoffs_keep_independent_original_configs(self):
  self.switch(strategy='sr_breakout',symbols=['BTCUSDT','SOLUSDT'],max_positions=3)
  first=self.key;self.live.activate(self.live.confirmation)
  cfg=TestnetSettings(**self.live.state['config']);self.live._entry('BTCUSDT','Long',self.now[0],'second-owner',cfg,None)
  link=next(k for k,o in self.exchange.orders.items() if o['symbol']=='BTCUSDT');self.exchange.fill(link);self.live.monitor();self.live.pause()
  self.live.configure(TestnetSettings(**{**self.live.state['config'],'strategy':VOL,'symbols':['SOLUSDT'],'retain_open_positions':True}))
  owners=self.live.state['owned'];second=owners['BTCUSDT']['retained_group']
  self.assertNotEqual(first,second);self.assertEqual(owners['ETHUSDT']['retained_group'],first)
  self.assertEqual(len(self.live.state['retained_management']),2)
  self.assertEqual(RetainedView(self.live,first).state['config']['strategy'],ALL)
  self.assertEqual(RetainedView(self.live,second).state['config']['strategy'],'sr_breakout')
  self.assertEqual(len(self.exchange.orders),2)
 def test_fresh_missing_stop_and_pending_close_reject_switch(self):
  self.exchange.active['ETHUSDT']['stopLoss']='0'
  with self.assertRaises(ValueError):self.switch()
  self.assertEqual(self.live.state['config']['strategy'],ALL)
  self.assertFalse(self.live.state['retained_management'])
  self.exchange.active['ETHUSDT']['stopLoss']=self.owner['trailing'].get('stop') or '99'
  self.live.state['owned']['ETHUSDT']['signal_exit']='Existing exit pending';self.live.save()
  with self.assertRaises(ValueError):self.switch()
  self.assertEqual(len(self.exchange.orders),1)
 def test_all_profiles_can_be_selected_without_closing_protected_position(self):
  pattern=next(m.pattern for m in Settings.model_fields['strategy'].metadata if hasattr(m,'pattern'))
  for strategy in pattern.strip('^$()').split('|'):
   with self.subTest(strategy=strategy):
    # Maintain one real protected fixture position; only the entry profile changes.
    cfg={**self.live.state['config'],'strategy':strategy,'symbols':['ETHUSDT'],'retain_open_positions':True,'inverse_direction_confirmed':True}
    self.live.configure(TestnetSettings(**cfg))
    self.assertIn('ETHUSDT',self.live.positions());self.assertEqual(len(self.exchange.orders),1)
