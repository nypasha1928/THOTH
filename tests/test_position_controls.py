"""Per-position controls on a stateful fake exchange; never real orders."""
import _environment
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from thoth.app import app
from thoth.models import TestnetSettings
from thoth.position_controls import PositionTrailingEdit
from thoth.testnet import TestnetSupervisor
from thoth.bybit_testnet import dec
import test_testnet as fixtures

class PositionControlTests(unittest.TestCase):
    activate=fixtures.TestnetIntegration.activate
    signal=fixtures.TestnetIntegration.signal
    enter=fixtures.TestnetIntegration.enter
    fill_closes=fixtures.TestnetIntegration.fill_closes

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.now=[1792152000.]
        self.exchange=fixtures.Exchange(lambda:self.now[0]);self.path=Path(self.temp.name)/'controls.sqlite'
        self.service=self.create();self.cfg=TestnetSettings(dedicated_account=True,sma_exit_enabled=False,daily_loss_pct=50,
            coin_pnl_trailing_enabled=True,coin_pnl_trailing_activation_dollars=.5,coin_pnl_trailing_drop_dollars=.1)
        self.service.configure(self.cfg)

    def create(self):return TestnetSupervisor(self.path,enabled=True,password_configured=True,client_factory=lambda *a,**k:self.exchange,credentials=lambda:('fixture','fixture'),clock=lambda:self.now[0])
    def tearDown(self):self.temp.cleanup()
    def identity(self,symbol='BTCUSDT'):return self.service.load()['owned'][symbol]['link']
    def edit(self,method='dollars',symbol='BTCUSDT',**kwargs):
        return self.service.edit_position_trailing(symbol,PositionTrailingEdit(position_id=self.identity(symbol),revision=self.service.load()['owned'][symbol].get('trailing_revision',0),method=method,**kwargs))

    def test_close_only_one_symbol_reduce_only_and_idempotent(self):
        self.enter();self.enter('ETHUSDT');other=deepcopy(self.service.load()['owned']['ETHUSDT'])
        self.service.close_position('BTCUSDT',self.identity());self.service.close_position('BTCUSDT',self.identity())
        closes=[o for o in self.exchange.orders.values() if o['reduceOnly']]
        self.assertEqual(len(closes),1);self.assertEqual(closes[0]['symbol'],'BTCUSDT');self.assertEqual(closes[0]['side'],'Sell')
        self.assertEqual(other,self.service.load()['owned']['ETHUSDT']);self.assertTrue(self.service.snapshot()['entries'])
        self.assertTrue(next(p for p in self.service.snapshot()['positions'] if p['symbol']=='BTCUSDT')['close_pending'])
        self.fill_closes();self.assertEqual(set(self.exchange.active),{'ETHUSDT'})

    def test_close_stale_identity_and_unowned_do_not_place_orders(self):
        self.enter();before=len(self.exchange.orders)
        for symbol,identity in [('BTCUSDT','stale'),('ETHUSDT',self.identity())]:
            with self.assertRaises(ValueError):self.service.close_position(symbol,identity)
        self.assertEqual(len(self.exchange.orders),before)

    def test_close_obligation_survives_submission_failure_and_restart(self):
        self.enter()
        with patch.object(self.service,'_close',side_effect=RuntimeError('offline')):
            with self.assertRaises(RuntimeError):self.service.close_position('BTCUSDT',self.identity())
        self.assertEqual(self.service.load()['owned']['BTCUSDT']['signal_exit'],'Manual close position')
        self.service=self.create();self.service.activate('ENABLE TESTNET ORDERS',recovery=True);self.service.monitor()
        self.assertTrue(any(o['reduceOnly'] for o in self.exchange.orders.values()));self.assertFalse(self.service.snapshot()['entries'])

    def test_default_change_preserves_open_position_method_and_peak(self):
        self.enter();self.exchange.prices['BTCUSDT']=101;self.service.monitor();before=deepcopy(self.service.load()['owned']['BTCUSDT'])
        self.service.pause();self.cfg=self.cfg.model_copy(update={'coin_pnl_trailing_activation_dollars':3,'coin_pnl_trailing_enabled':False,'trailing_enabled':True,'trailing_activation_pct':10})
        self.service.configure(self.cfg);owner=self.service.load()['owned']['BTCUSDT']
        self.assertEqual(owner['coin_trailing_config'],before['coin_trailing_config']);self.assertEqual(owner['coin_pnl_trailing'],before['coin_pnl_trailing'])
        self.enter('ETHUSDT');owners=self.service.load()['owned']
        self.assertTrue(owners['ETHUSDT']['trailing']['enabled']);self.assertFalse(owners['ETHUSDT']['coin_trailing_config']['enabled'])
        self.assertTrue(owners['BTCUSDT']['coin_trailing_config']['enabled'])

    def test_legacy_config_pins_without_resetting_peak_or_both_methods(self):
        self.cfg=self.cfg.model_copy(update={'trailing_enabled':True,'trailing_activation_pct':1000});self.service.configure(self.cfg);self.enter()
        self.service.state=self.service.load();owner=self.service.state['owned']['BTCUSDT'];owner.pop('coin_trailing_config');owner['coin_pnl_trailing'].update(active=True,peak='0.5');self.service.save()
        self.service.pause();self.service.configure(self.cfg.model_copy(update={'coin_pnl_trailing_enabled':False}))
        owner=self.service.load()['owned']['BTCUSDT'];self.assertTrue(owner['trailing']['enabled']);self.assertTrue(owner['coin_trailing_config']['enabled']);self.assertEqual(owner['coin_pnl_trailing']['peak'],'0.5')

    def test_edit_changes_only_one_position_and_survives_restart(self):
        self.enter();self.enter('ETHUSDT');before=self.service.load();other=deepcopy(before['owned']['ETHUSDT']);cfg=deepcopy(before['config'])
        self.edit(activation_dollars=2,drop_dollars=.2)
        after=self.service.load();self.assertEqual(other,after['owned']['ETHUSDT']);self.assertEqual(cfg,after['config'])
        self.assertEqual(after['owned']['BTCUSDT']['trailing_revision'],1)
        self.service=self.create();self.assertEqual(self.service.load()['owned']['BTCUSDT']['coin_trailing_config']['activation'],2)

    def test_edit_never_removes_or_loosens_an_exchange_stop(self):
        self.cfg=self.cfg.model_copy(update={'coin_pnl_trailing_enabled':False,'trailing_enabled':True,'trailing_activation_pct':0,'trailing_distance_pct':.1,'trailing_activation_basis':'price'});self.service.configure(self.cfg);self.enter()
        self.exchange.prices['BTCUSDT']=102;self.service.monitor();stop=self.exchange.active['BTCUSDT']['stopLoss'];before=len(self.exchange.calls)
        self.edit(method='off');self.assertEqual(self.exchange.active['BTCUSDT']['stopLoss'],stop)
        self.assertFalse(any(path=='/v5/position/trading-stop' for method,path,params in self.exchange.calls[before:]))
        self.service.monitor();self.assertEqual(self.exchange.active['BTCUSDT']['stopLoss'],stop);self.assertFalse(any(o['reduceOnly'] for o in self.exchange.orders.values()))

    def test_edit_rejects_stale_revision_changed_ownership_and_pending_close(self):
        self.enter();self.edit();before=deepcopy(self.service.load()['owned']['BTCUSDT'])
        with self.assertRaisesRegex(ValueError,'changed'):self.service.edit_position_trailing('BTCUSDT',PositionTrailingEdit(position_id=self.identity(),revision=0,method='off'))
        self.assertEqual(before,self.service.load()['owned']['BTCUSDT'])
        self.exchange.active['BTCUSDT']['avgPrice']='101'
        with self.assertRaisesRegex(ValueError,'ownership'):self.edit()
        self.exchange.active['BTCUSDT']['avgPrice']='100';self.service.close_position('BTCUSDT',self.identity())
        with self.assertRaisesRegex(ValueError,'close is pending'):self.edit(method='off')

    def test_edit_rejects_unverified_stop_or_pending_stop(self):
        self.enter();self.exchange.active['BTCUSDT']['stopLoss']='0'
        with self.assertRaisesRegex(ValueError,'stop differs'):self.edit()
        self.exchange.active['BTCUSDT']['stopLoss']=self.service.load()['owned']['BTCUSDT']['trailing'].get('stop') or '98'
        self.service.state=self.service.load();self.service.state['owned']['BTCUSDT']['trailing']['pending_stop']='99';self.service.save()
        with self.assertRaisesRegex(ValueError,'pending exchange stop'):self.edit()

    def test_edit_response_shows_new_method_before_next_monitor(self):
        self.enter()
        response=self.edit(method='percentage',activation_pct=10,distance_pct=1)
        position=next(p for p in response['positions'] if p['symbol']=='BTCUSDT')
        self.assertTrue(position['trailing']['enabled']);self.assertFalse(position['dollar_trailing']['enabled'])
        self.assertEqual(position['trailing_revision'],1)
        response=self.edit(method='off')
        position=next(p for p in response['positions'] if p['symbol']=='BTCUSDT')
        self.assertFalse(position['trailing']['enabled']);self.assertTrue(position['trailing']['stop'])

    def test_edit_validation(self):
        for changes in [{'method':'legacy'},{'activation_pct':float('nan')},{'distance_pct':100},{'drop_dollars':0},{'revision':-1},{'position_id':''}]:
            with self.assertRaises(ValueError):PositionTrailingEdit(**({'position_id':'p','revision':0,'method':'dollars'}|changes))

    def test_api_scoped_actions_and_csrf(self):
        self.enter();self.enter('ETHUSDT')
        with patch('thoth.app.live',self.service):
            client=TestClient(app)
            payload=dict(position_id=self.identity(),revision=0,method='dollars',activation_dollars=2,drop_dollars=.1)
            self.assertEqual(client.put('/api/live/positions/BTCUSDT/trailing',json=payload,headers={'origin':'https://evil.invalid'}).status_code,403)
            self.assertEqual(client.put('/api/live/positions/BTCUSDT/trailing',json=payload).status_code,200)
            self.assertEqual(client.put('/api/live/positions/BTCUSDT/trailing',json=payload).status_code,409)
            self.assertEqual(client.post('/api/live/positions/BTCUSDT/close',json={'position_id':'stale'}).status_code,409)
            self.assertEqual(client.post('/api/live/positions/BTCUSDT/close',json={'position_id':self.identity()}).status_code,200)
            self.assertEqual(client.post('/api/live/positions/BTCUSDT/close',json={'position_id':self.identity(),'unexpected':1}).status_code,422)
            client.close()
        self.assertEqual({o['symbol'] for o in self.exchange.orders.values() if o['reduceOnly']},{'BTCUSDT'})
