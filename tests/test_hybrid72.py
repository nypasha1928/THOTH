"""Synthetic-only admission, ownership and recovery for mixed symbol schedules."""
import unittest
from copy import deepcopy
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from thoth.models import Settings,TestnetSettings
from thoth.crypto_ob_strength import apply_exit_preset
from thoth.combined_ob_sma import HYBRID,STRATEGY,schedule_block,select,validate
from thoth.verification import strategy_fingerprint
from thoth.retained_management import signal_settings,RetainedView
import test_combined_ob_sma as base
NY=ZoneInfo('America/New_York')
def packet(now,**kw):
 p=base.packet(now,**kw)
 for c in p['combined_candidates'].values():
  if c.get('entry_context',{}).get('combined'):c['entry_context']['combined']['strategy']=HYBRID
 return p

class Rules(unittest.TestCase):
 def test_counts_dst_and_original_unchanged(self):
  for month,day in [(7,6),(12,7)]:
   monday=datetime(2026,month,day,tzinfo=NY);cfg=Settings(strategy=HYBRID,symbols=['ETHUSDT','CAKEUSDT','ENAUSDT'])
   stamps=[(monday+timedelta(hours=i)).timestamp() for i in range(168)]
   self.assertEqual(sum(not schedule_block(t,cfg,'ETHUSDT') for t in stamps),72)
   self.assertEqual(sum(not schedule_block(t,cfg,'CAKEUSDT') for t in stamps),168)
   self.assertEqual(sum(not schedule_block(t,cfg,'ENAUSDT') for t in stamps),168)
   self.assertEqual(sum(not schedule_block(t) for t in stamps),60)
   self.assertTrue(all(not schedule_block(t,cfg,'ETHUSDT') for t in stamps if not schedule_block(t)))
 def test_defaults_once_editable_and_separate_from_old_preset(self):
  cfg=apply_exit_preset(Settings(strategy=HYBRID,symbols=['ETHUSDT'],combined_ob_sma_preset_applied=True,leverage=18,daily_loss_pct=41))
  self.assertEqual((cfg.position_value,cfg.max_positions,cfg.stop_dollars,cfg.coin_pnl_trailing_activation_dollars),(50,10,.5,1))
  self.assertTrue(cfg.hybrid72_preset_applied);self.assertEqual(cfg.symbols,['ETHUSDT'])
  changed=Settings(**{**cfg.model_dump(),'position_value':60,'stop_dollars':.75,'hybrid72_all_week_symbols':[],'coin_pnl_trailing_activation_dollars':1.5})
  self.assertEqual(apply_exit_preset(changed),changed);self.assertEqual((changed.leverage,changed.daily_loss_pct),(18,41))
 def test_exception_subset_and_empty_list(self):
  now=datetime(2026,12,21,12,tzinfo=NY).timestamp();cfg=Settings(strategy=HYBRID,symbols=['ETHUSDT'])
  self.assertIsNotNone(schedule_block(now,cfg));self.assertIsNotNone(schedule_block(now,cfg,'CAKEUSDT'))
  cfg=Settings(strategy=HYBRID,symbols=['CAKEUSDT'],hybrid72_all_week_symbols=[])
  self.assertIsNotNone(schedule_block(now,cfg,'CAKEUSDT'))
  for symbols in [['NOTUSDT'],['ENAUSDT','ENAUSDT']]:
   with self.assertRaises(ValueError):Settings(strategy=HYBRID,symbols=['ETHUSDT'],hybrid72_all_week_symbols=symbols)
 def test_proof_identity_schedule_and_exits(self):
  now=datetime(2026,12,21,12,tzinfo=NY).timestamp()+5;cfg=Settings(strategy=HYBRID,combined_sma_entries_enabled=True,symbols=['ETHUSDT','ENAUSDT'])
  self.assertIsNone(select('ETHUSDT',packet(now),None,now,cfg)['signal'])
  self.assertEqual(select('ENAUSDT',packet(now,ob=None,cross='Long',symbol='ENAUSDT'),None,now,cfg)['signal'],'Long')
  self.assertEqual(select('ETHUSDT',packet(now,ob='Short'),{'combined':{'component':'OB'}},now,cfg)['signal'],'Short')
  with self.assertRaises(ValueError):validate('ETHUSDT','Long',base.packet(now)['combined_candidates']['OB']['entry_context'],now,strategy=HYBRID)
 def test_policy_fingerprint_tracks_exception_changes(self):
  a=Settings(strategy=HYBRID,symbols=['ETHUSDT']);b=Settings(**{**a.model_dump(),'hybrid72_all_week_symbols':[]})
  self.assertNotEqual(strategy_fingerprint(a),strategy_fingerprint(b))

class Execution(base.Execution):
 # Exercise existing source ownership, cap, real runner, restart, trailing and
 # handover regression cases under the NEW identity, using the fake exchange.
 def setUp(self):
  super().setUp();self.live.pause()
  self.live.configure(TestnetSettings(**{**self.live.state['config'],'strategy':HYBRID}))
  self.live.activate(self.live.confirmation)
  self.send({s:packet(self.now[0]-1800,ob=None,symbol=s) for s in ['ETHUSDT','SOLUSDT']})
 def send(self,p):
  p=deepcopy(p)
  for v in p.values():
   for candidate in v.get('combined_candidates',{}).values():
    if candidate.get('entry_context',{}).get('combined'):candidate['entry_context']['combined']['strategy']=HYBRID
  self.live.apply_signals(signal_settings(self.live.state['config']),p)
 def test_per_symbol_gate_on_direct_entry_and_selected_watchlist(self):
  self.live.pause();self.exchange.prices['ENAUSDT']=100.
  self.now[0]=datetime(2026,12,21,12,tzinfo=NY).timestamp()+5
  self.path=self.path.with_name('outside.sqlite');self.live=self.create()
  self.live.configure(TestnetSettings(strategy=HYBRID,combined_sma_entries_enabled=True,symbols=['ETHUSDT','ENAUSDT'],dedicated_account=True,daily_loss_pct=90,consecutive_losses=99))
  self.live.activate(self.live.confirmation)
  cfg=TestnetSettings(**self.live.state['config'])
  self.assertFalse(self.live._schedule_entry_reason(cfg))
  self.assertIsNotNone(self.live._schedule_entry_reason(cfg,'ETHUSDT'))
  self.assertFalse(self.live._schedule_entry_reason(cfg,'ENAUSDT'))
  for s in ['ETHUSDT','ENAUSDT']:
   proof=packet(self.now[0],ob=None,cross='Long',symbol=s)['combined_candidates']['SMA']['entry_context']
   self.live._entry(s,'Long',int(self.now[0])//1800*1800,'direct-'+s,cfg,proof)
  self.assertEqual([o['symbol'] for o in self.exchange.orders.values()],['ENAUSDT'],self.live.snapshot()['events'])
  status=self.live._schedule_status(self.live.state)
  self.assertTrue(status['combined_72_hours']);self.assertEqual(status['all_week_symbols'],['ENAUSDT'])
 def test_exception_does_not_override_custom_window_or_pause(self):
  self.live.pause();self.live.configure(TestnetSettings(**{**self.live.state['config'],'symbols':['CAKEUSDT'],'entry_daily_enabled':True,'entry_daily_start':'16:00','entry_daily_end':'17:00'}))
  self.now[0]=datetime(2026,12,21,12,tzinfo=NY).timestamp()+5
  cfg=TestnetSettings(**self.live.state['config'])
  self.assertIsNotNone(self.live._schedule_entry_reason(cfg,'CAKEUSDT'))
  self.assertFalse(self.live.state['entries'])
 def test_switch_from_original_combined_retains_original_identity(self):
  self.live.pause();self.live.configure(TestnetSettings(**{**self.live.state['config'],'strategy':STRATEGY}))
  self.live.activate(self.live.confirmation)
  self.live.apply_signals(signal_settings(self.live.state['config']),{'ETHUSDT':base.packet(self.now[0]-1800,ob=None)})
  self.live.apply_signals(signal_settings(self.live.state['config']),{'ETHUSDT':base.packet(self.now[0],ob=None,cross='Long')})
  link=next(iter(self.exchange.orders));self.exchange.fill(link);self.live.monitor();before=deepcopy(self.exchange.active);self.live.pause()
  self.live.configure(TestnetSettings(**{**self.live.state['config'],'strategy':HYBRID,'retain_open_positions':False}))
  self.assertEqual(self.exchange.active,before);owner=self.live.state['owned']['ETHUSDT']
  self.assertEqual(owner['combined']['strategy'],STRATEGY);self.assertEqual(owner['management_config']['strategy'],STRATEGY)
  self.assertEqual(owner['link'],link)

 def test_switch_away_keeps_position_then_original_exit(self):
  link=self.enter('SMA');self.live.pause();before=deepcopy(self.exchange.active)
  from thoth.crypto_ob_all50 import STRATEGY as OB
  self.live.configure(TestnetSettings(**{**self.live.state['config'],'strategy':OB,'symbols':['SOLUSDT'],'retain_open_positions':False}))
  self.assertEqual(self.exchange.active,before);self.assertEqual(self.live.state['owned']['ETHUSDT']['link'],link)
  view=RetainedView(self.live,self.live.state['owned']['ETHUSDT']['retained_group']);self.now[0]+=1800
  view.apply_signals(signal_settings(view.state['config']),{'ETHUSDT':packet(self.now[0],ob=None,cross='Short')})
  self.assertEqual(sum(bool(o.get('reduceOnly')) for o in self.exchange.orders.values()),1)

 def test_final_submission_guard_rechecks_symbol_schedule(self):
  from unittest.mock import patch
  self.live.pause();self.now[0]=datetime(2026,12,18,23,tzinfo=NY).timestamp()+5
  self.path=self.path.with_name('guard.sqlite');self.live=self.create()
  self.live.configure(TestnetSettings(strategy=HYBRID,combined_sma_entries_enabled=True,symbols=['ETHUSDT','ENAUSDT'],dedicated_account=True,daily_loss_pct=90))
  self.live.activate(self.live.confirmation);cfg=TestnetSettings(**self.live.state['config'])
  proof=packet(self.now[0],ob=None,cross='Long')['combined_candidates']['SMA']['entry_context'];submit=self.live.journal.submit;guards=[]
  def delayed(*args,**kwargs):
   self.now[0]=datetime(2026,12,19,0,tzinfo=NY).timestamp()+5
   guards.append(kwargs['entry_guard']());return submit(*args,**kwargs)
  with patch.object(self.live.journal,'submit',side_effect=delayed):
   self.live._entry('ETHUSDT','Long',int(self.now[0])//1800*1800,'boundary',cfg,proof)
  self.assertEqual(len(guards),1);self.assertIn('72-hour',guards[0]);self.assertFalse(self.exchange.orders)
