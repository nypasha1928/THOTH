"""Synthetic execution and signal-time checks for customer OB Strength 1h."""
from pathlib import Path
import sys,json,tempfile,unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from copy import deepcopy
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
import _environment
from thoth.ob_volatility import STRATEGY,THRESHOLDS,StrengthState,validate_entry,validate_exit
from thoth.models import Settings,TestnetSettings
from thoth.crypto_ob_strength import apply_exit_preset
from thoth.testnet import TestnetSupervisor
from thoth.testnet_feed import FeedAdapter
from thoth.runner import Runner
from thoth.signal_alerts import read_alerts
from test_testnet import Exchange
from test_crypto_ob_all50 import context as old_context

def context(now,side='Long',width=8,status='normal'):
 c=old_context(now,side,width);c['crypto_ob_strength']['strategy']=STRATEGY
 c['ob_volatility']=dict(symbol='ETHUSDT',timeframe='5',status=status,as_of=int(now)//300*300)
 return c

def stamp(day,hour):return datetime(2026,10,day,hour,tzinfo=ZoneInfo('America/New_York')).timestamp()

class PolicyTests(unittest.TestCase):
 def test_frozen_threshold_provenance(self):
  source=json.loads((ROOT/'docs/review/ob-volatility/context.json').read_text())
  self.assertEqual(source['thresholds'],THRESHOLDS);self.assertEqual(len(THRESHOLDS),50)
 def test_defaults_and_overrides(self):
  c=apply_exit_preset(TestnetSettings(strategy=STRATEGY,symbols=list(THRESHOLDS)))
  self.assertEqual((c.timeframe,c.position_value,c.max_positions,c.stop_dollars),('60',50,10,1))
  edited=TestnetSettings(**{**c.model_dump(),'position_value':75,'max_positions':3,'stop_dollars':1.75,'coin_pnl_trailing_activation_dollars':1.5,'coin_pnl_trailing_drop_dollars':.2,'ob_volatility_filter_enabled':False,'ob_volatility_schedule_enabled':False})
  self.assertEqual(apply_exit_preset(edited),edited)
 def test_full_entry_threshold_and_close_only_threshold(self):
  now=stamp(16,16)+5
  validate_entry('ETHUSDT','Long',context(now,status='low'),now)
  with self.assertRaises(ValueError):validate_entry('ETHUSDT','Short',context(now,'Short',7.3),now)
  with self.assertRaises(ValueError):validate_entry('ETHUSDT','Long',context(now),now+3600)
  validate_exit('ETHUSDT','Short',context(now,'Short',7.3),now)
 def test_checkpoint_and_native_analysis(self):
  data=json.loads((ROOT/'tests/fixtures/crypto_ob_all50_1h.json').read_text());rows=data['rows'];state=StrengthState(data['symbol'])
  for row in rows[:20]:state.step(row)
  recovered=StrengthState(data['symbol'],state.checkpoint())
  self.assertEqual(recovered.step(rows[20]),state.step(rows[20]))
  self.assertEqual(recovered.checkpoint()['identity']['strategy'],STRATEGY)
  bad=deepcopy(state.checkpoint());bad['identity']['strategy']='crypto_ob_strength_1h_all50_closeonly'
  with self.assertRaises(ValueError):StrengthState(data['symbol'],bad)

class ExecutionTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.now=[stamp(16,13)+5];self.exchange=Exchange(lambda:self.now[0])
  self.factory=lambda *a,**k:self.exchange
  self.service=TestnetSupervisor(Path(self.tmp.name)/'live.sqlite',enabled=True,password_configured=True,client_factory=self.factory,credentials=lambda:('fixture','fixture'),clock=lambda:self.now[0])
  self.service.configure(TestnetSettings(strategy=STRATEGY,symbols=['ETHUSDT'],dedicated_account=True,daily_loss_pct=90,consecutive_losses=99))
  self.service.activate(self.service.confirmation)
 def tearDown(self):self.tmp.cleanup()
 def enter(self):
  cfg=TestnetSettings(**self.service.state['config']);self.service._entry('ETHUSDT','Long',int(self.now[0])//3600*3600-3600,'fixture',cfg,context(self.now[0]))
  self.assertEqual(len(self.exchange.orders),1,self.service.snapshot()['events']);link=next(iter(self.exchange.orders));self.exchange.fill(link);self.service.monitor();return link
 def test_protected_fill_and_recovery(self):
  cfg=TestnetSettings(**self.service.state['config'])
  for hour in range(168):
   self.now[0]=stamp(12,0)+hour*3600+5
   self.assertFalse(self.service._schedule_entry_reason(cfg))
  self.now[0]=stamp(16,13)+5
  self.enter();self.assertGreater(float(self.service.positions()['ETHUSDT']['stopLoss']),0)
  saved=deepcopy(self.service.state['config'])
  restored=TestnetSupervisor(self.service.path,enabled=True,password_configured=True,client_factory=self.factory,credentials=lambda:('fixture','fixture'),clock=lambda:self.now[0])
  restored.activate(restored.confirmation,recovery=True)
  self.assertFalse(restored.snapshot()['entries']);self.assertEqual(restored.snapshot()['config'],saved)
  self.assertGreater(float(restored.positions()['ETHUSDT']['stopLoss']),0)
 def test_relaxed_opposite_exits_while_paused(self):
  self.enter();self.now[0]+=3600;self.service.pause()
  cfg=Settings(**{k:v for k,v in self.service.state['config'].items() if k in Settings.model_fields}).model_dump()
  # Establish observation baseline, then fresh opposite evidence.
  self.service.apply_signals(cfg,{'ETHUSDT':dict(time=int(self.now[0])//3600*3600-7200,mark=100,signal=None)})
  self.service.apply_signals(cfg,{'ETHUSDT':dict(time=int(self.now[0])//3600*3600-3600,mark=100,signal='Short',entry_context=context(self.now[0],'Short',7.3,'low'))})
  exits=[o for o in self.exchange.orders.values() if o['reduceOnly']]
  self.assertEqual(len(exits),1,self.service.snapshot()['events']);self.assertFalse(self.service.state['reversals'])
 def test_signal_page_uses_close_and_keeps_candle_identity(self):
  opened=stamp(16,12)
  self.service._signal_decision('ETHUSDT','qualified',dict(time=opened,signal='Long'))
  self.service._signal_decision('ETHUSDT','updated',dict(time=opened,signal='Long'))
  alerts=read_alerts(self.service.path)['items']
  self.assertEqual(len(alerts),1)
  self.assertEqual(alerts[0]['observed_at'],opened)
  self.assertEqual(alerts[0]['signal_time'],stamp(16,13))
  with self.service.db() as db:
   saved=[json.loads(row[0]) for row in db.execute('SELECT payload FROM signal_decisions')]
  self.assertTrue(all('signal_time' not in row for row in saved))
  self.assertEqual(len({row['alert_key'] for row in saved}),1)
 def test_runner_uses_new_state(self):
  rows=json.loads((ROOT/'tests/fixtures/crypto_ob_all50_1h.json').read_text())['rows'][:60]
  cfg=Settings(strategy=STRATEGY,symbols=['ETHUSDT']);runner=Runner(FeedAdapter(self.service))
  result,_=runner.analysis('ETHUSDT',cfg,rows,rows[-1]['time']+3605)
  self.assertEqual(result[-1]['crypto_ob_strength']['strategy'],STRATEGY)
if __name__=='__main__':unittest.main(verbosity=2)
