"""Closed-4h retest research parity and synthetic execution; no exchange network."""
import json, tempfile, unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from thoth.ob_second_rejection import STRATEGY, DURATION as D, RetestState, validate_entry, reference
from thoth.crypto_ob_strength import apply_exit_preset
from thoth.models import Settings, TestnetSettings, PaperOrder
from thoth.engine import Engine
from thoth.testnet import TestnetSupervisor
from test_testnet import Exchange
BASE=1791720000

def row(t,low=99,high=101,close=100,volume=10):
    return dict(time=t,open=close,high=high,low=low,close=close,volume=volume)
def seeded(side='Long'):
    state=RetestState('ETHUSDT')
    for i in range(14):state.step(row(BASE+i*D))
    t=BASE+14*D
    state.zones=[dict(id='ETHUSDT:240:1',side=side,high=95 if side=='Long' else 110,
        low=90 if side=='Long' else 105,formed_at=t,pivot_time=t-D,visits=0,armed=True,first_visit=None,separation=None)]
    state.serial=1
    return state,t

def evidence(side='Long'):
    state,t=seeded(side)
    touch={'low':94,'high':102} if side=='Long' else {'low':98,'high':106}
    clear={'low':96,'high':102} if side=='Long' else {'low':98,'high':104}
    state.step(row(t,**touch));state.step(row(t+D,**clear))
    output=state.step(row(t+2*D,**touch))
    return {'ob_second_rejection':output['ob_second_rejection']},t+3*D+5

class RetestTests(unittest.TestCase):
    def test_public_fixture_research_parity_and_checkpoint_restore(self):
        data=json.loads((Path(__file__).parent/'fixtures/ob_second_rejection_4h.json').read_text())
        state=RetestState(data['symbol']);found=[]
        for i,r in enumerate(data['rows']):
            out=state.step(r)
            if out['signal']:found.append(dict(bar=out['time'],side=out['signal'],zone_id=out['ob_second_rejection']['zone_id']))
            if i%7==0:state=RetestState(data['symbol'],json.loads(json.dumps(state.checkpoint())))
            for z in state.zones:
                if z['formed_at']==r['time']+D:self.assertEqual(z['visits'],0)
        self.assertEqual(found,data['expected'])
        outputs=reference(data['rows'],data['symbol'],data['rows'][-1]['time']+D-1)
        self.assertEqual(len(outputs),len(data['rows'])-1)
        with self.assertRaises(ValueError):RetestState('BTCUSDT',state.checkpoint())
        with self.assertRaises(ValueError):RetestState('ETHUSDT',interval='60')
    def test_second_distinct_touch_requires_wholly_clear_bar(self):
        state,t=seeded()
        self.assertIsNone(state.step(row(t,94,102))['signal'])
        self.assertIsNone(state.step(row(t+D,94,102))['signal'])
        self.assertEqual(state.zones[0]['visits'],1)
        self.assertIsNone(state.step(row(t+2*D,96,102))['signal'])
        self.assertEqual(state.step(row(t+3*D,94,102))['signal'],'Long')
    def test_failed_second_close_cannot_retry_same_visit_or_third(self):
        for close in (93,95):
            state,t=seeded();state.step(row(t,94,102));state.step(row(t+D,96,102))
            self.assertIsNone(state.step(row(t+2*D,92,102,close))['signal'])
            self.assertIsNone(state.step(row(t+3*D,94,102))['signal'])
            state.step(row(t+4*D,96,102))
            self.assertIsNone(state.step(row(t+5*D,94,102))['signal'])
    def test_wick_break_invalidates_and_zero_volume_does_not_visit(self):
        state,t=seeded();state.step(row(t,94,102,volume=0))
        self.assertEqual(state.zones[0]['visits'],0)
        self.assertIsNone(state.step(row(t+D,89,102))['signal'])
        self.assertFalse(state.zones)
    def test_bad_candle_and_gap_leave_checkpoint_unchanged(self):
        state,t=seeded();before=deepcopy(state.checkpoint())
        for r in (row(t+D),row(t,high=98),row(t+1)):
            with self.assertRaises(ValueError):state.step(r)
            self.assertEqual(before,state.checkpoint())
    def test_conflicting_second_rejections_skip_both(self):
        state,t=seeded();z=deepcopy(state.zones[0]);z.update(id='ETHUSDT:240:2',side='Short',high=110,low=105)
        state.zones.append(z)
        state.step(row(t,94,106));state.step(row(t+D,96,104))
        output=state.step(row(t+2*D,94,106))
        self.assertTrue(output['conflict']);self.assertIsNone(output['signal'])
    def test_entry_evidence_both_sides_staleness_and_far_edge(self):
        for side in ('Long','Short'):
            ctx,now=evidence(side)
            self.assertEqual(validate_entry('ETHUSDT',side,ctx,now,100)['side'],side)
            for symbol,chosen,clock,price in [('BTCUSDT',side,now,100),('ETHUSDT',side,now+D,100),
                    ('ETHUSDT','Short' if side=='Long' else 'Long',now,100),('ETHUSDT',side,now,89 if side=='Long' else 111)]:
                with self.assertRaises(ValueError):validate_entry(symbol,chosen,ctx,clock,price)
            for field,value in [('visit',1),('zone_formed_at',now),('zone_high',float('nan')),('filters','sma')]:
                broken=deepcopy(ctx);broken['ob_second_rejection'][field]=value
                with self.assertRaises(ValueError):validate_entry('ETHUSDT',side,broken,now)
            broken=deepcopy(ctx);broken['ob_second_rejection']['separation']=deepcopy(broken['ob_second_rejection']['first_visit'])
            with self.assertRaises(ValueError):validate_entry('ETHUSDT',side,broken,now)
    def test_first_save_preset_then_editable_protections(self):
        cfg=Settings(strategy=STRATEGY,symbols=['ETHUSDT'],sma_enabled=True,sma_exit_enabled=True,leverage=18,daily_loss_pct=35)
        saved=apply_exit_preset(cfg)
        self.assertEqual((saved.timeframe,saved.opposite_action),('240','ignore'))
        self.assertEqual((saved.position_value,saved.max_positions,saved.stop_dollars),(50,10,.5))
        self.assertEqual((saved.coin_pnl_trailing_activation_dollars,saved.coin_pnl_trailing_drop_dollars),(2.5,.1))
        self.assertEqual((saved.leverage,saved.daily_loss_pct,saved.symbols),(18,35,['ETHUSDT']))
        self.assertFalse(saved.sma_enabled or saved.sma_exit_enabled or saved.pnl_trailing_enabled or saved.coin_breakeven_enabled)
        edited=Settings(**{**saved.model_dump(),'stop_dollars':.7,'position_value':40,'coin_pnl_trailing_activation_dollars':1})
        self.assertEqual(apply_exit_preset(edited),edited)
    def test_paper_holds_on_opposite_and_hard_stop_remains_active(self):
        with tempfile.TemporaryDirectory() as folder:
            engine=Engine(Path(folder)/'paper.sqlite');engine.configure(Settings(strategy=STRATEGY,symbols=['ETHUSDT']))
            engine.control('start');engine.order(PaperOrder(symbol='ETHUSDT',side='Long',price=100,signal_id='first'))
            with self.assertRaisesRegex(ValueError,'ignored'):
                engine.order(PaperOrder(symbol='ETHUSDT',side='Short',price=100,signal_id='second'))
            self.assertEqual(len(engine.snapshot()['positions']),1)
            stopped=engine.marks({'ETHUSDT':98})
            self.assertFalse(stopped['positions']);self.assertEqual(stopped['trades'][0]['reason'],'Individual dollar stop')

class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.ctx,clock=evidence();self.now=[clock]
        self.exchange=Exchange(lambda:self.now[0])
        self.service=TestnetSupervisor(Path(self.folder.name)/'testnet.sqlite',enabled=True,password_configured=True,
            client_factory=lambda *a,**k:self.exchange,credentials=lambda:('fixture','fixture'),clock=lambda:self.now[0])
        self.service.configure(TestnetSettings(strategy=STRATEGY,symbols=['ETHUSDT'],dedicated_account=True,daily_loss_pct=90,consecutive_losses=99))
        self.service.activate('ENABLE TESTNET ORDERS')
        self.cfg=Settings(**TestnetSettings(**self.service.state['config']).model_dump(exclude={'margin_mode','dedicated_account'})).model_dump()
    def tearDown(self):self.folder.cleanup()
    def enter(self):
        self.service._entry('ETHUSDT','Long',self.ctx['ob_second_rejection']['signal_bar'],'fixture',TestnetSettings(**self.service.state['config']),context=self.ctx)
        self.assertEqual(len(self.exchange.orders),1)
        link=next(iter(self.exchange.orders));self.exchange.fill(link);self.service.monitor()
        return link
    def test_metadata_and_per_coin_trailing_close_without_signal_exit(self):
        self.enter();owner=self.service.state['owned']['ETHUSDT']
        self.assertEqual(owner['ob_second_rejection'],self.ctx['ob_second_rejection'])
        self.assertIn('ob:bullish_second_rejection',owner['entry_sources'])
        stamp=self.ctx['ob_second_rejection']['signal_bar']
        self.service.apply_signals(self.cfg,{'ETHUSDT':dict(time=stamp-D,signal=None,mark=100)})
        short,clock=evidence('Short');self.now[0]=clock
        self.service.apply_signals(self.cfg,{'ETHUSDT':dict(time=stamp,signal='Short',mark=100,entry_context=short)})
        self.assertEqual(len(self.exchange.orders),1)
        self.assertFalse(owner.get('signal_exit'));self.assertFalse(self.service.state.get('reversals'))
        self.exchange.prices['ETHUSDT']=105.3;self.now[0]+=5;self.service.monitor()
        self.exchange.prices['ETHUSDT']=104.9;self.now[0]+=5;self.service.monitor()
        closes=[o for o in self.exchange.orders.values() if o['reduceOnly']]
        self.assertEqual(len(closes),1)
        self.exchange.fill(closes[0]['orderLinkId']);self.now[0]+=5;self.service.monitor()
        trade=self.service.history()['items'][0]
        self.assertEqual(trade['ob_second_rejection'],self.ctx['ob_second_rejection'])
    def test_runner_closed_feed_checkpoint_and_no_startup_replay(self):
        from thoth.runner import Runner
        from thoth.testnet_feed import FeedAdapter
        rows=json.loads((Path(__file__).parent/'fixtures/ob_second_rejection_4h.json').read_text())['rows']
        self.now[0]=rows[-1]['time']+D+5
        feed=FeedAdapter(self.service);runner=Runner(feed,fetch=feed.fetch)
        with patch.object(self.exchange,'candles',return_value=rows),patch('thoth.runner.time.time',side_effect=lambda:self.now[0]),patch('thoth.runner.time.monotonic',side_effect=lambda:self.now[0]):
            runner.cycle(paced=False)
            self.assertIn('second separate',runner.health['note'])
            self.assertEqual(runner.health['symbols']['ETHUSDT']['bar'],rows[-1]['time'])
            self.assertEqual(runner.health['status'],'ok')
            runner.cycle(paced=False)
        self.assertFalse(self.exchange.orders)
        cfg=Settings(**self.cfg)
        first,count=runner.analysis('ETHUSDT',cfg,rows,self.now[0])
        restored=Runner(feed,fetch=feed.fetch)
        again,new_count=restored.analysis('ETHUSDT',cfg,rows,self.now[0])
        self.assertEqual(first,again);self.assertEqual(count,new_count)
    def test_final_guard_fails_closed_if_fresh_quote_unavailable(self):
        original=self.service.journal.submit
        request=self.exchange.request
        def unavailable(method,path,params,private=False):
            if path=='/v5/market/tickers':raise ConnectionError('synthetic quote outage')
            return request(method,path,params,private)
        def changed(*args,**kwargs):
            with patch.object(self.exchange,'request',side_effect=unavailable):return original(*args,**kwargs)
        with patch.object(self.service.journal,'submit',side_effect=changed):
            self.service._entry('ETHUSDT','Long',self.ctx['ob_second_rejection']['signal_bar'],'fixture',TestnetSettings(**self.service.state['config']),context=self.ctx)
        self.assertFalse(self.exchange.orders)
        self.assertIn('quote unavailable',self.service.journal.records()[-1]['result']['reason'])
    def test_final_guard_rejects_next_four_hour_boundary(self):
        original=self.service.journal.submit
        def changed(*args,**kwargs):
            self.now[0]+=D
            return original(*args,**kwargs)
        with patch.object(self.service.journal,'submit',side_effect=changed):
            self.service._entry('ETHUSDT','Long',self.ctx['ob_second_rejection']['signal_bar'],'fixture',TestnetSettings(**self.service.state['config']),context=self.ctx)
        self.assertFalse(self.exchange.orders)
        self.assertTrue(self.service.journal.records()[-1]['result']['not_submitted'])
    def test_final_guard_cancels_stale_or_broken_zone_before_exchange_write(self):
        original=self.service.journal.submit
        def changed(*args,**kwargs):
            self.exchange.prices['ETHUSDT']=89
            return original(*args,**kwargs)
        with patch.object(self.service.journal,'submit',side_effect=changed):
            self.service._entry('ETHUSDT','Long',self.ctx['ob_second_rejection']['signal_bar'],'fixture',TestnetSettings(**self.service.state['config']),context=self.ctx)
        self.assertFalse(self.exchange.orders)
        records=self.service.journal.records()
        self.assertEqual(records[-1]['phase'],'cancelled')
        self.assertTrue(records[-1]['result']['not_submitted'])

if __name__=='__main__':unittest.main()
