import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch,Mock

ROOT=Path(__file__).resolve().parents[1]
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
s=load('practice_setup',ROOT/'setup_and_run.py')
r=load('practice_runtime',ROOT/'scripts/run_integrated.py')
class InstallerTests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
 def test_mac_default(self):self.assertEqual(s.default_state('Darwin',self.root,{}),self.root/'Library/Application Support/OperationsNerd Practice')
 def test_linux_default(self):self.assertEqual(s.default_state('Linux',self.root,{}),self.root/'.local/share/operationsnerd-practice')
 def test_linux_xdg(self):self.assertEqual(s.default_state('Linux',self.root,{'XDG_DATA_HOME':str(self.root/'custom')}),self.root/'custom/operationsnerd-practice')
 def test_windows_explicitly_refused(self):
  with self.assertRaises(s.SetupError):s.default_state('Windows',self.root,{})
 def test_source_present(self):s.require_source(ROOT)
 def test_incomplete_source_refused(self):
  with self.assertRaises(s.SetupError):s.require_source(self.root)
 def test_hash_covers_dev_requirements(self):
  (self.root/'requirements.txt').write_text('one');(self.root/'requirements-dev.txt').write_text('two');a=s.requirement_hash(self.root);(self.root/'requirements-dev.txt').write_text('three');self.assertNotEqual(a,s.requirement_hash(self.root))
 def test_new_state_marked(self):
  state=s.prepare_state(self.root/'new');self.assertTrue((state/s.MARKER).is_file());self.assertTrue((state/'data').is_dir())
 def test_unrelated_files_preserved(self):
  saved=self.root/'keep.txt';saved.write_text('keep')
  with self.assertRaises(s.SetupError):s.prepare_state(self.root)
  self.assertEqual(saved.read_text(),'keep')
 def test_existing_state_preserves_data(self):
  state=s.prepare_state(self.root/'new');saved=state/'data'/'record';saved.write_text('keep');s.prepare_state(state);self.assertEqual(saved.read_text(),'keep')
 def test_file_not_directory(self):
  p=self.root/'file';p.write_text('keep')
  with self.assertRaises(s.SetupError):s.prepare_state(p)
 def test_state_symlink_refused(self):
  p=self.root/'link';p.symlink_to(self.root,target_is_directory=True)
  with self.assertRaises(s.SetupError):s.prepare_state(p)
 def test_lock_held_once(self):
  state=s.prepare_state(self.root/'new')
  with s.state_lock(state):
   with self.assertRaises(s.SetupError):
    with s.state_lock(state):pass
  with s.state_lock(state):pass
 def test_parent_provider_credentials_removed(self):
  with patch.dict(os.environ,{'OPENAI_API_KEY':'fake-fixture','OPERATIONS_DATABASE_URL':'fixture-url','PYTHONPATH':'fixture-code','HOME':str(self.root)},clear=True):
   env=s.safe_environment();self.assertEqual(env,{'HOME':str(self.root)})
 def test_child_practice_only(self):
  with patch.dict(os.environ,{'APP_ENV':'production','LLM_PROVIDER':'gemini'},clear=True):env=s.child_environment(self.root,'one')
  self.assertEqual(env['LLM_PROVIDER'],'stub');self.assertEqual(env['OPERATIONS_ISOLATED_DEMO'],'1');self.assertEqual(env['OPERATIONS_STARTUP_INSTANCE'],'one');self.assertNotIn('OPERATIONS_DATABASE_URL',env)
 def test_busy_port_skipped(self):
  with socket.socket() as busy:
   busy.bind(('127.0.0.1',0));p=busy.getsockname()[1];self.assertNotEqual(s.choose_port(p),p)
 def test_invalid_port_refused(self):
  with self.assertRaises(s.SetupError):s.choose_port(1)
 def test_all_busy_refused(self):
  with socket.socket() as busy:
   busy.bind(('127.0.0.1',0))
   with self.assertRaises(s.SetupError):s.choose_port(busy.getsockname()[1],tries=1)
 def test_first_install_stamped_after_success(self):
  state=s.prepare_state(self.root/'new')
  def fake_run(args,*rest):
   if args[1]=='venv':
    p=s.python_path(state/'python');p.parent.mkdir(parents=True);p.touch()
  with patch.object(s,'run_step',side_effect=fake_run) as run:s.ensure_environment(state,'/fixture/uv')
  self.assertEqual(run.call_count,2);self.assertEqual((state/'requirements.sha256').read_text(),s.requirement_hash())
 def test_failed_install_not_stamped(self):
  state=s.prepare_state(self.root/'new')
  def fake_run(args,*rest):
   if args[1]=='venv':
    p=s.python_path(state/'python');p.parent.mkdir(parents=True);p.touch()
   else:raise s.SetupError('fixture')
  with patch.object(s,'run_step',side_effect=fake_run):
   with self.assertRaises(s.SetupError):s.ensure_environment(state,'/fixture/uv')
  self.assertFalse((state/'requirements.sha256').exists())
 def test_incomplete_environment_not_deleted(self):
  state=s.prepare_state(self.root/'new');(state/'python').mkdir();keep=state/'python'/'keep';keep.write_text('keep')
  with self.assertRaises(s.SetupError):s.ensure_environment(state,'/fixture/uv')
  self.assertEqual(keep.read_text(),'keep')
 def test_repeated_install_skips_requirements(self):
  state=s.prepare_state(self.root/'new');p=s.python_path(state/'python');p.parent.mkdir(parents=True);p.touch();(state/'requirements.sha256').write_text(s.requirement_hash())
  with patch.object(s.subprocess,'run'),patch.object(s,'run_step') as step:s.ensure_environment(state,'/fixture/uv')
  step.assert_not_called()
 def test_broken_python_not_removed(self):
  state=s.prepare_state(self.root/'new');p=s.python_path(state/'python');p.parent.mkdir(parents=True);p.touch()
  with patch.object(s.subprocess,'run',side_effect=OSError('fixture')):
   with self.assertRaises(s.SetupError):s.ensure_environment(state,'/fixture/uv')
  self.assertTrue(p.exists())
 def test_readiness_checks_own_instance(self):
  process=Mock();process.poll.return_value=None
  wrong=io.StringIO(json.dumps({'service':'OperationsNerd','mode':'practice','instance':'wrong'}));right=io.StringIO(json.dumps({'service':'OperationsNerd','mode':'practice','instance':'right'}))
  with patch.object(s,'urlopen',side_effect=[wrong,right]) as get,patch.object(s.time,'sleep'):s.readiness('http://127.0.0.1:1','right',process,seconds=1)
  self.assertEqual(get.call_count,2)
 def test_dead_child_never_ready(self):
  process=Mock();process.poll.return_value=1
  with self.assertRaises(s.SetupError):s.readiness('http://127.0.0.1:1','one',process)
 def test_shutdown_signals_before_force(self):
  process=Mock();process.poll.return_value=None;s.stop_process(process);process.send_signal.assert_called_once();process.terminate.assert_not_called()
 def test_isolated_runtime_clears_foreign_config(self):
  env={'OPENAI_API_KEY':'fake','AWS_ACCESS_KEY_ID':'fake','OPERATIONS_DATABASE_URL':'fixture','SESSION_SECRET':'fake','APP_ENV':'production','OPERATIONS_STARTUP_INSTANCE':'same'}
  with patch.dict(os.environ,env,clear=True):
   r.isolate_demo_environment();self.assertNotIn('OPENAI_API_KEY',os.environ);self.assertNotIn('AWS_ACCESS_KEY_ID',os.environ);self.assertNotIn('OPERATIONS_DATABASE_URL',os.environ);self.assertNotIn('SESSION_SECRET',os.environ);self.assertEqual(os.environ['LLM_PROVIDER'],'stub');self.assertEqual(os.environ['OPERATIONS_STARTUP_INSTANCE'],'same')
 def test_shell_syntax(self):subprocess.run(['sh','-n',str(ROOT/'start.sh')],check=True)
 def test_run_step_uses_argument_list_not_shell(self):
  result=Mock(returncode=0)
  with patch.object(s.subprocess,'run',return_value=result) as run:s.run_step(['/fake/uv','path with spaces'],self.root/'log','fixture')
  self.assertEqual(run.call_args.args[0],['/fake/uv','path with spaces']);self.assertNotIn('shell',run.call_args.kwargs)
 def test_time_wait_keeps_browser_origin(self):
  with socket.socket() as server:
   server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);server.bind(('127.0.0.1',0));port=server.getsockname()[1];server.listen()
   with socket.create_connection(('127.0.0.1',port)) as client:
    conn,_=server.accept();conn.close()
  self.assertEqual(s.choose_port(port),port)
 def test_reusable_active_listener_still_busy(self):
  with socket.socket() as server:
   server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);server.bind(('127.0.0.1',0));port=server.getsockname()[1];server.listen()
   self.assertNotEqual(s.choose_port(port),port)
 def test_silent_uv_failure_not_stamped(self):
  state=s.prepare_state(self.root/'new')
  with patch.object(s,'run_step'):
   with self.assertRaises(s.SetupError):s.ensure_environment(state,'/fixture/uv')
  self.assertFalse((state/'requirements.sha256').exists())
 def test_app_owns_separate_signal_session(self):
  state=s.prepare_state(self.root/'new');process=Mock();process.pid=123;process.poll.return_value=None
  with patch.object(s,'choose_port',return_value=8878),patch.object(s,'readiness'),patch.object(s,'stop_process'),patch.object(s.subprocess,'Popen',return_value=process) as launch:
   s.launch(state,Path('/fixture/python'),8878,no_browser=True,verify_and_stop=True)
  self.assertTrue(launch.call_args.kwargs['start_new_session'])
 def test_runtime_main_has_isolation_guard(self):
  text=(ROOT/'operations_nerd/main.py').read_text();self.assertIn("if os.environ.get('OPERATIONS_ISOLATED_DEMO') != '1':",text);self.assertIn("@app.get('/api/setup/ready')",text)

 def test_state_folder_made_private(self):
  folder=self.root/'new';folder.mkdir();folder.chmod(0o755);state=s.prepare_state(folder);self.assertEqual(state.stat().st_mode&0o777,0o700)
 def test_nonexecutable_helper_refused(self):
  helper=self.root/'helper';helper.touch();helper.chmod(0o600)
  with self.assertRaises(s.SetupError):s.main(['--uv',str(helper),'--state',str(self.root/'new')])
  self.assertFalse((self.root/'new').exists())
 def shell_fixture(self,tools=()):
  folder=self.root/'fixture bin';folder.mkdir();home=self.root/'empty home';home.mkdir();tmp=self.root/'temp downloads';tmp.mkdir()
  for command in ('dirname','uname')+tools:(folder/command).symlink_to('/usr/bin/'+command)
  environment={'PATH':str(folder),'HOME':str(home),'TMPDIR':str(tmp),'NO_COLOR':'1'}
  return folder,environment,tmp
 def test_shell_download_error_is_stop_and_cleans_file(self):
  folder,env,tmp=self.shell_fixture(('mktemp','rm'));curl=folder/'curl';curl.write_text('#!/bin/sh\nexit 22\n');curl.chmod(0o700)
  result=subprocess.run(['/bin/sh',str(ROOT/'start.sh')],env=env,text=True,capture_output=True)
  self.assertEqual(result.returncode,1);self.assertIn('STOP: Could not download',result.stderr);self.assertEqual(list(tmp.iterdir()),[])
 def test_shell_missing_downloader_stops_safely(self):
  folder,env,tmp=self.shell_fixture(('mktemp','rm'))
  result=subprocess.run(['/bin/sh',str(ROOT/'start.sh')],env=env,text=True,capture_output=True)
  self.assertEqual(result.returncode,1);self.assertIn('STOP: A download tool',result.stderr);self.assertEqual(list(tmp.iterdir()),[])
 def test_shell_existing_helper_receives_arguments_as_separate_values(self):
  folder,env,tmp=self.shell_fixture();helper=folder/'uv';helper.write_text('#!/bin/sh\nprintf \'ARG:%s\\n\' "$@"\n');helper.chmod(0o700)
  result=subprocess.run(['/bin/sh',str(ROOT/'start.sh'),'--state','folder with spaces','--no-browser'],env=env,text=True,capture_output=True)
  self.assertEqual(result.returncode,0);self.assertIn('ARG:folder with spaces\n',result.stdout);self.assertIn('ARG:--no-browser\n',result.stdout);self.assertNotIn('STEP 1',result.stdout)
 def test_shell_unsupported_platform_stops_explicitly(self):
  folder,env,tmp=self.shell_fixture();(folder/'uname').unlink();(folder/'uname').write_text('#!/bin/sh\nprintf Windows_NT\n');(folder/'uname').chmod(0o700)
  result=subprocess.run(['/bin/sh',str(ROOT/'start.sh')],env=env,text=True,capture_output=True)
  self.assertEqual(result.returncode,2);self.assertIn('Windows is not yet tested',result.stderr)

 def test_command_entrypoint_shell_syntax(self):subprocess.run(['/bin/sh','-n',str(ROOT/'Start OperationsNerd.command')],check=True)
 def test_command_entrypoint_preserves_space_paths_and_arguments(self):
  import shutil
  folder=self.root/'review app with spaces';folder.mkdir();shutil.copyfile(ROOT/'Start OperationsNerd.command',folder/'Start OperationsNerd.command');(folder/'start.sh').write_text('#!/bin/sh\nprintf \'ARG:%s\\n\' "$@"\n')
  result=subprocess.run(['/bin/sh',str(folder/'Start OperationsNerd.command'),'--state','data with spaces'],cwd='/',text=True,capture_output=True)
  self.assertEqual(result.returncode,0);self.assertEqual(result.stdout,'ARG:--state\nARG:data with spaces\n')

if __name__=='__main__':unittest.main(verbosity=2)
