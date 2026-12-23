"""Independent entry switches never disable source-owned risk management."""
import unittest
from copy import deepcopy
from thoth.models import Settings,TestnetSettings
from thoth.combined_ob_sma import STRATEGY,HYBRID,select,validate
from thoth.verification import strategy_fingerprint
from test_combined_ob_sma import Rules as BaseRules,Execution as BaseExecution,packet,sma
from test_entry_profiles import sma_packet,NOW
from thoth.entry_profiles import SMA30,sma_observation,parameters

class Rules(BaseRules):
    def test_components_default_and_validation(self):
        for strategy in (STRATEGY,HYBRID):
            c=Settings(strategy=strategy,symbols=['ETHUSDT'])
            self.assertTrue(c.combined_ob_entries_enabled);self.assertFalse(c.combined_sma_entries_enabled)
            with self.assertRaises(ValueError):Settings(**{**c.model_dump(),'combined_ob_entries_enabled':False,'combined_sma_entries_enabled':False})
    def test_disabled_opponent_does_not_conflict_and_final_proof_rejects(self):
        c=Settings(strategy=STRATEGY,symbols=['ETHUSDT'],combined_sma_entries_enabled=False)
        p=packet(self.now,cross='Short')
        self.assertEqual(select('ETHUSDT',p,None,self.now,c)['entry_context']['combined']['component'],'OB')
        with self.assertRaisesRegex(ValueError,'disabled'):validate('ETHUSDT','Long',sma(self.now),self.now,cfg=c)
        validate('ETHUSDT','Long',sma(self.now),self.now,exit=True,cfg=c)
        self.assertNotEqual(strategy_fingerprint(c),strategy_fingerprint(Settings(strategy=STRATEGY,symbols=['ETHUSDT'],combined_sma_entries_enabled=True)))
        c=Settings(**{**c.model_dump(),'combined_ob_entries_enabled':False,'combined_sma_entries_enabled':True})
        self.assertEqual(select('ETHUSDT',p,None,self.now,c)['entry_context']['combined']['component'],'SMA')
    def test_optional_trend_filter_recomputed_by_backend(self):
        from thoth.entry_profiles import validate as check
        c=Settings(strategy=SMA30,symbols=['ETHUSDT'],entry_profile={'trend_filter_enabled':False})
        p=sma_packet(c,aligned=False)
        self.assertEqual(p['entry_side'],'Long');check(c,'ETHUSDT','Long',p['entry_context'],NOW)
        c=Settings(**{**c.model_dump(),'entry_profile':{**parameters(c),'trend_filter_enabled':True}})
        p=sma_packet(c,aligned=False)
        self.assertIsNone(p['entry_side'])
        with self.assertRaises(ValueError):check(c,'ETHUSDT','Long',p['entry_context'],NOW)

class Execution(BaseExecution):
    def test_disable_sma_keeps_position_stop_and_original_exit_after_restart(self):
        link=self.enter('SMA');self.live.pause();before=deepcopy(self.live.state['owned']['ETHUSDT']);active=deepcopy(self.exchange.active)
        self.live.configure(TestnetSettings(**{**self.live.state['config'],'combined_sma_entries_enabled':False}))
        self.assertEqual(self.exchange.active,active)
        self.assertEqual(self.live.state['owned']['ETHUSDT'],before)
        self.live=self.create();self.live.activate(self.live.confirmation)
        self.send({'ETHUSDT':packet(self.now[0],ob=None)})
        self.now[0]+=1800
        self.send({'ETHUSDT':packet(self.now[0],ob=None,cross='Short')})
        self.assertEqual(sum(bool(o.get('reduceOnly')) for o in self.exchange.orders.values()),1)
        self.assertEqual(self.live.state['config']['combined_sma_entries_enabled'],False)
    def test_disabled_sma_never_opens_then_can_be_reenabled(self):
        self.live.pause();self.live.configure(TestnetSettings(**{**self.live.state['config'],'combined_sma_entries_enabled':False}));self.live.activate(self.live.confirmation)
        self.send({'ETHUSDT':packet(self.now[0],ob=None)})
        self.now[0]+=1800
        self.send({'ETHUSDT':packet(self.now[0],ob=None,cross='Long')})
        self.assertFalse(self.exchange.orders)
        self.live.pause();self.live.configure(TestnetSettings(**{**self.live.state['config'],'combined_sma_entries_enabled':True}));self.live.activate(self.live.confirmation)
        self.send({'ETHUSDT':packet(self.now[0],ob=None)})
        self.now[0]+=1800
        self.send({'ETHUSDT':packet(self.now[0],ob=None,cross='Long')})
        self.assertEqual(len(self.exchange.orders),1)

class FeedHealth(BaseExecution):
    def test_disabled_sma_feed_failure_does_not_block_ob_scan(self):
        import json
        from pathlib import Path
        from unittest.mock import patch
        from thoth.testnet_feed import FeedAdapter
        from thoth.runner import Runner
        data=json.loads((Path(__file__).parent/'fixtures/crypto_ob_all50_1h.json').read_text())
        hourly=data['rows'];self.now[0]=hourly[-1]['time']+3600+5
        self.live.pause();self.live.configure(TestnetSettings(**{**self.live.state['config'],'symbols':['SOLUSDT'],'combined_sma_entries_enabled':False}))
        feed=FeedAdapter(self.live)
        def fetch(symbol,interval,**kw):
            if interval=='30':raise ValueError('Disabled SMA feed unavailable')
            return hourly
        with patch.object(self.exchange,'candles',side_effect=fetch),patch('thoth.runner.time.time',side_effect=lambda:self.now[0]):
            runner=Runner(feed,fetch=feed.fetch);runner.cycle(paced=False)
        self.assertEqual(runner.health['status'],'ok',runner.health)

class ObOnlyDefaults(unittest.TestCase):
    def test_scheduled_ob_presets_cannot_add_sma_without_explicit_legacy_config(self):
        from thoth.crypto_ob_strength import apply_exit_preset
        from test_entry_profiles import NOW
        for strategy in (STRATEGY,HYBRID):
            c=apply_exit_preset(Settings(strategy=strategy,symbols=['ETHUSDT']))
            self.assertTrue(c.combined_ob_entries_enabled)
            self.assertFalse(c.combined_sma_entries_enabled)
            ctx=sma(NOW);ctx['combined']['strategy']=strategy
            with self.assertRaisesRegex(ValueError,'disabled'):validate('ETHUSDT','Long',ctx,NOW,strategy=strategy,cfg=c)
            validate('ETHUSDT','Long',ctx,NOW,strategy=strategy,cfg=c,exit=True)
