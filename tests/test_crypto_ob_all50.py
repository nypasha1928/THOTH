"""All50 no-SMA close-only preset; source parity and synthetic account checks."""
import json,tempfile,unittest
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
from thoth.crypto_ob_all50 import STRATEGY,LIST,THRESHOLDS,EXIT_THRESHOLDS,StrengthState,validate_entry,validate_exit
from thoth.crypto_ob_strength import apply_exit_preset
from thoth.models import Settings,TestnetSettings
from thoth.testnet import TestnetSupervisor
from thoth.testnet_feed import FeedAdapter
from thoth.runner import Runner
from thoth.indicator import evaluate
from test_testnet import Exchange
D=3600

def context(now,side='Long',width=8,symbol='ETHUSDT'):
 f=dict(side=side,block_high=100.,block_low=100.-width,block_width=width)
 return dict(crypto_ob_strength=dict(strategy=STRATEGY,symbol=symbol,timeframe='60',signal_bar=int(now)//D*D-D,
  closed_at=int(now)//D*D,entry_minimum=THRESHOLDS[symbol],exit_minimum=EXIT_THRESHOLDS[symbol],exit_ratio='32/33',
  entry_formation={**f,'minimum_strength':THRESHOLDS[symbol]} if width>=THRESHOLDS[symbol] else None,
  exit_formation={**f,'minimum_strength':EXIT_THRESHOLDS[symbol]} if width>=EXIT_THRESHOLDS[symbol] else None,
  close=100,sma200=None))

class PolicyTests(unittest.TestCase):
 def test_all50_selection_defaults_then_editable_values(self):
  from thoth.crypto_ob_strength import STRATEGY as ORIGINAL,THRESHOLDS as ORIGINAL_THRESHOLDS
  before=dict(ORIGINAL_THRESHOLDS)
  cfg=apply_exit_preset(Settings(strategy=STRATEGY,symbols=list(THRESHOLDS),active_symbol_list=LIST,leverage=18,daily_loss_pct=35))
  self.assertEqual(len(cfg.symbols),50);self.assertEqual(len(cfg.saved_symbol_lists[LIST]),50)
  self.assertEqual((cfg.timeframe,cfg.opposite_action,cfg.position_value,cfg.max_positions,cfg.stop_dollars),('60','close_only',50,10,.5))
  self.assertEqual((cfg.coin_pnl_trailing_activation_dollars,cfg.coin_pnl_trailing_drop_dollars),(2,.1))
  self.assertFalse(cfg.coin_breakeven_enabled or cfg.pnl_trailing_enabled or cfg.sma_enabled)
  edited=Settings(**{**cfg.model_dump(),'position_value':60,'max_positions':25,'stop_dollars':.7,'coin_pnl_trailing_enabled':False,'coin_pnl_trailing_activation_dollars':1.5,'coin_pnl_trailing_drop_dollars':.2})
  self.assertEqual(apply_exit_preset(edited),edited);self.assertEqual((edited.leverage,edited.daily_loss_pct),(18,35))
  self.assertEqual(ORIGINAL_THRESHOLDS,before)
  with self.assertRaisesRegex(ValueError,'original/no-hour-block SMA200 profiles support 15'):
   Settings(strategy=ORIGINAL,symbols=list(THRESHOLDS))
  with self.assertRaisesRegex(ValueError,'No tested all50 strength'):Settings(strategy=STRATEGY,symbols=['NVDAUSDT'])
 def test_zero_minima_and_no_sma_permission_or_entry_hour_gate(self):
  now=1792162805
  for symbol in ['INJUSDT','WLDUSDT']:
   self.assertEqual(THRESHOLDS[symbol],0)
   for side in ['Long','Short']:validate_entry(symbol,side,context(now,side,1,symbol),now)
  d=context(now);d['crypto_ob_strength']['sma200']=float('nan')
  validate_entry('ETHUSDT','Long',d,now) # SMA is not consulted
 def test_entry_strength_and_relaxed_exit_are_independent(self):
  now=1792162805;ctx=context(now,'Short',7.3)
  validate_exit('ETHUSDT','Short',ctx,now)
  with self.assertRaises(ValueError):validate_entry('ETHUSDT','Short',ctx,now)
  with self.assertRaises(ValueError):validate_exit('ETHUSDT','Short',ctx,now+D)
  with self.assertRaises(ValueError):validate_exit('BTCUSDT','Short',ctx,now)
  broken=deepcopy(ctx);broken['crypto_ob_strength']['exit_formation']['block_high']=float('nan')
  with self.assertRaises(ValueError):validate_exit('ETHUSDT','Short',broken,now)
 def test_public_fixture_checkpoint_replay_closed_only(self):
  data=json.loads((Path(__file__).parent/'fixtures/crypto_ob_all50_1h.json').read_text());state=StrengthState(data['symbol']);found=[]
  for i,r in enumerate(data['rows']):
   out=state.step(r);d=out['crypto_ob_strength']
   found.append(dict(time=r['time'],entry_side=(d['entry_formation'] or {}).get('side'),exit_side=(d['exit_formation'] or {}).get('side')))
   if i%13==0:state=StrengthState(data['symbol'],json.loads(json.dumps(state.checkpoint())))
  self.assertEqual(found,data['expected'])
  self.assertEqual(len(evaluate(data['rows'],Settings(strategy=STRATEGY,symbols=[data['symbol']]),data['rows'][-1]['time']+D-1,symbol=data['symbol'])),len(data['rows'])-1)
  with self.assertRaises(ValueError):StrengthState('ETHUSDT',state.checkpoint())

class ExecutionTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.now=[1792162805.];self.exchange=Exchange(lambda:self.now[0])
  self.service=TestnetSupervisor(Path(self.tmp.name)/'live.sqlite',enabled=True,password_configured=True,
   client_factory=lambda *a,**k:self.exchange,credentials=lambda:('fixture','fixture'),clock=lambda:self.now[0])
  self.service.configure(TestnetSettings(strategy=STRATEGY,symbols=['ETHUSDT'],dedicated_account=True,daily_loss_pct=90,consecutive_losses=99))
  self.service.activate(self.service.confirmation)
  self.cfg=Settings(**{k:v for k,v in self.service.state['config'].items() if k in Settings.model_fields}).model_dump()
 def tearDown(self):self.tmp.cleanup()
 def enter(self):
  self.service._entry('ETHUSDT','Long',int(self.now[0])//D*D-D,'fixture',TestnetSettings(**self.service.state['config']),context(self.now[0]))
  self.assertEqual(len(self.exchange.orders),1);link=next(iter(self.exchange.orders));self.exchange.fill(link);self.service.monitor();return link
 def test_opposite_weaker_formation_exits_during_pause_and_never_reverses(self):
  self.enter();self.service.apply_signals(self.cfg,{'ETHUSDT':dict(time=int(self.now[0])//D*D-D,signal=None,mark=100)})
  self.service.pause();self.now[0]+=D;ctx=context(self.now[0],'Short',7.3)
  self.service.apply_signals(self.cfg,{'ETHUSDT':dict(time=int(self.now[0])//D*D-D,signal='Short',mark=100,entry_context=ctx)})
  close=[o for o in self.exchange.orders.values() if o['reduceOnly']];self.assertEqual(len(close),1);self.assertFalse(self.service.state['reversals'])
  self.exchange.fill(close[0]['orderLinkId']);self.now[0]+=5;self.service.monitor()
  self.assertFalse(self.service.state['owned']);self.assertEqual(len(self.exchange.orders),2)
  self.assertEqual(self.service.history()['items'][0]['crypto_ob_strength']['strategy'],STRATEGY)
 def test_unqualified_flat_entry_never_submits_and_no_startup_replay(self):
  self.service._entry('ETHUSDT','Long',int(self.now[0])//D*D-D,'fixture',TestnetSettings(**self.service.state['config']),context(self.now[0],width=7.3))
  self.assertFalse(self.exchange.orders)
  self.service.apply_signals(self.cfg,{'ETHUSDT':dict(time=int(self.now[0])//D*D-D,signal='Long',mark=100,entry_context=context(self.now[0]))})
  self.assertFalse(self.exchange.orders)
 def test_edited_trailing_remains_active_while_entries_paused(self):
  self.service.pause();cfg=TestnetSettings(**{**self.service.state['config'],'coin_pnl_trailing_activation_dollars':1.25,'coin_pnl_trailing_drop_dollars':.2,'stop_dollars':.7})
  self.service.configure(cfg);self.service.activate(self.service.confirmation);self.enter();self.service.pause()
  self.exchange.prices['ETHUSDT']=103;self.now[0]+=5;self.service.monitor()
  self.exchange.prices['ETHUSDT']=102.5;self.now[0]+=5;self.service.monitor()
  self.assertEqual(len([o for o in self.exchange.orders.values() if o['reduceOnly']]),1)
  self.assertEqual(self.service.state['config']['stop_dollars'],.7)
 def test_submission_boundary_and_protected_switch_guard(self):
  original=self.service.journal.submit
  def changed(*a,**kw):self.now[0]+=D;return original(*a,**kw)
  with patch.object(self.service.journal,'submit',side_effect=changed):
   self.service._entry('ETHUSDT','Long',int(self.now[0])//D*D-D,'fixture',TestnetSettings(**self.service.state['config']),context(self.now[0]))
  self.assertFalse(self.exchange.orders)
  self.enter();self.service.pause()
  with self.assertRaises(ValueError):self.service.configure(TestnetSettings(**{**self.service.state['config'],'strategy':'crypto_ob_strength_1h_close'}))
 def test_runner_and_feed_need_no_daily_or_sma_history(self):
  rows=json.loads((Path(__file__).parent/'fixtures/crypto_ob_all50_1h.json').read_text())['rows'][:60]
  self.now[0]=rows[-1]['time']+D+5;feed=FeedAdapter(self.service);runner=Runner(feed,fetch=feed.fetch)
  with patch.object(self.exchange,'candles',return_value=rows),patch('thoth.runner.time.time',side_effect=lambda:self.now[0]),patch('thoth.runner.time.monotonic',side_effect=lambda:self.now[0]):runner.cycle(paced=False)
  self.assertEqual(runner.health['status'],'ok');self.assertIn('NO SMA',runner.health['note']);self.assertFalse(self.exchange.orders)
  snapshot=self.service.snapshot();self.assertTrue(snapshot['entry_filters']['crypto_ob_all50']['enabled']);self.assertFalse(snapshot['entry_filters']['sma200']['enabled'])
