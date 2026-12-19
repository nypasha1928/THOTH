import _environment
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from thoth import app as native, auth


class DailyAllowanceApiTests(unittest.TestCase):
    def test_reset_requires_session_and_rejects_cross_origin(self):
        with patch.object(auth,'PASSWORD','daily-reset-fixture-password'):
            client=TestClient(native.app)
            for path in ('preview','reset'):
                self.assertEqual(client.post('/api/live/daily-allowance/'+path,json={}).status_code,401)
            self.assertEqual(client.post('/api/login',json={'password':'daily-reset-fixture-password'}).status_code,200)
            for path in ('preview','reset'):
                self.assertEqual(client.post('/api/live/daily-allowance/'+path,json={},headers={'Origin':'https://evil.example'}).status_code,403)
            with patch('thoth.daily_allowance.preview',return_value={'flat_required':True}) as check:
                result=client.post('/api/live/daily-allowance/preview',json={})
                self.assertEqual(result.status_code,200)
                check.assert_called_once_with(native.live)
            self.assertEqual(client.post('/api/live/daily-allowance/reset',json={'token':'short'}).status_code,422)
            with patch('thoth.daily_allowance.reset',side_effect=ValueError('Close all positions')):
                self.assertEqual(client.post('/api/live/daily-allowance/reset',json={'token':'a'*32}).status_code,409)
