"""Synthetic execution, recovery and causal gate tests for the volatility profile."""
from pathlib import Path
import sys,json,tempfile,unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from copy import deepcopy
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
import _environment
from thoth.ob_volatility import STRATEGY,THRESHOLDS,StrengthState,validate_entry,validate_exit,schedule_block
from thoth.models import Settings,TestnetSettings
from thoth.crypto_ob_strength import apply_exit_preset
from thoth.testnet import TestnetSupervisor
from thoth.testnet_feed import FeedAdapter
from thoth.runner import Runner
from thoth.verification import strategy_fingerprint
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
 def test_defaults_overrides_and_fingerprint(self):
  c=apply_exit_preset(TestnetSettings(strategy=STRATEGY,symbols=list(THRESHOLDS)))
  self.assertEqual((c.timeframe,c.position_value,c.max_positions,c.stop_dollars),('60',50,10,1))
  edited=TestnetSettings(**{**c.model_dump(),'position_value':75,'max_positions':3,'stop_dollars':1.75,'coin_pnl_trailing_activation_dollars':1.5,'coin_pnl_trailing_drop_dollars':.2,'ob_volatility_filter_enabled':False,'ob_volatility_schedule_enabled':False})
  self.assertEqual(apply_exit_preset(edited),edited);self.assertNotEqual(strategy_fingerprint(c),strategy_fingerprint(edited))
 def test_permission_and_expiry(self):
  now=stamp(16,16)+5
  for status in ['normal','high']:validate_entry('ETHUSDT','Long',context(now,status=status),now)
  for status in ['low','unavailable']:
   with self.assertRaises(ValueError):validate_entry('ETHUSDT','Long',context(now,status=status),now)
  c=context(now);c['ob_volatility']['as_of']-=300
  with self.assertRaises(ValueError):validate_entry('ETHUSDT','Long',c,now)
  validate_entry('ETHUSDT','Long',c,now,filter_enabled=False)
  with self.assertRaises(ValueError):validate_entry('ETHUSDT','Long',context(now),now+3600)
  validate_exit('ETHUSDT','Short',context(now,'Short',7.3,'low'),now)
 def test_schedule_and_dst(self):
  for day,hours in [(12,[16,21]),(13,[16,21]),(14,list(range(24))),(15,list(range(24))),(16,[16,21]),(17,[4,8,23]),(18,[4,8,23])]:
   for h in range(24):self.assertEqual(schedule_block(stamp(day,h)) is None,h in hours)
  for day in [datetime(2026,11,1,4,tzinfo=ZoneInfo('America/New_York')),datetime(2026,11,8,4,tzinfo=ZoneInfo('America/New_York'))]:self.assertIsNone(schedule_block(day.timestamp()))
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
  self.tmp=tempfile.TemporaryDirectory();self.now=[stamp(16,16)+5];self.exchange=Exchange(lambda:self.now[0])
  self.factory=lambda *a,**k:self.exchange
  self.service=TestnetSupervisor(Path(self.tmp.name)/'live.sqlite',enabled=True,password_configured=True,client_factory=self.factory,credentials=lambda:('fixture','fixture'),clock=lambda:self.now[0])
  self.service.configure(TestnetSettings(strategy=STRATEGY,symbols=['ETHUSDT'],dedicated_account=True,daily_loss_pct=90,consecutive_losses=99))
  self.service.activate(self.service.confirmation)
 def tearDown(self):self.tmp.cleanup()
 def enter(self):
  cfg=TestnetSettings(**self.service.state['config']);self.service._entry('ETHUSDT','Long',int(self.now[0])//3600*3600-3600,'fixture',cfg,context(self.now[0]))
  self.assertEqual(len(self.exchange.orders),1,self.service.snapshot()['events']);link=next(iter(self.exchange.orders));self.exchange.fill(link);self.service.monitor();return link
 def test_low_blocks_then_protected_fill_and_recovery(self):
  cfg=TestnetSettings(**self.service.state['config'])
  self.service._entry('ETHUSDT','Long',int(self.now[0])//3600*3600-3600,'low',cfg,context(self.now[0],status='low'));self.assertFalse(self.exchange.orders)
  self.enter();self.assertGreater(float(self.service.positions()['ETHUSDT']['stopLoss']),0)
  saved=deepcopy(self.service.state['config'])
  restored=TestnetSupervisor(self.service.path,enabled=True,password_configured=True,client_factory=self.factory,credentials=lambda:('fixture','fixture'),clock=lambda:self.now[0])
  restored.activate(restored.confirmation,recovery=True)
  self.assertFalse(restored.snapshot()['entries']);self.assertEqual(restored.snapshot()['config'],saved)
  self.assertGreater(float(restored.positions()['ETHUSDT']['stopLoss']),0)
 def test_relaxed_opposite_exits_outside_hours_and_low(self):
  self.enter();self.now[0]+=3600;self.service.pause();self.assertIsNotNone(schedule_block(self.now[0]))
  cfg=Settings(**{k:v for k,v in self.service.state['config'].items() if k in Settings.model_fields}).model_dump()
  # Establish observation baseline, then fresh opposite evidence.
  self.service.apply_signals(cfg,{'ETHUSDT':dict(time=int(self.now[0])//3600*3600-7200,mark=100,signal=None)})
  self.service.apply_signals(cfg,{'ETHUSDT':dict(time=int(self.now[0])//3600*3600-3600,mark=100,signal='Short',entry_context=context(self.now[0],'Short',7.3,'low'))})
  exits=[o for o in self.exchange.orders.values() if o['reduceOnly']]
  self.assertEqual(len(exits),1,self.service.snapshot()['events']);self.assertFalse(self.service.state['reversals'])
 def test_feed_ignores_forming_candle_and_preserves_window(self):
  now=self.now[0];end=int(now)//300*300
  rows=[dict(time=end-(305-j)*300,open=100.,high=101.,low=99.,close=100.,volume=10.) for j in range(305)]
  forming=dict(time=end,open=100.,high=999.,low=1.,close=200.,volume=9999.)
  feed=FeedAdapter(self.service)
  with patch.object(self.exchange,'candles',return_value=rows+[forming]) as fetch:
   proof=feed.volatility_inputs('ETHUSDT',now)
   fetch.assert_called_once_with('ETHUSDT','5',limit=306)
  self.assertEqual(proof['status'],'normal');self.assertEqual(proof['as_of'],end)
  with patch.object(self.exchange,'candles',return_value=rows):self.assertEqual(proof,feed.volatility_inputs('ETHUSDT',now))
 def test_feed_reuses_current_closed_proof_but_refreshes_at_boundary(self):
  now=self.now[0];end=int(now)//300*300
  rows=[dict(time=end-(305-j)*300,open=100.,high=101.,low=99.,close=100.,volume=10.) for j in range(305)]
  feed=FeedAdapter(self.service)
  with patch.object(self.exchange,'candles',return_value=rows) as fetch:
   a=feed.volatility_inputs('ETHUSDT',now);b=feed.volatility_inputs('ETHUSDT',now+10)
   self.assertEqual(a,b);self.assertEqual(fetch.call_count,1)
   feed.volatility_inputs('ETHUSDT',now+300);self.assertEqual(fetch.call_count,2)
 def test_submission_guard_rejects_expired_5m_permission(self):
  original=self.service.journal.submit
  def changed(*args,**kwargs):
   self.now[0]+=300
   return original(*args,**kwargs)
  cfg=TestnetSettings(**self.service.state['config']);now=self.now[0]
  with patch.object(self.service.journal,'submit',side_effect=changed):
   self.service._entry('ETHUSDT','Long',int(now)//3600*3600-3600,'expired-volatility',cfg,context(now))
  self.assertFalse(self.exchange.orders)
 def test_runner_uses_new_state(self):
  rows=json.loads((ROOT/'tests/fixtures/crypto_ob_all50_1h.json').read_text())['rows'][:60]
  cfg=Settings(strategy=STRATEGY,symbols=['ETHUSDT']);runner=Runner(FeedAdapter(self.service))
  result,_=runner.analysis('ETHUSDT',cfg,rows,rows[-1]['time']+3605)
  self.assertEqual(result[-1]['crypto_ob_strength']['strategy'],STRATEGY)
if __name__=='__main__':unittest.main(verbosity=2)
