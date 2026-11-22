#!/usr/bin/env python3
"""Private local-practice installer. macOS/Linux; no paid provider or external DB."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen
import webbrowser

ROOT = Path(__file__).resolve().parent
MARKER = '.operationsnerd-practice-state'
SAFE_ENV = {'HOME','USER','LOGNAME','PATH','TMPDIR','TEMP','TMP','LANG','LC_ALL','LC_CTYPE','SYSTEMROOT','WINDIR','SSL_CERT_FILE','SSL_CERT_DIR','CURL_CA_BUNDLE','REQUESTS_CA_BUNDLE','DISPLAY','WAYLAND_DISPLAY','XDG_RUNTIME_DIR','DBUS_SESSION_BUS_ADDRESS'}
class SetupError(RuntimeError): pass

def say(message: str, *, error: bool = False):
    color = '\033[31m' if error else '\033[32m'
    enabled = sys.stdout.isatty() and not os.environ.get('NO_COLOR')
    print((color if enabled else '') + message + ('\033[0m' if enabled else ''), flush=True)

def default_state(system=None, home=None, environment=None):
    system = system or platform.system(); home=Path(home or Path.home()); env=os.environ if environment is None else environment
    if system == 'Darwin': return home/'Library'/'Application Support'/'OperationsNerd Practice'
    if system == 'Linux': return Path(env.get('XDG_DATA_HOME') or home/'.local'/'share')/'operationsnerd-practice'
    raise SetupError('This starter is for Mac and Linux. Windows is not yet tested.')

def python_path(folder): return Path(folder)/'bin'/'python'

def requirement_hash(root=ROOT):
    h=hashlib.sha256()
    for name in ('requirements.txt','requirements-dev.txt'):
        h.update(name.encode());h.update((root/name).read_bytes())
    return h.hexdigest()

def safe_environment():
    return {k:v for k,v in os.environ.items() if k in SAFE_ENV}

def child_environment(state, instance):
    env=safe_environment()
    env.update(OPERATIONS_ISOLATED_DEMO='1',LLM_PROVIDER='stub',PYTHON_DOTENV_DISABLED='1',APP_ENV='development',CONFIG_AGENT_ENABLED='0',DATABASE_PATH=str(state/'data'/'legacy.db'),OPERATIONS_STARTUP_INSTANCE=instance)
    return env

def require_source(root=ROOT):
    for name in ('requirements.txt','requirements-dev.txt','scripts/run_integrated.py','operations_nerd/main.py'):
        if not (root/name).is_file(): raise SetupError('The starter is missing application files. Keep start.sh beside the complete application folder.')

def prepare_state(state):
    state=Path(state).expanduser().absolute()
    if state.is_symlink(): raise SetupError('The selected data folder is a link. Choose a new private practice folder instead.')
    if state.exists():
        if not state.is_dir(): raise SetupError('The selected data location is not a folder.')
        if any(state.iterdir()) and not (state/MARKER).is_file(): raise SetupError('That folder already contains unrelated files. Choose a new empty practice folder. Nothing was removed.')
    state.mkdir(parents=True,exist_ok=True,mode=0o700)
    if state.stat().st_uid!=os.getuid():raise SetupError('The practice folder belongs to another account. Choose your own folder.')
    # Check managed paths before chmod, touch, logs or child runtime writes.
    # lexists semantics matter here: a dangling link must also be refused.
    directories = {'data', 'python'}
    files = {MARKER, 'starter.lock', 'setup.log', 'app.log',
             'requirements.sha256', 'requirements.sha256.tmp',
             'last-run.json', 'last-run.json.tmp'}
    for name in sorted(directories | files):
        path = state / name
        if path.is_symlink():
            raise SetupError('A managed practice path is a link. Nothing was removed. Ask the setup helper to check the practice folder.')
        if path.exists():
            valid = path.is_dir() if name in directories else path.is_file()
            if not valid or path.stat().st_uid != os.getuid():
                raise SetupError('A managed practice path has an unexpected type or owner. Nothing was removed.')
            if name in files and path.stat().st_nlink != 1:
                raise SetupError('A managed practice file has another hard link. Nothing was removed.')
    state.chmod(0o700)
    (state/MARKER).touch(mode=0o600,exist_ok=True)
    (state/'data').mkdir(mode=0o700,exist_ok=True)
    return state

@contextmanager
def state_lock(state):
    with (state/'starter.lock').open('a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise SetupError('This practice shop is already opening or running. Use its existing browser window, or close its starter first.')
        try: yield
        finally: fcntl.flock(lock,fcntl.LOCK_UN)

def run_step(args, log, message):
    with log.open('ab') as target:
        result=subprocess.run([str(x) for x in args],cwd=ROOT,env=safe_environment(),stdout=target,stderr=subprocess.STDOUT)
    if result.returncode: raise SetupError(message+' Your records were kept. The private setup log is in the practice folder.')

def ensure_environment(state, uv):
    envdir=state/'python';python=python_path(envdir);stamp=state/'requirements.sha256';want=requirement_hash();log=state/'setup.log'
    if not python.is_file():
        if envdir.exists() and any(envdir.iterdir()):raise SetupError('The saved Python environment is incomplete. Nothing was deleted. Ask for help choosing a new environment folder while keeping data.')
        say('STEP 3: Preparing a private Python 3.12 environment.')
        run_step([uv,'venv','--python','3.12',envdir],log,'Could not prepare Python. Check your internet connection and try again.')
        if not python.is_file():raise SetupError('The Python helper finished without a usable environment. Your app records were kept.')
    else:
        try: subprocess.run([str(python),'-c','import sys; assert sys.version_info[:2] == (3,12)'],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15,env=safe_environment())
        except (OSError,subprocess.SubprocessError):raise SetupError('The saved Python environment cannot run Python 3.12. Your app records have not been removed.')
    if not stamp.is_file() or stamp.read_text().strip()!=want:
        say('STEP 4: Installing app requirements. The first run needs internet; please wait.')
        run_step([uv,'pip','install','--python',python,'-r',ROOT/'requirements-dev.txt'],log,'The app requirements could not be installed.')
        temp=state/'requirements.sha256.tmp';temp.write_text(want);temp.replace(stamp)
    else:say('STEP 4: Requirements are already prepared. Keeping your saved practice records.')
    return python

def choose_port(wanted=8878, tries=20):
    if not 1024<=wanted<=65535:raise SetupError('Choose a port between 1024 and 65535.')
    for port in range(wanted,min(wanted+tries,65536)):
        with socket.socket() as test:
            # Match uvicorn's reusable bind so a normal TCP TIME_WAIT does not
            # move the shop to a new browser origin after every restart.
            test.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            try:test.bind(('127.0.0.1',port))
            except OSError:continue
            return port
    raise SetupError('The local app addresses are busy. Close the other starter or choose another port.')

def readiness(url, instance, process, seconds=90):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        if process.poll() is not None:raise SetupError('The app stopped before it was ready. Your saved practice records were kept. See app.log in the practice folder.')
        try:
            with urlopen(url+'/api/setup/ready',timeout=1) as r: result=json.load(r)
            if result=={'service':'OperationsNerd','mode':'practice','instance':instance}:return
        except (OSError,URLError,ValueError):pass
        time.sleep(.2)
    raise SetupError('The app has not become ready. Nothing was deleted. See app.log in the practice folder before retrying.')

def stop_process(process):
    if process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait()

def launch(state, python, port, *, no_browser=False, verify_and_stop=False, ready_seconds=90):
    port=choose_port(port);url=f'http://127.0.0.1:{port}';instance=secrets.token_hex(16)
    say('STEP 5: Opening your local practice shop. No live AI key is needed.')
    with (state/'app.log').open('ab') as log:
        process=subprocess.Popen([str(python),str(ROOT/'scripts'/'run_integrated.py'),'--port',str(port),'--data-dir',str(state/'data'),'--isolated-demo'],cwd=ROOT,env=child_environment(state,instance),stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            readiness(url,instance,process,seconds=ready_seconds)
            marker=state/'last-run.json.tmp'
            marker.write_text(json.dumps({'url':url+'/app/','mode':'practice','data':str(state/'data'),'pid':process.pid}))
            marker.replace(state/'last-run.json')
            say('READY: '+url+'/app/')
            say('Your shop records stay on this computer. Keep this starter open while using the app.')
            if verify_and_stop:
                say('CHECK COMPLETE: app is ready; closing the test run without deleting data.');return
            if not no_browser:
                try:opened=webbrowser.open(url+'/app/')
                except Exception:opened=False
                if not opened:say('Open the READY address above in your browser.')
            say('To close the practice app, press Control+C here. Run the same starter to return.')
            process.wait()
        finally:stop_process(process)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',type=Path);parser.add_argument('--uv',default=shutil.which('uv'));parser.add_argument('--port',type=int,default=8878);parser.add_argument('--no-browser',action='store_true');parser.add_argument('--verify-and-stop',action='store_true');parser.add_argument('--ready-seconds',type=float,default=90)
    args=parser.parse_args(argv);os.umask(0o077)
    if platform.system() not in ('Darwin','Linux'):raise SetupError('This starter is for Mac and Linux. Windows is not yet tested.')
    require_source()
    if not args.uv or not Path(args.uv).is_file() or not os.access(args.uv,os.X_OK):raise SetupError('The Python helper is missing. Start with sh start.sh instead.')
    state=prepare_state(args.state or default_state())
    with state_lock(state):
        python=ensure_environment(state,args.uv)
        launch(state,python,args.port,no_browser=args.no_browser,verify_and_stop=args.verify_and_stop,ready_seconds=args.ready_seconds)
    return 0
if __name__=='__main__':
    try:raise SystemExit(main())
    except KeyboardInterrupt:say('CLOSED: Your practice records were kept.')
    except SetupError as e:say('STOP: '+str(e),error=True);raise SystemExit(1)
    except (OSError,UnicodeError):
        say('STOP: A local setup file could not be read or written. Choose a folder owned by your account and check its permissions. No saved records were deleted.',error=True)
        raise SystemExit(1)
