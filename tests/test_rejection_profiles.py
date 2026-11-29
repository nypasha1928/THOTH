"""Tested rejection profiles: causal source parity and isolated execution only."""
import json,tempfile,unittest
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
from thoth.rejection_profiles import OB175,SMA_FIRST,OB_ORIGINAL,apply_preset,state,validate_entry,context_key
from thoth.sma50_rejection import SMA50State
from thoth.models import Settings,TestnetSettings
from thoth.testnet import TestnetSupervisor
from thoth.indicator import evaluate
from thoth.signal_sources import source_label
import test_ob_second_rejection as ob_tests
from test_testnet import Exchange
D=14400;BASE=1791720000

def sma_evidence(side='Long'):
 machine=SMA50State('ETHUSDT')
 for i in range(50):machine.step(ob_tests.row(BASE+i*D))
 value=101 if side=='Long' else 99
 machine.step(ob_tests.row(BASE+50*D,100.5 if side=='Long' else 98,102 if side=='Long' else 99.5,value))
 out=machine.step(ob_tests.row(BASE+51*D,99 if side=='Long' else 98,102 if side=='Long' else 101,value))
 return {'sma50_rejection':out['sma50_rejection']},BASE+52*D+5

def evidence(strategy,side='Long'):
 if strategy==SMA_FIRST:return sma_evidence(side)
 ctx,now=ob_tests.evidence(side);ctx['ob_second_rejection']['strategy']=strategy
 return ctx,now

class PolicyTests(unittest.TestCase):
 def test_separate_presets_preserve_original_and_later_edits(self):
  for strategy,flag,trigger in [(OB_ORIGINAL,'ob_second_rejection_preset_applied',2.5),(OB175,'ob_second_rejection175_preset_applied',1.75),(SMA_FIRST,'sma50_first_rejection_preset_applied',2)]:
   cfg=apply_preset(Settings(strategy=strategy,symbols=['ETHUSDT'],leverage=18,daily_loss_pct=35))
   self.assertEqual((cfg.position_value,cfg.max_positions,cfg.stop_dollars),(50,10,.5))
   self.assertEqual((cfg.timeframe,cfg.opposite_action),('240','ignore'))
   self.assertEqual((cfg.coin_pnl_trailing_activation_dollars,cfg.coin_pnl_trailing_drop_dollars),(trigger,.1))
   self.assertTrue(getattr(cfg,flag));self.assertEqual((cfg.leverage,cfg.daily_loss_pct,cfg.symbols),(18,35,['ETHUSDT']))
   self.assertFalse(cfg.pnl_trailing_enabled or cfg.coin_breakeven_enabled or cfg.sma_enabled or cfg.sma_exit_enabled)
   edited=Settings(**{**cfg.model_dump(),'position_value':60,'stop_dollars':.6,'coin_pnl_trailing_activation_dollars':1.4})
   self.assertEqual(apply_preset(edited),edited)
 def test_ob175_same_signals_but_distinct_durable_identity(self):
  fixture=json.loads((Path(__file__).parent/'fixtures/ob_second_rejection_4h.json').read_text())
  machine=state('ETHUSDT',strategy=OB175);found=[]
  for r in fixture['rows']:
   out=machine.step(r)
   if out['signal']:
    self.assertEqual(out['ob_second_rejection']['strategy'],OB175)
    validate_entry('ETHUSDT',out['signal'],{'ob_second_rejection':out['ob_second_rejection']},r['time']+D+5,strategy=OB175)
    found.append(dict(bar=r['time'],side=out['signal'],zone_id=out['ob_second_rejection']['zone_id']))
  self.assertEqual(found,fixture['expected'])
  with self.assertRaises(ValueError):state('ETHUSDT',machine.checkpoint(),strategy=OB_ORIGINAL)
 def test_sma_public_fixture_research_parity_checkpoint_and_close_only(self):
  fixture=json.loads((Path(__file__).parent/'fixtures/sma50_rejection_4h.json').read_text());machine=SMA50State('ETHUSDT');found=[]
  for i,r in enumerate(fixture['rows']):
   out=machine.step(r)
   if out['signal']:found.append(dict(bar=r['time'],side=out['signal']))
   if i%9==0:machine=SMA50State('ETHUSDT',json.loads(json.dumps(machine.checkpoint())))
  self.assertEqual(found,fixture['expected']);self.assertGreater(len(found),0)
  rows=evaluate(fixture['rows'],Settings(strategy=SMA_FIRST,symbols=['ETHUSDT']),fixture['rows'][-1]['time']+D-1,symbol='ETHUSDT')
  self.assertEqual(len(rows),len(fixture['rows'])-1)
  with self.assertRaises(ValueError):SMA50State('BTCUSDT',machine.checkpoint())
  before=machine.checkpoint()
  with self.assertRaises(ValueError):machine.step(ob_tests.row(machine.last_time+2*D))
  self.assertEqual(before,machine.checkpoint())
 def test_only_first_touch_per_closing_side_cycle_and_equality_reset(self):
  machine=SMA50State('ETHUSDT')
  for i in range(50):machine.step(ob_tests.row(BASE+i*D))
  self.assertIsNone(machine.step(ob_tests.row(BASE+50*D,99,102,101))['signal']) # crossing candle cannot enter
  self.assertIsNone(machine.step(ob_tests.row(BASE+51*D,100.5,102,101))['signal']) # clear arms
  self.assertEqual(machine.step(ob_tests.row(BASE+52*D,99,102,101))['signal'],'Long')
  self.assertIsNone(machine.step(ob_tests.row(BASE+53*D,99,102,101))['signal'])
  machine.step(ob_tests.row(BASE+54*D,100.5,102,101))
  self.assertIsNone(machine.step(ob_tests.row(BASE+55*D,99,102,101))['signal']) # second return ignored
  machine.step(ob_tests.row(BASE+56*D,98,99.5,99)) # switch and clear below arms short
  self.assertEqual(machine.step(ob_tests.row(BASE+57*D,98,101,99))['signal'],'Short')
 def test_sma_requires_50_closed_samples_and_real_activity(self):
  machine=SMA50State('ETHUSDT')
  for i in range(49):self.assertIsNone(machine.step(ob_tests.row(BASE+i*D))['sma'])
  self.assertEqual(machine.step(ob_tests.row(BASE+49*D))['sma'],100)
  machine.step(ob_tests.row(BASE+50*D,100.5,102,101,volume=0))
  self.assertFalse(machine.armed)
 def test_source_evidence_rechecks_means_geometry_side_and_freshness(self):
  for side in ['Long','Short']:
   ctx,now=sma_evidence(side);d=ctx['sma50_rejection']
   validate_entry('ETHUSDT',side,ctx,now,100,strategy=SMA_FIRST)
   self.assertIn('first CLOSED4h rejection',source_label(['sma50:bullish_first_rejection']))
   for symbol,clock in [('BTCUSDT',now),('ETHUSDT',now+D)]:
    with self.assertRaises(ValueError):validate_entry(symbol,side,ctx,clock,strategy=SMA_FIRST)
   for field,value in [('visit',2),('sma50',float('nan')),('closes',d['closes'][:-1]),('clear',None)]:
    wrong=deepcopy(ctx);wrong['sma50_rejection'][field]=value
    with self.assertRaises(ValueError):validate_entry('ETHUSDT',side,wrong,now,strategy=SMA_FIRST)
   wrong=deepcopy(ctx);wrong['sma50_rejection']['clear']['bar']['time']=d['signal_bar']
   with self.assertRaises(ValueError):validate_entry('ETHUSDT',side,wrong,now,strategy=SMA_FIRST)
   with self.assertRaises(ValueError):validate_entry('ETHUSDT',side,ctx,now,float('nan'),strategy=SMA_FIRST)
   with self.assertRaises(ValueError):validate_entry('ETHUSDT',side,ctx,now,strategy=OB175)

class ExecutionTests(unittest.TestCase):
 def service(self,folder,strategy,now):
  exchange=Exchange(lambda:now[0]);svc=TestnetSupervisor(Path(folder)/'live.sqlite',enabled=True,password_configured=True,
   client_factory=lambda *a,**k:exchange,credentials=lambda:('fixture','fixture'),clock=lambda:now[0])
  svc.configure(TestnetSettings(strategy=strategy,symbols=['ETHUSDT'],dedicated_account=True,daily_loss_pct=90,consecutive_losses=99))
  svc.activate(svc.confirmation)
  return svc,exchange
 def test_both_profiles_hold_on_opposite_and_close_via_own_trailing_with_history(self):
  for strategy,trigger in [(OB175,1.75),(SMA_FIRST,2)]:
   with self.subTest(strategy=strategy),tempfile.TemporaryDirectory() as folder:
    ctx,clock=evidence(strategy);now=[clock];svc,ex=self.service(folder,strategy,now);cfg=TestnetSettings(**svc.state['config']);stamp=ctx[context_key(strategy)]['signal_bar']
    svc._entry('ETHUSDT','Long',stamp,'fixture',cfg,ctx)
    self.assertEqual(len(ex.orders),1);link=next(iter(ex.orders));ex.fill(link);svc.monitor()
    settings=Settings(**cfg.model_dump(exclude={'margin_mode','dedicated_account'})).model_dump()
    svc.apply_signals(settings,{'ETHUSDT':dict(time=stamp-D,signal=None,mark=100)})
    opposite,_=evidence(strategy,'Short')
    svc.apply_signals(settings,{'ETHUSDT':dict(time=stamp,signal='Short',mark=100,entry_context=opposite)})
    self.assertEqual(len(ex.orders),1);self.assertFalse(svc.state['reversals'])
    self.assertTrue(any('entry signals ignored' in x['message'] for x in svc.state['events']))
    self.assertEqual(svc.state['owned']['ETHUSDT'][context_key(strategy)],ctx[context_key(strategy)])
    qty=float(ex.orders[link]['qty']);ex.prices['ETHUSDT']=100+(trigger+.2)/qty;now[0]+=5;svc.monitor()
    ex.prices['ETHUSDT']=100+(trigger+.05)/qty;now[0]+=5;svc.monitor()
    close=[o for o in ex.orders.values() if o['reduceOnly']];self.assertEqual(len(close),1)
    ex.fill(close[0]['orderLinkId']);now[0]+=5;svc.monitor()
    self.assertEqual(svc.history()['items'][0][context_key(strategy)],ctx[context_key(strategy)])
 def test_final_guard_blocks_stale_signal_before_write_for_both_profiles(self):
  for strategy in [OB175,SMA_FIRST]:
   with self.subTest(strategy=strategy),tempfile.TemporaryDirectory() as folder:
    ctx,clock=evidence(strategy);now=[clock];svc,ex=self.service(folder,strategy,now);cfg=TestnetSettings(**svc.state['config']);submit=svc.journal.submit
    def changed(*a,**kw):now[0]+=D;return submit(*a,**kw)
    with patch.object(svc.journal,'submit',side_effect=changed):svc._entry('ETHUSDT','Long',ctx[context_key(strategy)]['signal_bar'],'fixture',cfg,ctx)
    self.assertFalse(ex.orders);self.assertTrue(svc.journal.records()[-1]['result']['not_submitted'])
 def test_sma_runner_warmup_checkpoint_and_no_startup_replay(self):
  from thoth.runner import Runner
  from thoth.testnet_feed import FeedAdapter
  rows=json.loads((Path(__file__).parent/'fixtures/sma50_rejection_4h.json').read_text())['rows']
  with tempfile.TemporaryDirectory() as folder:
   now=[rows[-1]['time']+D+5];svc,ex=self.service(folder,SMA_FIRST,now);feed=FeedAdapter(svc);runner=Runner(feed,fetch=feed.fetch)
   with patch.object(ex,'candles',return_value=rows),patch('thoth.runner.time.time',side_effect=lambda:now[0]),patch('thoth.runner.time.monotonic',side_effect=lambda:now[0]):runner.cycle(paced=False)
   self.assertEqual(runner.health['status'],'ok');self.assertIn('SMA50 first',runner.health['note']);self.assertFalse(ex.orders)
