import _environment  # Isolate app import before any persistent state is initialized.
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from thoth.app import app
from thoth.production import ProductionSupervisor


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = patch('thoth.app.live', ProductionSupervisor(Path(self.tmp.name) / 'live.sqlite'))
        self.patch.start()
        self.feed_patch=patch('thoth.app.live_feed',None);self.feed_patch.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.patch.stop()
        self.feed_patch.stop()
        self.tmp.cleanup()

    def test_crypto_ob_observation_api_never_changes_live_settings(self):
        from thoth.crypto_ob_comparison import CryptoOBComparison
        observer=CryptoOBComparison(Path(self.tmp.name)/'comparison.sqlite')
        before=self.client.get('/api/live').json()['config']
        with patch('thoth.app.crypto_ob_comparison',observer):
            report=self.client.get('/api/live/crypto-ob-comparison').json()
            self.assertTrue(report['enabled']);self.assertEqual(report['total'],0)
            self.assertFalse(report['collection_supported'])
            self.assertEqual(self.client.get('/api/live/crypto-ob-comparison/export').status_code,200)
            changed=self.client.put('/api/live/crypto-ob-comparison/settings',json={'enabled':False})
            self.assertEqual(changed.status_code,200);self.assertFalse(changed.json()['enabled'])
            self.assertEqual(self.client.get('/api/live/crypto-ob-comparison?limit=500').status_code,422)
        self.assertEqual(before,self.client.get('/api/live').json()['config'])

    def test_crypto_daily_catalogue_and_save_do_not_enable_orders(self):
        from thoth.crypto_ob_daily import STRATEGY,LIST,ENTRY_THRESHOLDS,EXIT_THRESHOLDS
        before=self.client.get('/api/live').json()['config']
        policy=self.client.get('/api/live/market-leaders').json()['crypto_ob_daily']
        self.assertEqual(policy['entry_thresholds'],ENTRY_THRESHOLDS)
        self.assertEqual(policy['exit_thresholds'],EXIT_THRESHOLDS)
        self.assertFalse(policy['sma200'] or policy['crossover_required'])
        response=self.client.put('/api/live/settings',json={**before,'strategy':STRATEGY,'symbols':list(ENTRY_THRESHOLDS),'active_symbol_list':LIST})
        self.assertEqual(response.status_code,200,response.text)
        data=response.json();cfg=data['config']
        self.assertTrue(data['entry_filters']['crypto_ob_daily']['enabled'])
        self.assertFalse(data['entry_filters']['sma200']['enabled'] or data['entry_filters']['crypto_ob_hours']['enabled'])
        self.assertTrue(cfg['crypto_ob_daily_preset_applied'])
        self.assertEqual((cfg['position_value'],cfg['max_positions'],cfg['stop_dollars']),(50,10,.5))
        self.assertEqual((cfg['coin_pnl_trailing_activation_dollars'],cfg['coin_pnl_trailing_drop_dollars']),(2.5,.1))
        self.assertFalse(data['entries'])
        self.assertEqual(self.client.get('/api/live/analysis?strategy='+STRATEGY).status_code,200)

    def test_crypto_hours_catalogue_preset_and_entry_only_policy(self):
        from thoth.crypto_ob_hours import STRATEGY,LIST,THRESHOLDS,ENTRY_THRESHOLDS,EXIT_THRESHOLDS
        before=self.client.get('/api/live').json()['config']
        catalogue=self.client.get('/api/live/market-leaders').json()
        self.assertEqual(set(catalogue[LIST]),set(ENTRY_THRESHOLDS))
        self.assertEqual(len(catalogue[LIST]),48)
        self.assertEqual(catalogue['crypto_ob_hours']['entry_thresholds'],ENTRY_THRESHOLDS)
        self.assertEqual(catalogue['crypto_ob_hours']['excluded_zero_strength_symbols'],['INJUSDT','WLDUSDT'])
        self.assertEqual(catalogue['crypto_ob_hours']['exit_thresholds'],EXIT_THRESHOLDS)
        response=self.client.put('/api/live/settings',json={**before,'strategy':STRATEGY,'symbols':list(THRESHOLDS),'active_symbol_list':LIST})
        self.assertEqual(response.status_code,200,response.text)
        data=response.json();cfg=data['config']
        self.assertTrue(data['entry_filters']['crypto_ob_hours']['enabled'])
        self.assertEqual(data['entry_filters']['crypto_ob_hours']['blocked_entry_hours'],[5,8,10,12,21,23])
        self.assertTrue(data['entry_filters']['sma200']['enabled'])
        self.assertFalse(data['entry_filters']['crypto_ob_sma200']['enabled'])
        self.assertEqual((cfg['position_value'],cfg['max_positions'],cfg['stop_dollars']),(50,10,.5))
        self.assertEqual((cfg['coin_pnl_trailing_activation_dollars'],cfg['coin_pnl_trailing_drop_dollars']),(2.5,.1))
        self.assertFalse(cfg['coin_breakeven_enabled'] or cfg['pnl_trailing_enabled'] or data['entries'])
        self.assertEqual(self.client.get('/api/live/analysis?strategy='+STRATEGY).status_code,200)

    def test_crypto_sma200_automatic_entry_exit_table_and_policy(self):
        from thoth.crypto_ob_sma200 import STRATEGY,THRESHOLDS,EXIT_THRESHOLDS
        catalogue=self.client.get('/api/live/market-leaders').json()['crypto_ob_sma200']
        self.assertEqual(catalogue['entry_thresholds'],THRESHOLDS)
        self.assertEqual(catalogue['exit_thresholds'],EXIT_THRESHOLDS)
        self.assertEqual(catalogue['exit_thresholds']['GRTUSDT'],.00032)
        cfg=self.client.get('/api/live').json()['config']
        result=self.client.put('/api/live/settings',json={**cfg,'strategy':STRATEGY,'symbols':list(THRESHOLDS),'coin_breakeven_enabled':True,'coin_breakeven_trigger_dollars':.5,'coin_breakeven_action_dollars':.1})
        self.assertEqual(result.status_code,200,result.text)
        data=result.json();self.assertTrue(data['entry_filters']['sma200']['enabled'])
        self.assertEqual(data['entry_filters']['crypto_ob_sma200']['exit_thresholds'],EXIT_THRESHOLDS)
        self.assertEqual(data['config']['opposite_action'],'close_only')
        self.assertEqual(data['config']['coin_pnl_trailing_activation_dollars'],5)
        self.assertFalse(data['entries'])
        saved=self.client.get('/api/live').json()['config']
        self.assertTrue(saved['coin_breakeven_enabled'])
        self.assertEqual((saved['coin_breakeven_trigger_dollars'],saved['coin_breakeven_action_dollars']),(.5,.1))
        self.assertEqual(self.client.get('/api/live/analysis?strategy='+STRATEGY).status_code,200)

    def test_all50_no_sma_strength_defaults_and_edits_accept_research_universe(self):
        import json
        from thoth.crypto_ob_all50 import STRATEGY,LIST,THRESHOLDS,EXIT_THRESHOLDS
        cfg=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**cfg,'strategy':STRATEGY,'symbols':list(THRESHOLDS),'active_symbol_list':LIST})
        self.assertEqual(response.status_code,200,response.text);saved=response.json();cfg=saved['config']
        self.assertFalse(saved['entries']);self.assertEqual(len(cfg['symbols']),50)
        self.assertEqual((cfg['timeframe'],cfg['opposite_action'],cfg['stop_dollars']),('60','close_only',.5))
        self.assertEqual(cfg['coin_pnl_trailing_activation_dollars'],2)
        self.assertTrue(saved['entry_filters']['crypto_ob_all50']['enabled']);self.assertFalse(saved['entry_filters']['sma200']['enabled'])
        edited=self.client.put('/api/live/settings',json={**cfg,'position_value':60,'max_positions':20,'stop_dollars':.7,'coin_pnl_trailing_activation_dollars':1.5,'coin_pnl_trailing_drop_dollars':.2,'symbols':['SOLUSDT']})
        self.assertEqual(edited.status_code,200,edited.text);config=edited.json()['config']
        self.assertEqual((config['position_value'],config['max_positions'],config['stop_dollars'],config['coin_pnl_trailing_activation_dollars'],config['coin_pnl_trailing_drop_dollars']),(60,20,.7,1.5,.2))
        catalogue=self.client.get('/api/live/market-leaders').json();self.assertEqual(catalogue['crypto_ob_all50']['entry_thresholds'],THRESHOLDS)
        self.assertEqual(catalogue['crypto_ob_all50']['exit_thresholds'],EXIT_THRESHOLDS);self.assertEqual(len(catalogue[LIST]),50)
        self.assertEqual(self.client.get('/api/live/analysis?strategy='+STRATEGY).status_code,200)
        data=json.loads((Path(__file__).parent/'fixtures/crypto_ob_all50_1h.json').read_text());rows=data['rows'];now=rows[-1]['time']+3605
        for interval in ['60','240']:
            with patch('thoth.app.candles',return_value=rows),patch('time.time',return_value=now):
                result=self.client.get('/api/chart/SOLUSDT?interval='+interval+'&environment=live&include_order_block=true')
            self.assertEqual(result.status_code,200,result.text)
        unsupported=self.client.put('/api/live/settings',json={**config,'symbols':['NVDAUSDT']})
        self.assertEqual(unsupported.status_code,422);self.assertIn('No tested all50 strength',unsupported.text)

    def test_two_separate_tested_rejection_presets_save_without_activation_and_chart(self):
        import json
        from thoth.rejection_profiles import OB175,SMA_FIRST
        for strategy,trigger,flag,fixture in [(OB175,1.75,'ob_second_rejection175_preset_applied','ob_second_rejection_4h.json'),(SMA_FIRST,2,'sma50_first_rejection_preset_applied','sma50_rejection_4h.json')]:
            cfg=self.client.get('/api/live').json()['config']
            result=self.client.put('/api/live/settings',json={**cfg,'strategy':strategy,'symbols':['ETHUSDT']})
            self.assertEqual(result.status_code,200,result.text);saved=result.json();cfg=saved['config']
            self.assertFalse(saved['entries']);self.assertEqual((cfg['timeframe'],cfg['opposite_action']),('240','ignore'))
            self.assertEqual((cfg['position_value'],cfg['max_positions'],cfg['stop_dollars']),(50,10,.5))
            self.assertEqual((cfg['coin_pnl_trailing_activation_dollars'],cfg['coin_pnl_trailing_drop_dollars']),(trigger,.1))
            self.assertTrue(cfg[flag]);self.assertFalse(saved['entry_filters']['sma200']['enabled'])
            self.assertEqual(saved['entry_filters']['sma50_rejection']['enabled'],strategy==SMA_FIRST)
            self.assertEqual(saved['entry_filters']['ob_second_rejection']['enabled'],strategy==OB175)
            edited=self.client.put('/api/live/settings',json={**cfg,'stop_dollars':.7,'coin_pnl_trailing_activation_dollars':1.4})
            self.assertEqual(edited.json()['config']['stop_dollars'],.7)
            self.assertEqual(edited.json()['config']['coin_pnl_trailing_activation_dollars'],1.4)
            data=json.loads((Path(__file__).parent/'fixtures'/fixture).read_text());rows=data['rows'];now=rows[-1]['time']+14400+5
            with patch('thoth.app.candles',return_value=rows),patch('time.time',return_value=now):
                result=self.client.get('/api/chart/ETHUSDT?interval=240&environment=live&include_order_block=true')
            self.assertEqual(result.status_code,200,result.text);chart=result.json()
            self.assertEqual([dict(bar=b['time'],side=b['signal']) for b in chart['analysis'] if b.get('signal')],[dict(bar=e['bar'],side=e['side']) for e in data['expected']])
            with patch('thoth.app.candles',return_value=rows),patch('time.time',return_value=now):
                other=self.client.get('/api/chart/ETHUSDT?interval=60&environment=live')
            self.assertEqual(other.status_code,200,other.text)
            self.assertEqual(self.client.get('/api/live/analysis?strategy='+strategy).status_code,200)

    def test_closed_4h_second_rejection_settings_and_frozen_chart(self):
        import json
        from thoth.ob_second_rejection import STRATEGY,DURATION
        before=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**before,'strategy':STRATEGY,'symbols':['ETHUSDT']})
        self.assertEqual(response.status_code,200,response.text)
        saved=response.json();cfg=saved['config']
        self.assertFalse(saved['entries']);self.assertEqual(cfg['timeframe'],'240')
        self.assertEqual(cfg['opposite_action'],'ignore');self.assertEqual(cfg['stop_dollars'],.5)
        self.assertFalse(cfg['sma_enabled'] or cfg['sma_exit_enabled'])
        self.assertTrue(saved['entry_filters']['ob_second_rejection']['enabled'])
        self.assertFalse(saved['entry_filters']['sma200']['enabled'])
        edited=self.client.put('/api/live/settings',json={**cfg,'stop_dollars':.7,'coin_pnl_trailing_activation_dollars':1.5})
        self.assertEqual(edited.json()['config']['stop_dollars'],.7)
        self.assertEqual(edited.json()['config']['coin_pnl_trailing_activation_dollars'],1.5)
        data=json.loads((Path(__file__).parent/'fixtures/ob_second_rejection_4h.json').read_text())
        rows=data['rows'];now=rows[-1]['time']+DURATION+5
        with patch('thoth.app.candles',return_value=rows),patch('time.time',return_value=now):
            response=self.client.get('/api/chart/ETHUSDT?interval=240&environment=live&include_order_block=true')
        self.assertEqual(response.status_code,200,response.text)
        chart=response.json();self.assertIn('frozen',chart['order_block_status'].lower())
        self.assertEqual([b['time'] for b in chart['order_block_analysis'] if b.get('signal')],[e['bar'] for e in data['expected']])
        with patch('thoth.app.candles',return_value=rows),patch('time.time',return_value=now):
            other=self.client.get('/api/chart/ETHUSDT?interval=60&environment=live&include_order_block=true')
        self.assertEqual(other.status_code,200,other.text)
        self.assertEqual(self.client.get('/api/live/analysis?strategy='+STRATEGY).status_code,200)

    def test_crypto_strength_profile_catalogue_fixed_stop_and_filtered_chart(self):
        from thoth.crypto_ob_strength import STRATEGY,LIST,THRESHOLDS,DISABLED_EXITS
        from test_crypto_ob_strength import candles
        before=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**before,'strategy':STRATEGY,'symbols':list(THRESHOLDS),'active_symbol_list':LIST,'stop_dollars':.15,**{f:True for f in DISABLED_EXITS},'pnl_trailing_enabled':True,'coin_pnl_trailing_enabled':True})
        self.assertEqual(response.status_code,200,response.text)
        data=response.json();cfg=data['config']
        self.assertEqual(cfg['stop_dollars'],.5);self.assertEqual(cfg['timeframe'],'60');self.assertEqual(cfg['opposite_action'],'reverse')
        self.assertFalse(data['entries']);self.assertTrue(all(not cfg[f] for f in DISABLED_EXITS))
        self.assertFalse(cfg['pnl_trailing_enabled']);self.assertTrue(cfg['coin_pnl_trailing_enabled'])
        self.assertEqual(cfg['coin_pnl_trailing_activation_dollars'],5);self.assertEqual(cfg['coin_pnl_trailing_drop_dollars'],.1)
        self.assertTrue(cfg['crypto_ob_exit_preset_applied'])
        self.assertEqual(cfg['saved_symbol_lists']['main'],before['saved_symbol_lists']['main'])
        self.assertEqual(cfg['max_positions'],before['max_positions'])
        catalogue=self.client.get('/api/live/market-leaders').json()
        self.assertEqual(catalogue['crypto_ob_strengths'],THRESHOLDS)
        self.assertEqual(self.client.get('/api/live/analysis?strategy='+STRATEGY).status_code,200)
        rows=candles();now=rows[-1]['time']+300
        with patch('thoth.app.candles',return_value=rows),patch('time.time',return_value=now):
            result=self.client.get('/api/chart/ETHUSDT?interval=60&include_order_block=true')
        self.assertEqual(result.status_code,200,result.text);chart=result.json()
        self.assertIn('raw minimum 7.45',chart['order_block_status'])
        self.assertTrue(chart['order_block_analysis'][-1]['display_carry'])
        self.assertFalse(chart['order_block_analysis'][-1]['signal'])
        for item in chart['order_block_analysis']:
            for zones in item['zones'].values():
                self.assertTrue(all(abs(z['high']-z['low'])>=7.45 for z in zones))
            self.assertTrue(all(e['kind'].endswith('_formed') for e in item['events']))
        unsupported=self.client.put('/api/live/settings',json={**cfg,'symbols':['BTCUSDT']})
        self.assertEqual(unsupported.status_code,422)

    def test_trend_pullback_observation_settings_and_exports_do_not_change_live(self):
        from thoth.trend_pullback import TrendPullbackObservation
        observer=TrendPullbackObservation(Path(self.tmp.name)/'research.sqlite')
        before=self.client.get('/api/live').json()
        with patch('thoth.app.trend_pullback',observer):
            response=self.client.get('/api/live/trend-pullback');self.assertEqual(response.status_code,200)
            data=response.json();self.assertTrue(data['enabled']);self.assertEqual(data['summary']['closed'],0)
            update={**data['settings'],'risk_usdt':.3}
            self.assertEqual(self.client.put('/api/live/trend-pullback/settings',json=update).status_code,200)
            self.assertEqual(self.client.get('/api/live/trend-pullback/export').json()['settings']['risk_usdt'],.3)
            self.assertEqual(self.client.put('/api/live/trend-pullback/settings',json={**update,'risk_usdt':0}).status_code,422)
        after=self.client.get('/api/live').json()
        self.assertEqual(before['config'],after['config']);self.assertEqual(before['entries'],after['entries'])

    def test_entry_schedule_save_is_independent_and_readiness_exposes_block(self):
        from thoth.app import live
        from thoth.verification import strategy_fingerprint
        from test_entry_schedule import at
        before=self.client.get('/api/live').json()
        from thoth.models import Settings
        fingerprint=strategy_fingerprint(Settings(**{k:v for k,v in before['config'].items() if k in Settings.model_fields}))
        with patch.object(live,'clock',return_value=at('2026-11-02T10:44:59')):
            saved=self.client.put('/api/live/settings',json={**before['config'],'entry_daily_enabled':True,'entry_weekend_enabled':True}).json()
            self.assertTrue(saved['entry_schedule']['blocked']);self.assertFalse(saved['entries'])
            self.assertEqual(saved['entry_schedule']['next_open_at'],at('2026-11-02T10:45:00'))
            self.assertEqual(strategy_fingerprint(saved['config']),fingerprint)
            self.assertTrue(self.client.get('/api/readiness').json()['entry_schedule']['blocked'])
        with patch.object(live,'clock',return_value=at('2026-11-02T10:45:00')):
            current=self.client.get('/api/live').json()
            self.assertFalse(current['entry_schedule']['blocked']);self.assertFalse(current['entries'])
            self.assertEqual(current['config']['stop_dollars'],before['config']['stop_dollars'])

    def test_volume_delta_comparison_is_read_only_and_exportable(self):
        from thoth.volume_delta_comparison import VolumeDeltaComparison
        observer=VolumeDeltaComparison(Path(self.tmp.name)/'delta-comparison.sqlite')
        before=self.client.get('/api/live').json()
        with patch('thoth.app.volume_delta_comparison',observer):
            report=self.client.get('/api/live/volume-delta-comparison').json()
            self.assertTrue(report['enabled']);self.assertEqual(report['mode'],'signal_comparison_only')
            self.assertFalse(report['collection_supported'])
            self.assertEqual(self.client.get('/api/live/volume-delta-comparison/export').json()['total'],0)
            changed=self.client.put('/api/live/volume-delta-comparison/settings',json={'enabled':False}).json()
            self.assertFalse(changed['enabled'])
            self.assertEqual(self.client.get('/api/live').json()['config'],before['config'])
            self.assertEqual(self.client.get('/api/live').json()['entries'],before['entries'])

    def test_separate_volume_delta_closed_sma7_exit_profile(self):
        before=self.client.get('/api/live').json()
        saved=self.client.put('/api/live/settings',json={**before['config'],'strategy':'volume_delta_1h_midpoint_sma7_exit','timeframe':'D','trailing_enabled':True,'trailing_activation_pct':5,'trailing_distance_pct':.2}).json()
        self.assertEqual(saved['config']['timeframe'],'60');self.assertTrue(saved['exit_rules']['closed_1m_sma7'])
        self.assertFalse(saved['entries']);self.assertFalse(saved['config']['sma_exit_enabled'])
        self.assertTrue(saved['config']['trailing_enabled']);self.assertEqual(saved['config']['volume_delta'],before['config']['volume_delta'])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=volume_delta_1h_midpoint_sma7_exit').status_code,200)
        original=self.client.put('/api/live/settings',json={**saved['config'],'strategy':'volume_delta_1h_midpoint'}).json()
        self.assertFalse(original['exit_rules']['closed_1m_sma7'])

    def test_volume_delta_midpoint_profile_and_analysis_filter(self):
        before=self.client.get('/api/live').json()
        saved=self.client.put('/api/live/settings',json={**before['config'],'strategy':'volume_delta_1h_midpoint','timeframe':'D'}).json()
        self.assertEqual(saved['config']['timeframe'],'60');self.assertFalse(saved['entries'])
        self.assertFalse(saved['config']['sma_exit_enabled'])
        self.assertTrue(saved['entry_filters']['volume_delta']['sma7_50'])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=volume_delta_1h_midpoint').status_code,200)

    def test_early_hour_profile_save_does_not_activate_orders(self):
        before=self.client.get('/api/live').json()
        response=self.client.put('/api/live/settings',json={**before['config'],'strategy':'order_block_sr_1h_early','timeframe':'D','early_min_distance_atr':.08,'early_max_distance_atr':.6})
        self.assertEqual(response.status_code,200,response.text)
        saved=response.json();self.assertEqual(saved['config']['timeframe'],'60')
        self.assertEqual(saved['config']['early_min_distance_atr'],.08)
        self.assertEqual(saved['entries'],before['entries']);self.assertEqual(saved['config']['leverage'],before['config']['leverage'])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=order_block_sr_1h_early').status_code,200)

    def test_comparison_reports_selected_early_profile_and_connection_state(self):
        from thoth.late_hour_comparison import LateHourComparison
        before=self.client.get('/api/live').json()['config']
        self.assertEqual(self.client.put('/api/live/settings',json={**before,'strategy':'order_block_sr_1h_early'}).status_code,200)
        observer=LateHourComparison(Path(self.tmp.name)/'comparison.sqlite',Path(self.tmp.name)/'live.sqlite')
        with patch('thoth.app.late_hour_comparison',observer):
            result=self.client.get('/api/live/late-hour-comparison').json()
        self.assertEqual(result['selected_strategy'],'order_block_sr_1h_early');self.assertTrue(result['collection_supported'])
        self.assertEqual(result['strategy'],'order_block_sr_1h_early');self.assertEqual(result['rules']['maximum_distance_atr'],.5)
        self.assertFalse(result['market_connected'])

    def test_late_hour_comparison_defaults_on_and_settings_are_isolated(self):
        from thoth.late_hour_comparison import LateHourComparison
        observer=LateHourComparison(Path(self.tmp.name)/'comparison.sqlite',Path(self.tmp.name)/'live.sqlite')
        before=self.client.get('/api/live').json()
        with patch('thoth.app.late_hour_comparison',observer):
            response=self.client.get('/api/live/late-hour-comparison')
            self.assertEqual(response.status_code,200,response.text)
            self.assertTrue(response.json()['enabled']);self.assertEqual(response.json()['mode'],'signal_comparison_only')
            self.assertEqual(response.json()['rules']['start_minute'],55)
            self.assertEqual(self.client.get('/api/live/late-hour-comparison?limit=101').status_code,422)
            changed=self.client.put('/api/live/late-hour-comparison/settings',json={'enabled':False})
            self.assertEqual(changed.status_code,200);self.assertFalse(changed.json()['enabled'])
            self.assertEqual(self.client.put('/api/live/late-hour-comparison/settings',json={'enabled':True,'entries':True}).status_code,422)
            after=self.client.get('/api/live').json()
            self.assertEqual(after['config'],before['config']);self.assertEqual(after['entries'],before['entries'])
            self.assertEqual(after['status'],before['status']);self.assertEqual(after['positions'],before['positions'])

    def test_market_leaders_are_readonly_and_independently_persisted(self):
        before=self.client.get('/api/live').json()
        response=self.client.get('/api/live/market-leaders');self.assertEqual(response.status_code,200)
        data=response.json();self.assertEqual(len(data['main_leaders']),50);self.assertEqual(len(data['tradfi_leaders']),50)
        self.assertIn('not a verified',data['basis'])
        self.assertEqual(self.client.get('/api/live').json()['config'],before['config'])
        cfg={**before['config'],'active_symbol_list':'tradfi_leaders','symbols':data['tradfi_leaders']}
        response=self.client.put('/api/live/settings',json=cfg);self.assertEqual(response.status_code,200,response.text)
        saved=response.json()['config'];self.assertEqual(saved['saved_symbol_lists']['main'],before['config']['saved_symbol_lists']['main'])
        self.assertEqual(saved['saved_symbol_lists']['tradfi'],before['config']['saved_symbol_lists']['tradfi'])
        self.assertEqual(saved['saved_symbol_lists']['tradfi_leaders'],data['tradfi_leaders'])
        self.assertEqual(saved['leverage'],before['config']['leverage'])
        self.assertEqual(response.json()['entries'],before['entries'])

    def test_watchlist_review_is_readonly_and_validates_scope(self):
        before=self.client.get('/api/live').json()
        for scope in ('current','all'):
            response=self.client.get('/api/live/watchlist-review',params={'scope':scope})
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()['selected'],len(set(before['config']['symbols'])))
        self.assertEqual(self.client.get('/api/live/watchlist-review?scope=bad').status_code,422)
        after=self.client.get('/api/live').json()
        self.assertEqual(after['config'],before['config']);self.assertEqual(after['entries'],before['entries'])

    def test_history_export_includes_all_pages_without_changing_trading(self):
        import json
        from thoth.app import live
        before=self.client.get('/api/live').json()
        with live.db() as db:
            for i in range(125):
                symbol='BTCUSDT' if i%2 else 'ETHUSDT'
                record=dict(symbol=symbol,side='Long',opened_at=i,closed_at=i+1,pnl=.1,reason='Test',strategy='sr_breakout')
                db.execute('INSERT INTO trade_history VALUES(?,?,?,?)',(str(i),symbol,i+1,json.dumps(record)))
        self.assertEqual(len(self.client.get('/api/live/history').json()['items']),50)
        result=self.client.get('/api/live/history/export').json()
        self.assertEqual(result['total'],125)
        self.assertEqual(len(result['items']),125)
        self.assertEqual({r['symbol'] for r in result['items']},{'BTCUSDT','ETHUSDT'})
        self.assertEqual(result['items'][0]['closed_at'],125)
        after=self.client.get('/api/live').json()
        self.assertEqual(after['config'],before['config'])
        self.assertEqual(after['entries'],before['entries'])

    def test_entry_timing_endpoint_is_read_only_and_omits_unrecorded_history(self):
        from unittest.mock import Mock
        from thoth.execution import ExecutionJournal
        from thoth.bybit_testnet import TestnetClient
        before=self.client.get('/api/live').json()
        self.assertEqual(self.client.get('/api/live/fast-movers').json()['items'],[])
        client=Mock(BASE=TestnetClient.BASE,armed=True);client.submit.return_value={'state':'accepted_not_filled'}
        journal=ExecutionJournal(Path(self.tmp.name)/'live.execution.sqlite',client,clock=lambda:100)
        payload=dict(symbol='BTCUSDT',side='Buy',orderLinkId='old',reduceOnly=False)
        journal.submit(payload,1,{'priceFilter':{'tickSize':'.1'}});journal.update('old','closed',{})
        journal.submit({**payload,'orderLinkId':'new'},1,{'priceFilter':{'tickSize':'.1'},'thoth_entry_diagnostics':{'qualified_at':99,'qualified_price':100}})
        result=self.client.get('/api/live/entry-diagnostics').json()
        self.assertEqual(result['total'],1);self.assertEqual(result['items'][0]['symbol'],'BTCUSDT')
        self.assertEqual(result['items'][0]['measurements']['qualified_to_submit_seconds'],1)
        self.assertEqual(self.client.get('/api/live/entry-diagnostics?symbol=ETHUSDT').json()['total'],0)
        self.assertEqual(self.client.get('/api/live').json()['config'],before['config'])
        self.assertEqual(self.client.get('/api/live').json()['entries'],before['entries'])

    def test_direct_minute_hourly_profile_save_risk_and_view_independence(self):
        before=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**before,'strategy':'ob_sr_minute_hourly',
            'timeframe':'D','opposite_action':'reverse','sma_enabled':True,'sma_exit_enabled':True})
        self.assertEqual(response.status_code,200,response.text)
        cfg=response.json()['config'];self.assertEqual((cfg['timeframe'],cfg['opposite_action']),('1','close_only'))
        self.assertFalse(cfg['sma_enabled'] or cfg['sma_exit_enabled'] or cfg['order_block']['filter_breaks'])
        self.assertEqual(cfg['minute_entry_window_minutes'],5)
        for minutes in (5,10,15):
            updated=self.client.put('/api/live/settings',json={**cfg,'minute_entry_window_minutes':minutes})
            self.assertEqual(updated.status_code,200);self.assertEqual(updated.json()['config']['minute_entry_window_minutes'],minutes)
        self.assertEqual(self.client.put('/api/live/settings',json={**cfg,'minute_entry_window_minutes':7}).status_code,422)
        for key in ('stop_dollars','leverage','consecutive_losses','loss_streak_scope','daily_loss_pct',
                    'pnl_trailing_enabled','weekly_equity_trailing_enabled','saved_symbol_lists'):
            self.assertEqual(cfg[key],before[key])
        self.assertFalse(response.json()['entries']);self.assertTrue(response.json()['hourly_entry_slot']['enabled'])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=ob_sr_minute_hourly').status_code,200)
        from test_order_block_sr import ob_rows,NOW
        data=ob_rows();start=int(NOW)//86400*86400
        daily=[{**r,'time':start-(len(data)-i-1)*86400} for i,r in enumerate(data)]
        with patch('thoth.app.candles',return_value=daily),patch('time.time',return_value=NOW+20):
            response=self.client.get('/api/chart/BTCUSDT?interval=D&include_order_block=true')
            self.assertEqual(response.status_code,200,response.text)
            self.assertIn('total entries capped by Maximum Positions',response.json()['indicator_status'])
            self.assertIn('NO entry filters',response.json()['order_block_status'])
        self.assertEqual(self.client.get('/api/live').json()['config']['timeframe'],'1')

    def test_hour_gate_minute_chart_displays_bounce_rejection_using_native_previous_close(self):
        before=self.client.get('/api/live').json()['config']
        cfg=self.client.put('/api/live/settings',json={**before,'strategy':'ob_sr_hour_gate'}).json()['config']
        start=1793275200
        levels={'long_support_major':dict(value=99,pivot_time=start-600),'short_resistance_major':dict(value=101,pivot_time=start-600)}
        rows=[dict(time=start-120,open=100,high=100,low=100,close=100,volume=0),
              dict(time=start-60,open=100,high=102,low=98,close=101,volume=0),
              dict(time=start,open=101,high=102,low=98,close=99,volume=0)]
        old=[dict(time=r['time'],levels=levels,signal='Short',entry_sources=['sr:short_support_major'],sma=None) for r in rows[:-1]]
        with patch('thoth.app.candles',return_value=rows),patch('thoth.app.evaluate',return_value=old),patch('time.time',return_value=start+10):
            response=self.client.get('/api/chart/PAXGUSDT?interval=1')
        self.assertEqual(response.status_code,200,response.text)
        body=response.json();refs=body['sr_analysis']
        self.assertEqual(refs[-2]['signal'],'Long');self.assertIn('sr_bounce:long_support_major',refs[-2]['entry_sources'])
        self.assertEqual(refs[-1]['signal'],'Short');self.assertIn('sr_rejection:short_resistance_major',refs[-1]['entry_sources'])
        self.assertTrue(refs[-1]['provisional']);self.assertIn('Bounce/Rejection ONLY',body['sr_reference_status'])
        self.assertEqual(body['analysis'],refs)
        saved=self.client.get('/api/live').json()['config']
        self.assertEqual(saved,cfg);self.assertFalse(self.client.get('/api/live').json()['entries'])

    def test_delayed_closed_30m_profile_keeps_risk_and_uses_no_minute_exit(self):
        before=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**before,'strategy':'ob_sr_30m_delayed','timeframe':'1','sma_exit_enabled':True,'major':False,'minor':True})
        self.assertEqual(response.status_code,200,response.text);body=response.json();cfg=body['config']
        self.assertEqual(cfg['timeframe'],'30');self.assertTrue(cfg['major']);self.assertFalse(cfg['minor'] or cfg['sma_exit_enabled'] or cfg['order_block']['filter_breaks'])
        self.assertFalse(body['entries']);self.assertEqual(body['delayed_30m'],{})
        for key in ('stop_dollars','leverage','max_positions','daily_loss_pct','saved_symbol_lists','symbols','trailing_enabled','entry_daily_enabled','entry_weekend_enabled','opposite_action'):
            self.assertEqual(cfg[key],before[key])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=ob_sr_30m_delayed').status_code,200)
        from test_order_block_sr import ob_rows,NOW
        data=ob_rows();start=int(NOW)//1800*1800
        source=[{**row,'time':start-(len(data)-i-1)*1800} for i,row in enumerate(data)]
        with patch('thoth.app.candles',return_value=source),patch('time.time',return_value=NOW+20):
            chart=self.client.get('/api/chart/BTCUSDT?interval=30&environment=live&include_order_block=true').json()
        self.assertIn('7 minutes after close',chart['indicator_status']);self.assertIn('No 1m signal entry or exit',chart['indicator_status'])
        self.assertIn('no 1m trading stage',chart['sr_reference_status']);self.assertIn(':07/:37',chart['order_block_status'])

    def test_no_sma_pullback_15m_confirmation_profile_and_same_30m_chart_levels(self):
        before=self.client.get('/api/live').json()['config']
        saved=self.client.put('/api/live/settings',json={**before,'strategy':'major_pullback_30m_intrabar','timeframe':'60','major':False,'minor':True,'sma_enabled':True,'sma_exit_enabled':True}).json()
        cfg=saved['config'];self.assertEqual(cfg['timeframe'],'30');self.assertTrue(cfg['major']);self.assertFalse(cfg['minor'] or cfg['sma_enabled'] or cfg['sma_7_50_filter_enabled'] or cfg['sma_exit_enabled'])
        self.assertFalse(saved['entry_filters']['sma200']['enabled']);self.assertFalse(saved['entry_filters']['major_pullback_intrabar']['fixed_entry_windows'])
        for key in ('position_value','stop_dollars','leverage','max_positions','daily_loss_pct','coin_breakeven_enabled','coin_pnl_trailing_enabled','pnl_trailing_enabled','entry_daily_enabled','entry_weekend_enabled','opposite_action','symbols'):
            self.assertEqual(cfg[key],before[key])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=major_pullback_30m_intrabar').status_code,200)
        from test_major_pullback_intrabar import BASE,D,packet,levels
        now=BASE+905;p=packet(now);lv=levels()
        def market(symbol,tf):return p['confirmation_15'] if tf=='15' else p['primary']['30']
        def reference(history,cfg,*a,**k):
            chosen=lv if cfg.timeframe=='30' else {'long_support_major':dict(value=90,pivot_time=0)}
            return [dict(time=r['time'],levels=chosen,signal=None,entry_sources=[],sma=None) for r in history if r['time']+(900 if cfg.timeframe=='15' else 1800)<=now]
        with patch('thoth.app.candles',side_effect=market),patch('thoth.app.evaluate',side_effect=reference),patch('time.time',return_value=now):
            result=self.client.get('/api/chart/BTCUSDT?interval=15')
        self.assertEqual(result.status_code,200,result.text);chart=result.json()
        self.assertIn('NO SMA',chart['indicator_status']);self.assertIn('SAME 30m Major levels',chart['sr_reference_status'])
        self.assertEqual(chart['sr_analysis'][-2]['levels']['long_support_major']['value'],100)
        self.assertEqual(chart['sr_analysis'][-2]['entry_sources'],['sr_bounce:long_support_major']);self.assertFalse(chart['sr_analysis'][-2]['provisional'])
        self.assertFalse(self.client.get('/api/live').json()['entries'])

    def test_live_trend_breakout_is_separate_and_preserves_risk_and_chart_sources(self):
        before=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**before,'strategy':'trend_major_breakout_30m_close','timeframe':'1','major':False,'minor':True,'sma_enabled':True,'sma_exit_enabled':True})
        self.assertEqual(response.status_code,200,response.text);data=response.json();cfg=data['config']
        self.assertEqual(cfg['timeframe'],'30');self.assertTrue(cfg['major']);self.assertFalse(cfg['minor'] or cfg['sma_exit_enabled'] or cfg['sma_enabled'] or cfg['sma_7_50_filter_enabled'])
        for key in ('position_value','stop_dollars','leverage','max_positions','daily_loss_pct','coin_breakeven_enabled','coin_pnl_trailing_enabled','pnl_trailing_enabled','opposite_action','symbols','entry_weekend_enabled','entry_daily_enabled'):
            self.assertEqual(cfg[key],before[key])
        self.assertFalse(data['entries']);self.assertTrue(data['entry_filters']['sma200']['enabled']);self.assertTrue(data['entry_filters']['trend_breakout']['enabled']);self.assertFalse(data['entry_filters']['trend_pullback']['enabled'])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=trend_major_breakout_30m_close').status_code,200)
        self.assertFalse(self.client.get('/api/live/trend-pullback').json()['collection_supported'])
        start=1793275200//1800*1800;d=1800;lv={'long_resistance_major':dict(value=100.5,pivot_time=start-5*d),'short_support_major':dict(value=100,pivot_time=start-5*d)}
        rows=[dict(time=start-2*d,open=100,high=100,low=100,close=100,volume=0),dict(time=start-d,open=100,high=102,low=99,close=101,volume=0),dict(time=start,open=101,high=102,low=98,close=99,volume=0)]
        old=[dict(time=r['time'],levels=lv,signal=None,entry_sources=[],sma=None) for r in rows[:-1]]
        with patch('thoth.app.candles',return_value=rows),patch('thoth.app.evaluate',return_value=old),patch('time.time',return_value=start+10):chart=self.client.get('/api/chart/BTCUSDT?interval=30').json()
        self.assertIn('Major breakout',chart['indicator_status']);self.assertIn('not proof of orders',chart['sr_reference_status'])
        self.assertEqual(chart['sr_analysis'][-2]['entry_sources'],['sr:long_resistance_major']);self.assertEqual(chart['sr_analysis'][-1]['entry_sources'],['sr:short_support_major'])
        # Switching back still exposes only the pullback profile's required rule set.
        back=self.client.put('/api/live/settings',json={**cfg,'strategy':'trend_major_pullback_30m_close'}).json()
        self.assertTrue(back['entry_filters']['trend_pullback']['enabled']);self.assertFalse(back['entry_filters']['trend_breakout']['enabled'])

    def test_live_trend_pullback_profile_risk_observer_status_and_chart(self):
        before=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**before,'strategy':'trend_major_pullback_30m_close','timeframe':'1','major':False,'minor':True,'sma_enabled':True,'sma_exit_enabled':True,'sma_7_50_filter_enabled':True})
        self.assertEqual(response.status_code,200,response.text);data=response.json();cfg=data['config']
        self.assertEqual(cfg['timeframe'],'30');self.assertTrue(cfg['major']);self.assertFalse(cfg['minor'] or cfg['sma_exit_enabled'] or cfg['sma_enabled'] or cfg['sma_7_50_filter_enabled'])
        for key in ('position_value','stop_dollars','leverage','max_positions','daily_loss_pct','coin_breakeven_enabled','coin_breakeven_trigger_dollars','coin_pnl_trailing_enabled','pnl_trailing_enabled','opposite_action','symbols','entry_weekend_enabled','entry_daily_enabled'):
            self.assertEqual(cfg[key],before[key])
        self.assertFalse(data['entries']);self.assertTrue(data['entry_filters']['sma200']['enabled']);self.assertEqual(data['entry_filters']['trend_pullback']['risk_mode'],'saved_account_settings')
        self.assertEqual(self.client.get('/api/live/analysis?strategy=trend_major_pullback_30m_close').status_code,200)
        for path in ('/api/live/trend-pullback','/api/live/trend-pullback/export'):
            report=self.client.get(path).json();self.assertTrue(report['collection_supported']);self.assertEqual(report['selected_strategy'],'trend_major_pullback_30m_close')
        start=1793275200//1800*1800;d=1800
        lv={'long_support_major':dict(value=99,pivot_time=start-5*d),'short_resistance_major':dict(value=101,pivot_time=start-5*d)}
        rows=[dict(time=start-2*d,open=100,high=100,low=100,close=100,volume=0),dict(time=start-d,open=100,high=102,low=98,close=101,volume=0),dict(time=start,open=101,high=102,low=98,close=99,volume=0)]
        old=[dict(time=r['time'],levels=lv,signal=None,entry_sources=[],sma=None) for r in rows[:-1]]
        with patch('thoth.app.candles',return_value=rows),patch('thoth.app.evaluate',return_value=old),patch('time.time',return_value=start+10):chart=self.client.get('/api/chart/BTCUSDT?interval=30').json()
        self.assertIn('CLOSED 1h SMA200',chart['indicator_status']);self.assertIn('not proof of orders',chart['sr_reference_status'])
        self.assertIn('sr_bounce:long_support_major',chart['sr_analysis'][-2]['entry_sources']);self.assertIn('sr_rejection:short_resistance_major',chart['sr_analysis'][-1]['entry_sources'])

    def test_unfiltered_sr_profile_risk_and_native_chart(self):
        before=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**before,'strategy':'sr_4h_daily_unfiltered','timeframe':'1','minor':True,'major':False,'sma_exit_enabled':True,'sma_enabled':True,'sma_7_50_filter_enabled':True})
        self.assertEqual(response.status_code,200,response.text);cfg=response.json()['config']
        self.assertEqual(cfg['timeframe'],'240');self.assertTrue(cfg['major']);self.assertFalse(cfg['minor'] or cfg['sma_exit_enabled'] or cfg['sma_enabled'] or cfg['sma_7_50_filter_enabled'])
        for key in ('stop_dollars','leverage','max_positions','daily_loss_pct','coin_breakeven_enabled','coin_pnl_trailing_enabled','opposite_action','symbols','entry_weekend_enabled','entry_daily_enabled'):
            self.assertEqual(cfg[key],before[key])
        self.assertFalse(response.json()['entries'])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=sr_4h_daily_unfiltered').status_code,200)
        for tf,d in [('240',14400),('D',86400)]:
            start=1793275200//d*d
            lv={'long_support_major':dict(value=99,pivot_time=start-5*d),'short_resistance_major':dict(value=101,pivot_time=start-5*d)}
            rows=[dict(time=start-2*d,open=100,high=100,low=100,close=100,volume=0),dict(time=start-d,open=100,high=102,low=98,close=101,volume=0),dict(time=start,open=101,high=102,low=98,close=99,volume=0)]
            old=[dict(time=r['time'],levels=lv,signal=None,entry_sources=[],sma=None) for r in rows[:-1]]
            with patch('thoth.app.candles',return_value=rows),patch('thoth.app.evaluate',return_value=old),patch('time.time',return_value=start+10):
                result=self.client.get('/api/chart/BTCUSDT?interval='+tf)
            self.assertEqual(result.status_code,200,result.text);chart=result.json()
            self.assertIn('no indicator entry filters',chart['indicator_status']);self.assertIn('bounce/rejection',chart['sr_reference_status'])
            self.assertIn('sr_bounce:long_support_major',chart['sr_analysis'][-2]['entry_sources'])
            self.assertIn('sr_rejection:short_resistance_major',chart['sr_analysis'][-1]['entry_sources'])
            self.assertTrue(chart['sr_analysis'][-1]['provisional'])

    def test_price_sma50_closed_profile_risk_chart_and_analysis(self):
        before=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**before,'strategy':'price_sma50_30m_close','timeframe':'1','sma_exit_enabled':True,'sma_enabled':True})
        self.assertEqual(response.status_code,200,response.text);cfg=response.json()['config']
        self.assertEqual(cfg['timeframe'],'30');self.assertFalse(cfg['sma_exit_enabled'] or cfg['sma_enabled'] or cfg['sma_7_50_filter_enabled'])
        for key in ('stop_dollars','leverage','max_positions','daily_loss_pct','coin_breakeven_enabled','coin_pnl_trailing_enabled','opposite_action','symbols','entry_weekend_enabled','entry_daily_enabled','sma_length'):
            self.assertEqual(cfg[key],before[key])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=price_sma50_30m_close').status_code,200)
        from test_price_sma50 import candles,D
        source=candles([100]*50+[99,101,102]);now=source[-1]['time']+5
        with patch('thoth.app.candles',return_value=source),patch('time.time',return_value=now),patch('thoth.indicator.time',return_value=now):
            chart=self.client.get('/api/chart/BTCUSDT?interval=30&environment=live').json()
        self.assertIn('price versus SMA50',chart['indicator_status']);self.assertIn('no 1m',chart['indicator_status'].lower())
        self.assertAlmostEqual(chart['sma'][-1]['value'],sum(r['close'] for r in source[-50:])/50)
        self.assertEqual(chart['analysis'][-1]['time'],source[-2]['time']);self.assertEqual(chart['analysis'][-1]['signal'],'Long')

    def test_closed_sr_rsi_delayed_profile_and_chart(self):
        before=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**before,'strategy':'sr_rsi_30m_delayed','timeframe':'1','minor':True,'major':False,'rsi':{**before['rsi'],'calculation_mode':'uploaded_pine','signal_rules':'eight_crossings','volume_filter':True}})
        self.assertEqual(response.status_code,200,response.text);cfg=response.json()['config']
        self.assertEqual(cfg['timeframe'],'30');self.assertFalse(cfg['minor'] or cfg['sma_exit_enabled'])
        self.assertEqual(cfg['rsi']['signal_rules'],'original_six');self.assertEqual(cfg['rsi']['calculation_mode'],'fixed');self.assertFalse(cfg['rsi']['volume_filter'])
        for key in ('stop_dollars','leverage','max_positions','daily_loss_pct','coin_breakeven_enabled','coin_pnl_trailing_enabled','opposite_action','symbols'):
            self.assertEqual(cfg[key],before[key])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=sr_rsi_30m_delayed').status_code,200)
        from test_order_block_sr import ob_rows,NOW
        data=ob_rows();start=int(NOW)//1800*1800;source=[{**row,'time':start-(len(data)-i-1)*1800} for i,row in enumerate(data)]
        with patch('thoth.app.candles',return_value=source),patch('time.time',return_value=NOW+20):
            response=self.client.get('/api/chart/BTCUSDT?interval=30&environment=live&include_rsi=true&include_order_block=true')
        self.assertEqual(response.status_code,200,response.text);chart=response.json()
        self.assertIn('six fixed RSI',chart['indicator_status']);self.assertIn('no 1m trading stage',chart['sr_reference_status']);self.assertIn('display only',chart['order_block_status'])
        self.assertTrue(chart['rsi_analysis'])

    def test_closed_30m_two_direction_profile_and_native_chart_interval(self):
        before=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**before,'strategy':'ob_sr_30m_close_two_direction','timeframe':'D','minor':True,'major':False,'sma_exit_enabled':True})
        self.assertEqual(response.status_code,200,response.text);cfg=response.json()['config']
        self.assertEqual((cfg['timeframe'],cfg['opposite_action']),('1','reverse'))
        self.assertTrue(cfg['major']);self.assertFalse(cfg['minor'] or cfg['sma_exit_enabled'])
        for key in ('stop_dollars','leverage','max_positions','daily_loss_pct','saved_symbol_lists','symbols','trailing_enabled','entry_daily_enabled','entry_weekend_enabled'):
            self.assertEqual(cfg[key],before[key])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=ob_sr_30m_close_two_direction').status_code,200)
        from test_order_block_sr import ob_rows,NOW
        data=ob_rows();start=int(NOW)//1800*1800
        source=[{**row,'time':start-(len(data)-i-1)*1800} for i,row in enumerate(data)]
        with patch('thoth.app.candles',return_value=source) as market,patch('time.time',return_value=NOW+20):
            chart=self.client.get('/api/chart/BTCUSDT?interval=30&environment=live&include_order_block=true')
        self.assertEqual(chart.status_code,200,chart.text);market.assert_called_once_with('BTCUSDT','30')
        body=chart.json();self.assertIn('CLOSED 30m permission',body['indicator_status'])
        self.assertIn('NO minor',body['indicator_status']);self.assertIn('CLOSED candles only',body['sr_reference_status'])
        self.assertIn('CLOSED candles',body['order_block_status']);self.assertFalse(self.client.get('/api/live').json()['entries'])
        from thoth.signal_sources import source_label
        self.assertIn('30-minute',source_label(['htf:30:sr:short_support_major']))

    def test_two_direction_window_profile_preserves_risk_and_exposes_both_sr_modes(self):
        before=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**before,'strategy':'ob_sr_windows_two_direction',
            'timeframe':'D','opposite_action':'close_only','sma_enabled':True,'sma_exit_enabled':True})
        self.assertEqual(response.status_code,200,response.text)
        body=response.json();cfg=body['config']
        self.assertEqual((cfg['timeframe'],cfg['opposite_action']),('1','reverse'))
        self.assertFalse(cfg['sma_enabled'] or cfg['sma_exit_enabled'] or cfg['order_block']['filter_breaks'])
        for key in ('stop_dollars','leverage','max_positions','daily_loss_pct','saved_symbol_lists','symbols','trailing_enabled','entry_daily_enabled','entry_weekend_enabled'):
            self.assertEqual(cfg[key],before[key])
        self.assertFalse(body['entries'])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=ob_sr_windows_two_direction').status_code,200)
        from test_order_block_sr import ob_rows,NOW
        rows=ob_rows();start=int(NOW)//3600*3600
        rows=[{**row,'time':start-(len(rows)-index-1)*3600} for index,row in enumerate(rows)]
        with patch('thoth.app.candles',return_value=rows),patch('time.time',return_value=NOW+20):
            chart=self.client.get('/api/chart/BTCUSDT?interval=60&environment=live&include_order_block=true').json()
        self.assertIn('breakout AND Bounce/Rejection',chart['sr_reference_status'])
        self.assertIn('two-direction',chart['order_block_status'])
        self.assertIn('first entry, one reversal, then close only',chart['indicator_status'])

    def test_hour_gate_preserves_risk_and_all_lists_with_main50_selected(self):
        before=self.client.get('/api/live').json()['config']
        leaders=self.client.get('/api/live/market-leaders').json()['main_leaders']
        response=self.client.put('/api/live/settings',json={**before,'strategy':'ob_sr_hour_gate',
            'timeframe':'D','opposite_action':'reverse','sma_enabled':True,'sma_exit_enabled':True,
            'active_symbol_list':'main_leaders','symbols':leaders})
        self.assertEqual(response.status_code,200,response.text)
        cfg=response.json()['config'];self.assertEqual((cfg['timeframe'],cfg['opposite_action']),('1','close_only'))
        self.assertEqual(len(cfg['symbols']),50);self.assertFalse(cfg['sma_enabled'] or cfg['sma_exit_enabled'])
        for key in ('stop_dollars','leverage','daily_loss_pct','pnl_trailing_enabled','coin_pnl_trailing_enabled',
                    'daily_equity_trailing_drop_dollars','three_day_equity_trailing_drop_dollars','weekly_equity_trailing_drop_dollars'):
            self.assertEqual(cfg[key],before[key])
        for name in ('main','tradfi','tradfi_leaders'):
            self.assertEqual(cfg['saved_symbol_lists'][name],before['saved_symbol_lists'][name])
        self.assertFalse(response.json()['entries'])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=ob_sr_hour_gate').status_code,200)
        from test_order_block_sr import ob_rows,NOW
        data=ob_rows();start=int(NOW)//86400*86400
        daily=[{**r,'time':start-(len(data)-i-1)*86400} for i,r in enumerate(data)]
        with patch('thoth.app.candles',return_value=daily),patch('time.time',return_value=NOW+20):
            response=self.client.get('/api/chart/BTCUSDT?interval=D&include_order_block=true')
            self.assertEqual(response.status_code,200,response.text)
            self.assertIn('opposite CLOSED 1m signal closes only',response.json()['indicator_status'])
            self.assertIn('NO entry filters',response.json()['order_block_status'])
        self.assertEqual(self.client.get('/api/live').json()['config']['timeframe'],'1')

    def test_closed_normal_profile_saves_without_filters_and_chart_is_view_only(self):
        before=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**before,'strategy':'order_block_sr_1h_close','timeframe':'D','sma_exit_enabled':True,'sma_enabled':True})
        self.assertEqual(response.status_code,200,response.text)
        cfg=response.json()['config'];self.assertEqual(cfg['timeframe'],'60');self.assertFalse(cfg['sma_enabled'] or cfg['sma_exit_enabled'])
        for key in ('stop_dollars','leverage','daily_loss_pct','pnl_trailing_enabled','saved_symbol_lists'):
            self.assertEqual(cfg[key],before[key])
        from test_order_block_sr import ob_rows,NOW
        data=ob_rows();start=int(NOW)//86400*86400
        daily=[{**r,'time':start-(len(data)-i-1)*86400} for i,r in enumerate(data)]
        with patch('thoth.app.candles',return_value=daily),patch('time.time',return_value=NOW+20):
            response=self.client.get('/api/chart/BTCUSDT?interval=D&include_order_block=true')
            self.assertEqual(response.status_code,200,response.text)
            self.assertIn('NORMAL entries',response.json()['indicator_status'])
            self.assertIn('NO entry filters',response.json()['order_block_status'])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=order_block_sr_1h_close').status_code,200)
        self.assertEqual(self.client.get('/api/live').json()['config']['timeframe'],'60')

    def test_closed_inverted_profile_save_and_chart_view_are_separate(self):
        before=self.client.get('/api/live').json()['config']
        cfg={**before,'strategy':'order_block_sr_1h_inverted_close','timeframe':'D','sma_enabled':True,'sma_exit_enabled':True}
        response=self.client.put('/api/live/settings',json=cfg);self.assertEqual(response.status_code,200,response.text)
        saved=response.json()['config'];self.assertEqual(saved['timeframe'],'60');self.assertFalse(saved['sma_exit_enabled'] or saved['sma_enabled'])
        for key in ('stop_dollars','daily_loss_pct','leverage','pnl_trailing_enabled','coin_pnl_trailing_enabled'):
            self.assertEqual(saved[key],before[key])
        from test_order_block_sr import ob_rows,NOW
        from test_tradfi import hourly
        day_start=int(NOW)//86400*86400
        data=ob_rows();daily=[{**row,'time':day_start-(len(data)-i-1)*86400} for i,row in enumerate(data)]
        with patch('thoth.app.candles',return_value=daily),patch('time.time',return_value=NOW+20):
            response=self.client.get('/api/chart/BTCUSDT?interval=D&include_order_block=true')
            self.assertEqual(response.status_code,200,response.text)
            self.assertIn('NO volume filter',response.json()['indicator_status'])
            self.assertIn('NO entry filters',response.json()['order_block_status'])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=order_block_sr_1h_inverted_close').status_code,200)
        self.assertEqual(self.client.get('/api/live').json()['config']['timeframe'],'60')

    def test_tradfi_profile_and_saved_lists_survive_save_and_chart_view(self):
        current=self.client.get('/api/live').json()['config']
        response=self.client.put('/api/live/settings',json={**current,'strategy':'order_block_sr_1h','timeframe':'D',
            'active_symbol_list':'tradfi','symbols':['SOXLUSDT'],'major':False,'minor':False})
        self.assertEqual(response.status_code,200,response.text)
        cfg=response.json()['config'];self.assertEqual(cfg['timeframe'],'60')
        self.assertEqual(cfg['saved_symbol_lists']['main'],current['symbols'])
        self.assertEqual(cfg['saved_symbol_lists']['tradfi'],['SOXLUSDT'])
        self.assertEqual(self.client.get('/api/live/analysis?strategy=order_block_sr_1h').status_code,200)
        from test_order_block_sr import ob_rows,NOW
        from test_tradfi import hourly
        for interval in ('60','D'):
            with patch('thoth.app.candles',return_value=hourly(ob_rows(),NOW)),patch('time.time',return_value=NOW+20):
                chart=self.client.get('/api/chart/SOXLUSDT',params={'interval':interval,'include_order_block':'true'})
                self.assertEqual(chart.status_code,200,chart.text)
                self.assertIn('1h Order Block OR',chart.json()['indicator_status'])
        self.assertEqual(self.client.get('/api/live').json()['config']['timeframe'],'60')

    def test_combined_order_block_sr_profile_save_analysis_and_chart_are_independent(self):
        from test_order_block_sr import ob_rows,NOW
        response=self.client.put('/api/live/settings',json={'strategy':'order_block_sr_intrabar','timeframe':'D','major':False,'minor':False,'daily_loss_pct':35,'portfolio_loss_enabled':True,'portfolio_loss_pct':25})
        self.assertEqual(response.status_code,200,response.text)
        saved=self.client.get('/api/live').json()['config']
        self.assertEqual(saved['timeframe'],'240');self.assertTrue(saved['major'] and not saved['minor'])
        self.assertFalse(saved['sma_enabled'] or saved['sma_exit_enabled'])
        self.assertEqual(saved['daily_loss_pct'],35);self.assertEqual(saved['portfolio_loss_pct'],25)
        self.assertEqual(self.client.get('/api/live/analysis?strategy=order_block_sr_intrabar').status_code,200)
        with patch('thoth.app.candles',return_value=ob_rows()),patch('time.time',return_value=NOW):
            response=self.client.get('/api/chart/BTCUSDT?interval=240&include_order_block=true')
        self.assertEqual(response.status_code,200,response.text)
        self.assertIn('Order Block OR Major S/R',response.json()['indicator_status'])
        self.assertIn('Volume > MA 20',response.json()['order_block_status'])
        self.assertEqual(self.client.get('/api/live').json()['config'],saved)

    def test_unfiltered_order_block_strategy_chart_boxes_and_analysis_on_all_views(self):
        from test_order_block_intrabar import rows
        response=self.client.put('/api/live/settings',json={'strategy':'order_block_intrabar','timeframe':'1','sma_enabled':True,'order_block':{'filter_breaks':True}})
        self.assertEqual(response.status_code,200,response.text)
        saved=self.client.get('/api/live').json()['config']
        self.assertEqual(saved['timeframe'],'240');self.assertFalse(saved['sma_enabled'] or saved['sma_exit_enabled'] or saved['order_block']['filter_breaks'])
        for interval,duration in [('1',60),('5',300),('60',3600),('240',14400),('D',86400)]:
            history=rows();start=history[-1]['time']//duration*duration
            history=[{**row,'time':start-(len(history)-i-1)*duration} for i,row in enumerate(history)]
            with patch('thoth.app.candles',return_value=history),patch('time.time',return_value=start+20):
                response=self.client.get('/api/chart/BTCUSDT?interval='+interval+'&include_order_block=true')
            self.assertEqual(response.status_code,200,response.text)
            body=response.json();self.assertIn('NO FILTERS',body['order_block_status'])
            self.assertIn({'kind':'bullish_formed','side':'Long'},body['order_block_analysis'][-1]['events'])
            self.assertTrue(body['order_block_analysis'][-1]['zones']['demand'])
        self.assertEqual(self.client.get('/api/live').json()['config'],saved)
        self.assertEqual(self.client.get('/api/live/analysis?strategy=order_block_intrabar').status_code,200)

    def test_order_block_5m_reference_is_read_only_and_strategy_filter_available(self):
        from test_order_block import formation_rows
        response=self.client.put('/api/live/settings',json={'strategy':'sr_order_block_gate'})
        self.assertEqual(response.status_code,200,response.text)
        before=self.client.get('/api/live').json()['config']
        self.assertEqual(before['timeframe'],'5');self.assertFalse(before['sma_exit_enabled'])
        rows=formation_rows()
        with patch('thoth.app.candles',return_value=rows),patch('time.time',return_value=rows[-1]['time']+20):
            response=self.client.get('/api/chart/BTCUSDT?interval=5&include_order_block=true')
            self.assertEqual(response.status_code,200,response.text)
            body=response.json();self.assertEqual(body['chart_signal_strategy'],'sr_breakout')
            self.assertIn({'kind':'bullish_formed','side':'Long'},body['order_block_analysis'][-1]['events'])
            self.assertIn('trading confirmation remains 5m',body['order_block_status'])
            hidden=self.client.get('/api/chart/BTCUSDT?interval=5&include_order_block=false').json()
            self.assertEqual(hidden['order_block_analysis'],[])
        self.assertEqual(self.client.get('/api/live').json()['config'],before)
        self.assertEqual(self.client.get('/api/live/analysis?strategy=sr_order_block_gate').status_code,200)
        self.assertFalse(self.client.get('/api/live').json()['entries'])

    def test_order_block_boxes_use_every_chart_interval_without_changing_trading(self):
        from test_order_block import formation_rows
        from thoth.timeframes import interval_seconds
        response=self.client.put('/api/live/settings',json={'strategy':'sr_order_block_gate'})
        self.assertEqual(response.status_code,200)
        before=self.client.get('/api/live').json()['config']
        for interval,label in [('1','1m'),('5','5m'),('60','1h'),('240','4h'),('D','Daily')]:
            rows=formation_rows()
            for i,row in enumerate(rows):row['time']=i*interval_seconds(interval)
            with self.subTest(interval=interval),patch('thoth.app.candles',return_value=rows),patch('time.time',return_value=rows[-1]['time']+20):
                response=self.client.get('/api/chart/BTCUSDT',params={'interval':interval,'include_order_block':'true'})
                self.assertEqual(response.status_code,200,response.text)
                result=response.json();last=result['order_block_analysis'][-1]
                self.assertEqual(last['zones']['demand'][0]['high'],106)
                self.assertEqual(last['zones']['demand'][0]['low'],97)
                self.assertIn('Order Block '+label+' chart references',result['order_block_status'])
                self.assertIn('trading confirmation remains 5m',result['order_block_status'])
        self.assertEqual(self.client.get('/api/live').json()['config'],before)
        self.assertEqual(before['timeframe'],'5')
        self.assertFalse(self.client.get('/api/live').json()['entries'])

    def test_sma_strategy_order_block_chart_has_no_filters_and_only_formation_events(self):
        from test_order_block import formation_rows
        from thoth.timeframes import interval_seconds
        self.assertEqual(self.client.put('/api/live/settings',json={'strategy':'sma_7_50_intrabar'}).status_code,200)
        before=self.client.get('/api/live').json()['config']
        template=formation_rows()
        for row in template[:-3]:row.update(open=50,close=50,high=51,low=49)
        for interval in ('1','5','60','240','D'):
            duration=interval_seconds(interval);start=1793000000//duration*duration
            rows=[{**row,'volume':0,'time':start-(len(template)-i-1)*duration} for i,row in enumerate(template)]
            with patch('thoth.app.candles',return_value=rows),patch('time.time',return_value=start+10):
                response=self.client.get('/api/chart/BTCUSDT',params={'interval':interval,'include_order_block':'true'})
            self.assertEqual(response.status_code,200,response.text)
            data=response.json();events=data['order_block_analysis'][-1]['events']
            self.assertIn({'kind':'bullish_formed','side':'Long'},events)
            self.assertFalse(any(event['kind'] in ('supply_breakout','demand_breakdown') for event in events))
            self.assertIn('Unfiltered Order Block',data['order_block_status'])
        self.assertEqual(self.client.get('/api/live').json()['config'],before)

    def test_sr_chart_arrows_ignore_trading_filters_on_all_intervals(self):
        from test_indicator import fixture
        from thoth.timeframes import interval_seconds
        cfg={'strategy':'sma_7_50','major':False,'minor':False,'sma_enabled':True,'sma_7_50_filter_enabled':True,'sma_length':500}
        self.assertEqual(self.client.put('/api/live/settings',json=cfg).status_code,200)
        before=self.client.get('/api/live').json()['config']
        for interval in ('1','5','60','240','D'):
            rows=fixture(500);duration=interval_seconds(interval)
            for i,row in enumerate(rows):row['time']=i*duration
            with self.subTest(interval=interval),patch('thoth.app.candles',return_value=rows),patch('time.time',return_value=500*duration):
                response=self.client.get('/api/chart/BTCUSDT',params={'interval':interval})
                self.assertEqual(response.status_code,200,response.text)
                data=response.json();signals=[bar for bar in data['sr_analysis'] if bar['signal']]
                self.assertTrue(signals)
                families={source.rsplit('_',1)[-1] for bar in signals for source in bar['entry_sources']}
                self.assertEqual(families,{'major'})
                self.assertIn('without trading entry filters',data['sr_reference_status'])
        self.assertEqual(self.client.get('/api/live').json()['config'],before)
        self.assertFalse(self.client.get('/api/live').json()['entries'])

    def test_forming_sr_arrow_uses_confirmed_levels_and_is_display_only(self):
        levels={'long_resistance_major':dict(value=101,pivot_time=0),'short_support_major':dict(value=99,pivot_time=0)}
        closed=dict(time=0,close=100,levels=levels,sma=None,signal=None)
        before=self.client.get('/api/live').json()['config']
        for price,side in ((102,'Long'),(98,'Short'),(100,None)):
            rows=[dict(time=0,open=100,close=100,high=101,low=99,volume=10),dict(time=60,open=100,close=price,high=103,low=97,volume=10)]
            with self.subTest(price=price),patch('thoth.app.candles',return_value=rows),patch('thoth.app.evaluate',return_value=[closed]),patch('time.time',return_value=80):
                data=self.client.get('/api/chart/BTCUSDT?interval=1').json()
                preview=data['sr_analysis'][-1]
                self.assertTrue(preview['provisional']);self.assertEqual(preview['signal'],side)
                self.assertEqual(preview['levels'],levels)
                self.assertEqual(data['analysis'],[closed])
        self.assertEqual(self.client.get('/api/live').json()['config'],before)

    def test_removed_modes_and_controls_are_unavailable(self):
        self.assertEqual(self.client.get('/').status_code,200)
        routes={r.path for r in app.routes}
        for path in ('/api/state','/api/settings','/api/control/{action}','/api/paper/orders','/api/paper/marks','/api/testnet','/api/testnet/activate'):
            self.assertNotIn(path,routes)
        for path in ('/api/paper/orders','/api/testnet/activate','/api/control/start'):
            self.assertIn(self.client.post(path,json={}).status_code,(404,405))
        for environment in ('paper','testnet'):
            self.assertEqual(self.client.get('/api/chart/ETHUSDT?environment='+environment).status_code,422)
            self.assertEqual(self.client.get('/api/quote/ETHUSDT?environment='+environment).status_code,422)
            self.assertEqual(self.client.post('/api/connection/verify?environment='+environment).status_code,422)
        html=self.client.get('/').text
        for removed in ('viewMode','paperPanel','testnetDialog','Paper simulation','Bybit testnet'):
            self.assertNotIn(removed,html)
        self.assertIn('LIVE · REAL FUNDS',html)

    def test_validation_and_origin(self):
        self.assertEqual(self.client.put('/api/live/settings', json={'daily_loss_pct': -1}).status_code, 422)
        self.assertEqual(self.client.post('/api/live/activate', headers={'Origin': 'https://attacker.example'}).status_code, 403)
        self.assertEqual(self.client.get('/', headers={'Host': 'attacker.example'}).status_code, 400)

    def test_entire_watchlist_saves_and_single_letter_coins_are_accessible(self):
        catalogue=self.client.get('/api/watchlist').json()
        for group in ('main','tradfi'):
            symbols=[row['symbol'] for row in catalogue if row['selectable'] and (row.get('asset_group')=='tradfi')==(group=='tradfi')]
            response=self.client.put('/api/live/settings',json={'symbols':symbols,'active_symbol_list':group})
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(self.client.get('/api/live').json()['config']['symbols'],symbols)
        rows=[dict(time=i*60,open=100,high=101,low=99,close=100,volume=5) for i in range(201)]
        for symbol in ('HUSDT','WUSDT','SUSDT','FUSDT'):
            with self.subTest(symbol=symbol), patch('thoth.app.candles',return_value=rows), patch('thoth.app.quote',return_value={'price':100}):
                self.assertEqual(self.client.get('/api/chart/'+symbol).status_code,200)
                self.assertEqual(self.client.get('/api/quote/'+symbol).status_code,200)
                self.assertEqual(self.client.get('/api/live/history',params={'symbol':symbol}).status_code,200)
                self.assertEqual(self.client.get('/api/live/analysis',params={'symbol':symbol}).status_code,200)
        for symbol in ('USDT','badUSDT','H/USDT'):
            self.assertEqual(self.client.put('/api/live/settings',json={'symbols':[symbol]}).status_code,422)

    def test_signal_decisions_are_filtered_and_bounded(self):
        import json
        from thoth.app import live
        with live.db() as db:
            for symbol in ('JCTUSDT','ETHUSDT','JCTUSDT'):
                payload=dict(symbol=symbol,reason='skipped: recovery baseline')
                db.execute('INSERT INTO signal_decisions(time,symbol,payload) VALUES(?,?,?)',(1,symbol,json.dumps(payload)))
        result=self.client.get('/api/live/signal-decisions?symbol=JCTUSDT&limit=1')
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()['items'],[dict(symbol='JCTUSDT',reason='skipped: recovery baseline')])
        self.assertEqual(self.client.get('/api/live/signal-decisions?limit=201').status_code,422)

    def test_empty_scan_checks_are_analysis_only_in_api_and_exports(self):
        from thoth.app import live
        before=self.client.get('/api/live').json()['config']
        cfg={**before,'strategy':'sr_rsi_30m_delayed'}
        self.assertEqual(self.client.put('/api/live/settings',json=cfg).status_code,200)
        live._signal_decision('BTCUSDT','skipped: no qualifying CLOSED 30m S/R or RSI signal',dict(time=1,signal=None,signal_diagnostic=dict(candle={'time':0},signal=None,rsi_events=[],sr_sources=[],bounce_sources=[],conflict=False)))
        live._signal_decision('ETHUSDT','skipped: maximum positions reached',dict(time=2,signal='Long',entry_sources=['htf:30:rsi:ml_long_up']))
        alerts=self.client.get('/api/live/signal-alerts').json()
        self.assertEqual(alerts['total'],1);self.assertEqual(alerts['items'][0]['symbol'],'ETHUSDT')
        self.assertEqual(self.client.get('/api/live/signal-alerts/export').json()['total'],1)
        checks=self.client.get('/api/live/scan-checks').json();self.assertEqual(checks['total'],1);self.assertEqual(checks['items'][0]['symbol'],'BTCUSDT')
        self.assertEqual(self.client.get('/api/live/scan-checks/export').json()['total'],1)
        self.assertFalse(self.client.get('/api/live').json()['entries'])

    def test_signal_alert_export_includes_all_pages_and_linked_outcomes_without_writes(self):
        import json,sqlite3
        from thoth.app import live
        before=self.client.get('/api/live').json()
        with live.db() as db:
            for i in range(405):
                item=dict(symbol='ETHUSDT' if i%2 else 'SOLUSDT',time=i,observed_at=i,signal='Long',reason='queued: Long',alert_key='fixture-'+str(i),entry_sources=['ob:bullish_formed'])
                db.execute('INSERT INTO signal_decisions(time,symbol,payload) VALUES(?,?,?)',(i,item['symbol'],json.dumps(item)))
        with sqlite3.connect(Path(live.path).with_suffix('.execution.sqlite')) as db:
            db.execute('CREATE TABLE execution(link TEXT,phase TEXT,result TEXT,instrument TEXT)')
            db.executemany('INSERT INTO execution VALUES(?,?,?,?)', [('fixture-'+str(i),'protected','{}','{}') for i in range(405)])
        result=self.client.get('/api/live/signal-alerts/export?symbol=ETHUSDT&offset=50').json()
        self.assertEqual(len(result['items']),405);self.assertEqual(result['total'],405)
        self.assertEqual({x['symbol'] for x in result['items']},{'ETHUSDT','SOLUSDT'})
        self.assertTrue(all(x['execution_phase']=='protected' for x in result['items']))
        self.assertTrue(all(x['original_reason']=='queued: Long' for x in result['items']))
        after=self.client.get('/api/live').json()
        self.assertEqual(after['entries'],before['entries']);self.assertEqual(after['config'],before['config'])
        with live.db() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM signal_decisions').fetchone()[0],405)

    def test_signal_alerts_paginate_and_filter_saved_decisions(self):
        import json
        from thoth.app import live
        with live.db() as db:
            for i in range(55):
                payload=dict(symbol='JCTUSDT' if i%2 else 'ETHUSDT',time=i,signal='Long',reason='queued')
                db.execute('INSERT INTO signal_decisions(time,symbol,payload) VALUES(?,?,?)',(i,payload['symbol'],json.dumps(payload)))
        first=self.client.get('/api/live/signal-alerts').json()
        self.assertEqual(first['total'],55);self.assertEqual(len(first['items']),50)
        self.assertEqual(first['items'][0]['time'],54)
        second=self.client.get('/api/live/signal-alerts?offset=50').json()
        self.assertEqual(len(second['items']),5)
        filtered=self.client.get('/api/live/signal-alerts?symbol=JCTUSDT').json()
        self.assertEqual(filtered['total'],27)
        self.assertTrue(all(x['symbol']=='JCTUSDT' for x in filtered['items']))
        self.assertEqual(self.client.get('/api/live/signal-alerts?limit=101').status_code,422)
        self.assertEqual(self.client.get('/api/live/signal-alerts?offset=-1').status_code,422)

    def test_alert_watch_refresh_finds_old_visible_alert_after_pagination(self):
        import json
        from thoth.app import live
        with live.db() as db:
            for i in range(60):
                payload=dict(symbol='JCTUSDT',time=i,signal='Long',reason='queued',alert_key='fixture-'+str(i))
                db.execute('INSERT INTO signal_decisions(time,symbol,payload) VALUES(?,?,?)',(i,'JCTUSDT',json.dumps(payload)))
        data=self.client.get('/api/live/signal-alerts?watch_ids=1,2').json()
        self.assertEqual([row['id'] for row in data['updates']],[2,1])
        self.assertFalse(any(row['id']==1 for row in data['items']))
        self.assertEqual(self.client.get('/api/live/signal-alerts?watch_ids=bad').status_code,422)

    def test_analysis_source_filter_applies_to_totals_and_time_tables(self):
        from thoth.app import live
        for identity,source,pnl in [('one','sr:short_support_minor',-1),('two','rsi:ml_long_up',2)]:
            live._record_trade(identity,dict(symbol='ETHUSDT',pnl=pnl,opened_at=1792846800,closed_at=1792850400,entry_sources=[source]))
        response=self.client.get('/api/live/analysis',params={'source':'sr:short_support_minor'})
        self.assertEqual(response.status_code,200)
        data=response.json()
        self.assertEqual(data['totals']['trades'],1)
        self.assertEqual(data['totals']['realized_pnl'],-1)
        self.assertEqual(data['timing']['included_trades'],1)
        self.assertEqual(len(data['by_source_timing']),1)
        self.assertEqual(len(data['source_options']),2)

    def test_volume_delta_chart_does_not_fabricate_higher_timeframe_history(self):
        from thoth.app import live
        from thoth.models import TestnetSettings
        live.configure(TestnetSettings(strategy='volume_delta_intrabar',timeframe='5'))
        start=300*10000
        rows=[dict(time=start-(59-i)*300,open=100,high=111,low=99,close=100 if i<59 else 110,volume=10) for i in range(60)]
        lower=[dict(time=start,open=100,high=102,low=99,close=101,volume=10)]
        with patch('thoth.app.candles',return_value=rows),patch('thoth.app.chart_history',return_value=lower),patch('time.time',return_value=start+20):
            response=self.client.get('/api/chart/BTCUSDT?interval=5')
        self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        self.assertTrue(all(row['signal'] is None for row in data['analysis'][:-1]))
        self.assertEqual(data['analysis'][-1]['signal'],'Long')
        self.assertIn('no SMA exit',data['indicator_status'])
        with patch('thoth.app.candles',return_value=rows),patch('thoth.app.chart_history',side_effect=ValueError),patch('time.time',return_value=start+20):
            data=self.client.get('/api/chart/BTCUSDT?interval=5').json()
        self.assertTrue(all(row['signal'] is None for row in data['analysis']))
        self.assertIn('no signal fabricated',data['indicator_status'])

    def test_volume_delta_overlay_independent_of_saved_trading_strategy(self):
        start=300*10000
        rows=[dict(time=start-(59-i)*300,open=100,high=111,low=99,close=100 if i<59 else 110,volume=10) for i in range(60)]
        lower=[dict(time=start,open=100,high=102,low=99,close=101,volume=10)]
        with patch('thoth.app.candles',return_value=rows),patch('thoth.app.chart_history',return_value=lower) as fetch,patch('time.time',return_value=start+20):
            without=self.client.get('/api/chart/BTCUSDT?interval=5').json()
            self.assertEqual(without['volume_delta_analysis'],[]);fetch.assert_not_called()
            data=self.client.get('/api/chart/BTCUSDT?interval=5&include_volume_delta=true').json()
        self.assertEqual(data['chart_signal_strategy'],'sr_breakout')
        self.assertEqual(data['volume_delta_analysis'][-1]['signal'],'Long')
        self.assertTrue(all(row['signal'] is None for row in data['volume_delta_analysis'][:-1]))
        self.assertIn('closed reference bars covered',data['volume_delta_status'])
        from thoth.app import live
        self.assertEqual(live.snapshot()['config']['strategy'],'sr_breakout')

    def test_chart_contract_and_outage(self):
        rows = [{'time': i*60, 'open': 100, 'high': 101, 'low': 99, 'close': 100, 'volume': 5} for i in range(201)]
        with patch('thoth.app.candles', return_value=rows):
            data = self.client.get('/api/chart/BTCUSDT').json()
            self.assertEqual(len(data['candles']), 201)
            self.assertEqual(len(data['sma']), 2)
            self.assertEqual(data['sma'][0]['value'], 100)
            self.assertIn('pending', data['indicator_status'])
        with patch('thoth.app.candles', side_effect=TimeoutError):
            self.assertEqual(self.client.get('/api/chart/BTCUSDT').status_code, 502)

    def test_stale_saved_history_does_not_blank_coin_charts_or_reset_checkpoints(self):
        import sqlite3
        from types import SimpleNamespace
        from thoth.runner import Runner
        runner=Runner(SimpleNamespace(path=str(Path(self.tmp.name)/'feed.sqlite')))
        old=[dict(time=i*60,open=100,high=101,low=99,close=100,volume=5) for i in range(201)]
        fresh=[{**row,'time':row['time']+100000*60} for row in old]
        from thoth.models import Settings
        for symbol in ('AVAXUSDT','SEIUSDT'):
            runner.history(symbol,'1',old)
            runner.analysis(symbol,Settings(timeframe='1'),old,old[-1]['time']+60)
        with sqlite3.connect(runner.history_path) as db:
            before=db.execute('SELECT * FROM checkpoints ORDER BY symbol').fetchall()
        with patch('thoth.app.live_feed',runner),patch('thoth.app.candles',return_value=fresh):
            for symbol in ('AVAXUSDT','SEIUSDT'):
                response=self.client.get('/api/chart/'+symbol+'?include_rsi=true')
                self.assertEqual(response.status_code,200,response.text)
                result=response.json()
                self.assertEqual(result['candles'],fresh)
                self.assertEqual(len(result['analysis']),len(fresh))
                self.assertEqual(len(result['rsi_analysis']),len(fresh))
                self.assertIn('Trading history recovery is separate',result['history_notice'])
        with sqlite3.connect(runner.history_path) as db:
            self.assertEqual(db.execute('SELECT * FROM checkpoints ORDER BY symbol').fetchall(),before)
        # Execution continuity remains strict; display fallback cannot invent bars.
        with self.assertRaisesRegex(ValueError,'backfill required'):
            runner.history('AVAXUSDT','1',fresh)
        broken=[fresh[0],fresh[2]]
        with patch('thoth.app.live_feed',runner),patch('thoth.app.candles',return_value=broken):
            self.assertEqual(self.client.get('/api/chart/AVAXUSDT').status_code,502)

    def test_public_quote_contract_and_redacted_failure(self):
        with patch('thoth.app.quote',return_value={'symbol':'ETHUSDT','environment':'live','price':2430.12,'observed_at':1792300001.}) as request:
            result=self.client.get('/api/quote/ETHUSDT?environment=live')
            self.assertEqual(result.status_code,200)
            self.assertEqual(result.json()['price'],2430.12)
            request.assert_called_once_with('ETHUSDT','live')
        self.assertEqual(self.client.get('/api/quote/ETHUSDT?environment=wrong').status_code,422)
        with patch('thoth.app.quote',side_effect=RuntimeError('private upstream body')):
            result=self.client.get('/api/quote/ETHUSDT')
            self.assertEqual(result.status_code,502)
            self.assertNotIn('private upstream',result.text)

    def test_extended_chart_replay_does_not_touch_execution_history(self):
        from unittest.mock import Mock
        rows=[dict(time=i*60,open=100,high=101,low=99,close=100,volume=5) for i in range(2000)]
        worker=Mock()
        with patch('thoth.app.chart_history',return_value=rows) as fetch,patch('thoth.app.live_feed',worker):
            result=self.client.get('/api/chart/ETHUSDT?lookback=2000')
            self.assertEqual(result.status_code,200)
            self.assertEqual(len(result.json()['candles']),2000)
            self.assertTrue(result.json()['historical_replay'])
            fetch.assert_called_once_with('ETHUSDT','1',2000,'live')
            worker.history.assert_not_called();worker.analysis.assert_not_called()
        self.assertEqual(self.client.get('/api/chart/ETHUSDT?lookback=5001').status_code,422)

    def test_lifespan_runs_only_live_worker_and_preserves_historical_files(self):
        import thoth.app as module
        from thoth.models import TestnetSettings
        directory=Path(self.tmp.name)
        historical={directory/'paper.sqlite':b'old simulation archive',directory/'testnet.sqlite':b'old exchange archive'}
        for path,data in historical.items():path.write_bytes(data)
        module.live.configure(TestnetSettings(symbols=['HBARUSDT'],position_value=45,dedicated_account=True))
        with TestClient(app) as client:
            result=client.get('/api/live').json()
            self.assertEqual(result['config']['symbols'],['HBARUSDT'])
            self.assertEqual(result['config']['position_value'],45)
            self.assertFalse(result['entries'])
            self.assertIs(module.live_feed.engine.supervisor,module.live)
            self.assertEqual(module.live_feed.history_path,str(directory/'live.candles.sqlite'))
            self.assertFalse(hasattr(module,'testnet'))
            self.assertFalse(hasattr(module,'engine'))
        self.assertFalse(module.live_feed.thread.is_alive())
        self.assertFalse(module.live.thread.is_alive())
        for path,data in historical.items():self.assertEqual(path.read_bytes(),data)
        self.assertFalse((directory/'paper.candles.sqlite').exists())
        self.assertFalse((directory/'testnet.candles.sqlite').exists())

    def test_history_api_paginates_filters_and_has_no_trading_side_effect(self):
        import thoth.app as module
        for i in range(205):
            module.live._record_trade(str(i),dict(symbol='ETHUSDT' if i%2 else 'BTCUSDT',closed_at=i,pnl=i/10,reason='Fixture'))
        result=self.client.get('/api/live/history?symbol=ETHUSDT&limit=2&offset=1')
        self.assertEqual(result.status_code,200)
        data=result.json()
        self.assertEqual(data['total'],102)
        self.assertEqual(len(data['items']),2)
        self.assertGreater(data['items'][0]['closed_at'],data['items'][1]['closed_at'])
        self.assertIsNone(module.live.client)
        self.assertEqual(self.client.get('/api/live/history?limit=101').status_code,422)
        self.assertEqual(self.client.get('/api/live/history?offset=-1').status_code,422)

    def test_analysis_uses_all_history_and_filters_without_exchange_requests(self):
        import thoth.app as module
        for i in range(205):
            module.live._record_trade(str(i),dict(symbol='ETHUSDT',strategy='sr_breakout' if i%2 else 'sma_cross',closed_at=i,pnl=1 if i%2 else -1))
        module.live._record_trade('other',dict(symbol='BTCUSDT',strategy='sr_breakout',closed_at=300,pnl=5))
        data=self.client.get('/api/live/analysis?symbol=ETHUSDT&strategy=sr_breakout').json()
        self.assertEqual(data['totals']['trades'],102)
        self.assertEqual(data['totals']['realized_pnl'],102)
        self.assertIsNone(module.live.client)
        self.assertEqual(self.client.get('/api/live/analysis').json()['totals']['trades'],206)
        self.assertEqual(self.client.get('/api/live/analysis?strategy=bad').status_code,422)
        self.assertEqual(self.client.get('/api/live/analysis?symbol=bad').status_code,422)

    def test_watchlist(self):
        entries = self.client.get('/api/watchlist').json()
        self.assertEqual(len(entries), 501)
        self.assertEqual(sum(item['selectable'] for item in entries), 491)


class LiveApiTests(unittest.TestCase):
    def setUp(self):
        from thoth.production import ProductionSupervisor
        self.temp=tempfile.TemporaryDirectory()
        self.patch=patch('thoth.app.live',ProductionSupervisor(Path(self.temp.name)/'live.sqlite'))
        self.patch.start();self.client=TestClient(app)

    def tearDown(self):
        self.client.close();self.patch.stop();self.temp.cleanup()

    def test_exchange_activation_disabled_without_server_flag(self):
        self.assertFalse(self.client.get('/api/live').json()['enabled_on_server'])
        response=self.client.post('/api/live/activate',json={'confirmation':'ENABLE LIVE ORDERS'})
        self.assertEqual(response.status_code,409)
        self.assertIn('disabled',response.json()['detail'])
        self.assertFalse(self.client.get('/api/live').json()['entries'])

    def test_isolated_default_and_private_internal_fields(self):
        response=self.client.get('/api/live').json()
        self.assertEqual(response['config']['margin_mode'],'isolated')
        self.assertNotIn('account_binding',response)
        self.assertNotIn('seen_closures',response['risk'])
        self.assertTrue(response['live_supported'])
