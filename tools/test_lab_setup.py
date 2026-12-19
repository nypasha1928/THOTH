"""Run as root only inside a disposable, network-disabled test container."""
import os,stat,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import prepare_lab as setup

@unittest.skipUnless(os.geteuid()==0,'Needs throwaway container root to verify real file ownership')
class SetupTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
  self.repo=self.root/'repo';self.repo.mkdir()
  self.secret=self.root/'secret'
  self.patches=[patch.object(setup,'ROOT',self.repo),patch.object(setup,'SECRET_DIRECTORY',self.secret),patch.object(setup.subprocess,'check_output',return_value='abc123abc123\n')]
  for p in self.patches:p.start()
 def tearDown(self):
  for p in reversed(self.patches):p.stop()
  self.temp.cleanup()
 def prepare(self):
  with patch.object(setup.getpass,'getpass',side_effect=['review-only-test-password','review-only-test-password']):setup.prepare('lab.example.test')
 def test_secret_permissions_and_repeat_preserves_password(self):
  self.prepare();secret=self.secret/'password';env=self.repo/'.lab.env'
  self.assertEqual(secret.stat().st_uid,10001);self.assertEqual(stat.S_IMODE(secret.stat().st_mode),0o400)
  self.assertEqual(stat.S_IMODE(self.secret.stat().st_mode),0o700)
  self.assertEqual(stat.S_IMODE(env.stat().st_mode),0o600)
  self.assertNotIn('review-only-test-password',env.read_text())
  before=secret.read_bytes()
  with patch.object(setup.getpass,'getpass',side_effect=AssertionError('Must not replace existing secret')):setup.prepare('lab.example.test')
  self.assertEqual(secret.read_bytes(),before)
 def test_changed_configuration_left_unchanged(self):
  self.prepare();before=(self.repo/'.lab.env').read_bytes()
  with self.assertRaises(ValueError):setup.prepare('other.example.test')
  self.assertEqual((self.repo/'.lab.env').read_bytes(),before)
 def test_symlink_secret_is_rejected(self):
  self.secret.mkdir();target=self.root/'sentinel';target.write_text('leave-me')
  (self.secret/'password').symlink_to(target)
  with self.assertRaises(ValueError):setup.prepare('lab.example.test')
  self.assertEqual(target.read_text(),'leave-me')
 def test_original_checkout_rejected(self):
  with patch.object(setup,'ROOT',Path('/opt/thoth')):
   with self.assertRaises(ValueError):setup.prepare('lab.example.test')
  self.assertFalse(self.secret.exists())

if __name__=='__main__':unittest.main(verbosity=2)
