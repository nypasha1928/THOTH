"""ATR Dynamic Action: deterministic math and fake-exchange protection/recovery."""
import tempfile,time,threading,unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from thoth.atr_trailing import measure,advance
from thoth.atr_feed import ATRFeed
from thoth.models import TestnetSettings
from thoth.position_controls import PositionTrailingEdit,dollar_defaults
from thoth.testnet import TestnetSupervisor
from thoth.bybit_testnet import dec,BybitError
from thoth.portfolio_trailing import new_state
import test_testnet as fixtures
NOW=1792152005.
def candles(interval='1',now=NOW,n=30):
 step={'1':60,'5':300,'15':900,'30':1800,'60':3600}[interval];end=int(now)//step*step
 return [dict(time=end-(n-i)*step,open=100.,high=100.1,low=99.9,close=100.,volume=1.) for i in range(n)]
def config():return dollar_defaults(TestnetSettings(coin_pnl_trailing_enabled=True,coin_pnl_trailing_action='atr',coin_pnl_trailing_activation_dollars=1).model_dump())
def position(mark=102,side='Buy'):
 return dict(side=side,avgPrice='100',size='.5',markPrice=str(mark),unrealisedPnl=str((mark-100)*(.5 if side=='Buy' else -.5)))
class Math(unittest.TestCase):
 def test_completed_atr_wilder_and_no_future_candle(self):
  rows=candles();packet=measure(rows,'1',14,NOW);self.assertAlmostEqual(float(packet['atr']),.2)
  rows.append(dict(time=int(NOW)//60*60,open=100,high=999999,low=1,close=100))
  self.assertEqual(measure(rows,'1',14,NOW),packet)
 def test_missing_stale_duplicate_off_grid_zero_and_bad_ohlc_rejected(self):
  cases=[candles()[:-1],candles(n=10)]
  r=candles();r.pop(15);cases.append(r)
  r=candles();r[5]['time']+=1;cases.append(r)
  r=candles();r[5]['high']=99;cases.append(r)
  r=candles();r[5]['close']=float('nan');cases.append(r)
  r=candles();r[5]['time']=r[4]['time'];cases.append(r)
  r=candles();[x.update(high=100,low=100) for x in r];cases.append(r)
  for rows in cases:
   with self.assertRaises(ValueError):measure(rows,'1',14,NOW)
 def test_trigger_is_dollars_not_atr_price_or_early_breakeven(self):
  cfg=config();p=measure(candles(),'1',14,NOW)
  state,target=advance({},cfg,position(101),NOW,{},99,'.1',NOW,p)
  self.assertFalse(state['active']);self.assertIsNone(target)
  state,target=advance(state,cfg,position(102),NOW,{},99,'.1',NOW,p)
  self.assertTrue(state['active']);self.assertEqual(dec(target),dec('101.5'))
  self.assertAlmostEqual(float(state['distance_dollars']),.25)
 def test_ratchet_never_loosens_long_short_or_after_restart(self):
  for side,mark,stop in [('Buy',102,99),('Sell',98,101)]:
   pkt=measure(candles(),'1',14,NOW)
   state,target=advance({},config(),position(mark,side),NOW,{},stop,'.1',NOW,pkt)
   prior=target;pkt['atr']='10'
   state,target=advance(deepcopy(state),config(),position(mark,side),NOW,{'stop':prior},stop,'.1',NOW+1,pkt)
   self.assertEqual(target,prior)
 def test_prior_verified_and_pending_stops_are_retained(self):
  state,target=advance({},config(),position(102),NOW,{'stop':'101.6','pending_stop':'101.8'},99,'.1',NOW,measure(candles(),'1',14,NOW))
  self.assertEqual(dec(target),dec('101.8'))
 def test_entry_partial_candle_high_does_not_precede_the_cycle(self):
  pkt=measure(candles(),'1',14,NOW);pkt['bars']=((int(NOW)//60*60-60,999.,1.),)
  state,target=advance({},config(),position(102),NOW-10,{},99,'.1',NOW,pkt)
  self.assertEqual(state['peak_price'],'102')
 def test_outage_and_wrong_clock_keep_stop_but_still_detect_cross(self):
  for packet in (None,dict(measure(candles(),'1',14,NOW),interval='5')):
   state,target=advance(dict(active=True,peak='1',peak_price='102',stop_price='101.5'),config(),position(101.4),NOW,{'stop':'101.5'},99,'.1',NOW,packet,'fixture outage')
   self.assertEqual(state['status'],'waiting_data');self.assertTrue(state['triggered']);self.assertEqual(dec(target),dec('101.5'))
 def test_invalid_params_and_method_mix_rejected(self):
  for kw in [dict(coin_atr_period=1),dict(coin_atr_multiplier=0),dict(coin_atr_multiplier=float('nan')),dict(coin_atr_timeframe='D'),dict(coin_pnl_trailing_enabled=True,coin_pnl_trailing_action='atr',trailing_enabled=True)]:
   with self.assertRaises(ValueError):TestnetSettings(**kw)
  with self.assertRaises(ValueError):PositionTrailingEdit(position_id='x',revision=0,method='atr',atr_period=500)

 def test_api_atr_default_trigger_and_legacy_paper_rejection(self):
     edit=PositionTrailingEdit(position_id='fixture',revision=0,method='atr')
     self.assertEqual(edit.activation_dollars,1)
     from thoth.engine import Engine
     with tempfile.TemporaryDirectory() as folder:
         with self.assertRaisesRegex(ValueError,'account supervisor'):
             Engine(Path(folder)/'legacy.sqlite').configure(TestnetSettings(coin_pnl_trailing_enabled=True,coin_pnl_trailing_action='atr'))

class Feed(unittest.TestCase):
 def test_nonblocking_cache_and_no_stale_packet_after_boundary(self):
  now=[NOW];gate=threading.Event();calls=[]
  class Client:
   def candles(self,symbol,interval,limit):calls.append(symbol);gate.wait(2);return candles(interval,now[0])
  client=Client();feed=ATRFeed();self.addCleanup(feed.close)
  started=time.monotonic();packet,error=feed.get(client,'BTCUSDT','1',14,lambda:now[0]);self.assertIsNone(packet);self.assertLess(time.monotonic()-started,.2)
  gate.set()
  for _ in range(100):
   packet,error=feed.get(client,'BTCUSDT','1',14,lambda:now[0])
   if packet:break
   time.sleep(.005)
  self.assertIsNotNone(packet);self.assertEqual(len(calls),1)
  gate.clear();now[0]+=60;packet,error=feed.get(client,'BTCUSDT','1',14,lambda:now[0]);self.assertIsNone(packet);gate.set()
 def test_bounded_pending_admissions(self):
  gate=threading.Event()
  class Client:
   def candles(self,*a,**kw):gate.wait(2);return candles()
  feed=ATRFeed();self.addCleanup(feed.close);client=Client()
  for i in range(30):feed.get(client,str(i),'1',14,lambda:NOW)
  self.assertLessEqual(len(feed.pending),4);gate.set()

 def test_finished_closed_position_requests_do_not_block_new_coins(self):
     class Client:
         def candles(self,*a,**kw):return candles()
     client=Client();feed=ATRFeed();self.addCleanup(feed.close)
     for i in range(4):feed.get(client,str(i),'1',14,lambda:NOW)
     for _ in range(100):
         if all(f.done() for f in feed.pending.values()):break
         time.sleep(.005)
     feed.get(client,'new-coin','1',14,lambda:NOW)
     self.assertTrue(any(k[1]=='new-coin' for k in feed.pending))

class SyncFeed:
 def __init__(self):self.error=None;self.atr=None
 def close(self):pass
 def get(self,client,symbol,interval,period,clock):
  if self.error:return None,self.error
  packet=measure(candles(interval,clock(),max(30,period+1)),interval,period,clock())
  if self.atr:packet['atr']=self.atr
  return packet,None

class Execution(unittest.TestCase):
 activate=fixtures.TestnetIntegration.activate
 signal=fixtures.TestnetIntegration.signal
 enter=fixtures.TestnetIntegration.enter
 fill_closes=fixtures.TestnetIntegration.fill_closes
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'atr.sqlite';self.now=[NOW]
  self.exchange=fixtures.Exchange(lambda:self.now[0]);self.service=self.create()
  self.cfg=TestnetSettings(dedicated_account=True,sma_exit_enabled=False,daily_loss_pct=90,consecutive_losses=99,stop_dollars=.5,
      coin_pnl_trailing_enabled=True,coin_pnl_trailing_action='atr',coin_pnl_trailing_activation_dollars=1)
  self.service.configure(self.cfg)
 def create(self):
  s=TestnetSupervisor(self.path,enabled=True,password_configured=True,client_factory=lambda *a,**k:self.exchange,credentials=lambda:('fixture','fixture'),clock=lambda:self.now[0]);s.atr_feed=SyncFeed();return s
 def tearDown(self):self.temp.cleanup()
 def arm(self):self.enter();self.exchange.prices['BTCUSDT']=102;self.service.monitor();return self.service.load()['owned']['BTCUSDT']
 def test_exchange_stop_verified_only_after_one_dollar(self):
  self.enter();self.exchange.prices['BTCUSDT']=101.9;self.service.monitor()
  self.assertEqual(dec(self.exchange.active['BTCUSDT']['stopLoss']),dec('99'))
  self.exchange.prices['BTCUSDT']=102;self.service.monitor();o=self.service.load()['owned']['BTCUSDT']
  self.assertTrue(o['coin_pnl_trailing']['active']);self.assertEqual(dec(o['trailing']['stop']),dec('101.5'))
  self.assertEqual(self.exchange.active['BTCUSDT']['stopLoss'],o['trailing']['stop'])
 def test_only_own_coin_closes_and_entry_permission_retained(self):
  self.enter();self.enter('ETHUSDT');self.exchange.prices['BTCUSDT']=102;self.service.monitor()
  self.exchange.prices['BTCUSDT']=101.4;self.service.monitor()
  orders=[o for o in self.exchange.orders.values() if o['reduceOnly']]
  self.assertEqual([o['symbol'] for o in orders],['BTCUSDT']);self.assertTrue(self.service.state['entries'])
 def test_defaults_change_does_not_alter_open_position(self):
  o=self.arm();self.service.pause();before=deepcopy(o)
  self.cfg=TestnetSettings(**{**self.service.state['config'],'coin_pnl_trailing_action':'fixed','coin_atr_multiplier':5,'coin_pnl_trailing_activation_dollars':2})
  self.service.configure(self.cfg);o=self.service.load()['owned']['BTCUSDT']
  self.assertEqual(o['coin_trailing_config'],before['coin_trailing_config']);self.assertEqual(o['coin_pnl_trailing'],before['coin_pnl_trailing'])
 def test_volatility_spike_or_data_outage_cannot_loosen(self):
  o=self.arm();stop=o['trailing']['stop'];self.service.atr_feed.atr='10';self.service.monitor()
  self.assertEqual(self.exchange.active['BTCUSDT']['stopLoss'],stop)
  self.service.atr_feed.error='fixture outage';self.exchange.prices['BTCUSDT']=103;self.service.monitor()
  self.assertEqual(self.exchange.active['BTCUSDT']['stopLoss'],stop)
  self.assertEqual(self.service.load()['owned']['BTCUSDT']['coin_pnl_trailing']['status'],'waiting_data')
 def test_restart_and_missing_owner_recovery_keep_ratchet(self):
  o=self.arm();before=deepcopy(o);self.service=self.create();self.service.activate(self.service.confirmation,recovery=True);self.service.monitor()
  self.assertEqual(self.service.load()['owned']['BTCUSDT']['coin_pnl_trailing']['stop_price'],before['coin_pnl_trailing']['stop_price'])
  self.service.state['owned'].clear();self.service.save();self.service.monitor();o=self.service.load()['owned']['BTCUSDT']
  self.assertEqual(o['coin_trailing_config'],before['coin_trailing_config']);self.assertEqual(o['trailing']['stop'],before['trailing']['stop'])
 def test_method_change_retains_verified_stop_and_ownership(self):
  o=self.arm();stop=o['trailing']['stop'];link=o['link']
  self.service.edit_position_trailing('BTCUSDT',PositionTrailingEdit(position_id=link,revision=0,method='off'))
  self.service.monitor();o=self.service.load()['owned']['BTCUSDT']
  self.assertEqual(o['link'],link);self.assertEqual(o['trailing']['stop'],stop);self.assertEqual(self.exchange.active['BTCUSDT']['stopLoss'],stop)
 def test_failed_exchange_stop_readback_closes_only_own_position(self):
  self.enter();self.exchange.fail_stop=True;self.exchange.prices['BTCUSDT']=102;self.service.monitor()
  self.assertTrue(any(o['reduceOnly'] for o in self.exchange.orders.values()));self.assertIn('BTCUSDT',self.service.state['blocked_symbols'])
 def test_timeout_after_successful_stop_write_is_reconciled(self):
  self.enter();original=self.exchange.request
  def request(method,path,params,private=False):
   result=original(method,path,params,private)
   if method=='POST' and path=='/v5/position/trading-stop':raise TimeoutError('fixture lost acknowledgement')
   return result
  with patch.object(self.exchange,'request',side_effect=request):
   self.exchange.prices['BTCUSDT']=102;self.service.monitor()
  o=self.service.load()['owned']['BTCUSDT'];self.assertIsNone(o['trailing']['pending_stop']);self.assertFalse(any(o['reduceOnly'] for o in self.exchange.orders.values()))
 def test_pending_intent_survives_interrupted_readback_and_restart(self):
  self.enter();original=self.exchange.request
  def request(method,path,params,private=False):
   if method=='GET' and path=='/v5/position/list' and params.get('symbol'):raise TimeoutError('fixture readback unavailable')
   return original(method,path,params,private)
  self.exchange.prices['BTCUSDT']=102
  with patch.object(self.exchange,'request',side_effect=request):
   with self.assertRaises(TimeoutError):self.service.monitor()
  self.service=self.create();self.service.activate(self.service.confirmation,recovery=True);self.service.monitor()
  o=self.service.load()['owned']['BTCUSDT'];self.assertIsNone(o['trailing']['pending_stop']);self.assertEqual(o['trailing']['stop'],self.exchange.active['BTCUSDT']['stopLoss'])

 def test_short_stop_and_close_use_actual_position_direction(self):
     self.enter(side='Short');self.exchange.prices['BTCUSDT']=98;self.service.monitor()
     self.assertEqual(dec(self.exchange.active['BTCUSDT']['stopLoss']),dec('98.5'))
     self.exchange.prices['BTCUSDT']=98.6;self.service.monitor()
     close=next(o for o in self.exchange.orders.values() if o['reduceOnly'])
     self.assertEqual(close['side'],'Buy');self.assertEqual(close['symbol'],'BTCUSDT')
 def test_strategy_switch_keeps_original_atr_position_and_stop(self):
     self.arm();self.service.pause();old=self.service.load()['owned']['BTCUSDT'];link=old['link']
     self.cfg=TestnetSettings(**{**self.service.state['config'],'strategy':'sma_7_50','coin_pnl_trailing_action':'fixed','retain_open_positions':True})
     self.service.configure(self.cfg);self.exchange.prices['BTCUSDT']=103;self.service.monitor()
     owner=self.service.load()['owned']['BTCUSDT']
     self.assertEqual(owner['link'],link);self.assertEqual(owner['coin_trailing_config']['action'],'atr')
     self.assertTrue(owner.get('retained_group'));self.assertEqual(dec(owner['trailing']['stop']),dec('102.5'))
 def test_position_edit_atr_defaults_and_revision_are_scoped(self):
     self.enter();owner=self.service.load()['owned']['BTCUSDT'];identity=owner['link']
     self.service.edit_position_trailing('BTCUSDT',PositionTrailingEdit(position_id=identity,revision=0,method='atr',atr_timeframe='5',atr_period=20,atr_multiplier=3))
     saved=self.service.load()['owned']['BTCUSDT'];self.assertEqual(saved['coin_trailing_config']['activation'],1)
     self.assertEqual(saved['coin_trailing_config']['atr_timeframe'],'5')
     with self.assertRaisesRegex(ValueError,'changed'):
         self.service.edit_position_trailing('BTCUSDT',PositionTrailingEdit(position_id=identity,revision=0,method='off'))
 def test_atr_uses_dynamic_distance_not_hidden_fixed_giveback(self):
     self.enter();self.exchange.prices['BTCUSDT']=103;self.service.monitor()
     self.assertEqual(dec(self.exchange.active['BTCUSDT']['stopLoss']),dec('102.5'))
     self.exchange.prices['BTCUSDT']=102.7;self.service.monitor()
     self.assertFalse(any(o['reduceOnly'] for o in self.exchange.orders.values()))
     state=self.service.load()['owned']['BTCUSDT']['coin_pnl_trailing']
     self.assertEqual(dec(state['threshold']),dec('1.25'))
     self.exchange.prices['BTCUSDT']=102.4;self.service.monitor()
     self.assertTrue(any(o['reduceOnly'] for o in self.exchange.orders.values()))
 def test_atr_parameter_edit_cannot_loosen_already_verified_stop(self):
     owner=self.arm();stop=owner['trailing']['stop']
     self.service.edit_position_trailing('BTCUSDT',PositionTrailingEdit(position_id=owner['link'],revision=0,method='atr',atr_multiplier=10))
     self.service.monitor();self.assertEqual(self.exchange.active['BTCUSDT']['stopLoss'],stop)
