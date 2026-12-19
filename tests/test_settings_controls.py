"""Simulation UI conveniences must not relax the native account prerequisite."""
import unittest
from tests import test_testnet as fixtures
from thoth.models import TestnetSettings

class NativeAccountAcknowledgment(unittest.TestCase):
    setUp=fixtures.TestnetIntegration.setUp
    create=fixtures.TestnetIntegration.create
    tearDown=fixtures.TestnetIntegration.tearDown

    def test_native_account_acknowledgment_is_still_required(self):
        self.service.configure(TestnetSettings(dedicated_account=False))
        self.assertFalse(self.service.snapshot()['config']['dedicated_account'])
        with self.assertRaisesRegex(ValueError,'dedicated USDT-only'):
            self.service.activate('ENABLE TESTNET ORDERS')
        self.assertFalse(self.service.snapshot()['entries'])
        self.assertFalse(self.exchange.orders)
