import importlib.util
from pathlib import Path
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('safe_starter',ROOT/'setup_and_run.py')
s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)
class StatePathSafety(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.root=Path(self.tmp.name);self.state=s.prepare_state(self.root/'state')
  self.target=self.root/'outside';self.target.mkdir();(self.target/'keep').write_text('untouched')
 def assert_refused(self):
  with self.assertRaises(s.SetupError):s.prepare_state(self.state)
  self.assertEqual((self.target/'keep').read_text(),'untouched')
  self.assertEqual(sorted(p.name for p in self.target.iterdir()),['keep'])
def symlink_case(name):
 def test(self):
  p=self.state/name
  if p.is_dir():p.rmdir()
  elif p.exists():p.unlink()
  p.symlink_to(self.target if name in ('data','python') else self.target/'keep',target_is_directory=name in ('data','python'))
  self.assert_refused()
 return test
for n,name in enumerate((s.MARKER,'data','python','starter.lock','setup.log','app.log','requirements.sha256','requirements.sha256.tmp','last-run.json','last-run.json.tmp')):
 setattr(StatePathSafety,'test_symlink_'+str(n)+'_'+name.replace('.','_'),symlink_case(name))
class StateTypeSafety(unittest.TestCase):
 setUp=StatePathSafety.setUp
 assert_refused=StatePathSafety.assert_refused
 def test_data_file(self):
  (self.state/'data').rmdir();(self.state/'data').touch();self.assert_refused()
 def test_marker_directory(self):
  (self.state/s.MARKER).unlink();(self.state/s.MARKER).mkdir();self.assert_refused()
 def test_dangling_data_link(self):
  (self.state/'data').rmdir();(self.state/'data').symlink_to(self.root/'missing',target_is_directory=True);self.assert_refused()
 def test_hardlinked_log(self):
  import os
  os.link(self.target/'keep',self.state/'app.log');self.assert_refused()
if __name__=='__main__':unittest.main(verbosity=2)
