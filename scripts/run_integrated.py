"""Start the integrated local prototype.

The practice starter uses --isolated-demo --data-dir to keep data separate and
ignore inherited provider keys, database URLs and .env files. Existing manual
launches keep the original configurable behavior.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from urllib.parse import urlencode, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]

def isolate_demo_environment():
    for key in list(os.environ):
        if key.startswith(('OPERATIONS_', 'SUPABASE_', 'AWS_', 'GEMINI_', 'ANTHROPIC_', 'BASETEN_', 'OPENAI_')) or key in {'DATABASE_URL','DATABASE_PATH','SESSION_SECRET','SIGNUP_INVITE_CODE','ALLOW_OPEN_SIGNUP','APP_ENV','CONFIG_AGENT_ENABLED'}:
            if key != 'OPERATIONS_STARTUP_INSTANCE':os.environ.pop(key,None)
    os.environ.update(OPERATIONS_ISOLATED_DEMO='1',PYTHON_DOTENV_DISABLED='1',LLM_PROVIDER='stub',APP_ENV='development',CONFIG_AGENT_ENABLED='0')

@contextmanager
def local_database(local):
    if os.getenv('OPERATIONS_DATABASE_URL'):
        yield
        return
    import pgserver
    import psycopg
    data=local/'postgres';data.mkdir(mode=0o700,exist_ok=True)
    if not (data/'PG_VERSION').exists():pgserver.initdb(['-A','trust','-U','postgres'],pgdata=data)
    # Short, private socket paths also fit macOS's smaller Unix-socket limit.
    if os.getenv('OPERATIONS_ISOLATED_DEMO') == '1':
        tag=hashlib.sha256(str(local.resolve()).encode()).hexdigest()[:12]
        sockets=Path('/tmp' if sys.platform=='darwin' else tempfile.gettempdir())/('opsnerd-'+str(os.getuid())+'-'+tag)
    else:
        # Existing manual clusters keep their previous socket address.
        tag=hashlib.sha256(str(ROOT).encode()).hexdigest()[:12]
        sockets=Path(tempfile.gettempdir())/('opsnerd-socket-'+tag)
    sockets.mkdir(mode=0o700,exist_ok=True)
    if sockets.is_symlink() or sockets.stat().st_uid!=os.getuid() or sockets.stat().st_mode & 0o077:
        raise RuntimeError('The local database socket folder is not private. Choose a different private temporary folder.')
    started=False
    try:
        try:pgserver.pg_ctl(['status'],pgdata=data)
        except subprocess.CalledProcessError:
            pgserver.pg_ctl(['-w','-l',str(data/'log'),'-o','-h "" -k '+str(sockets),'start'],pgdata=data);started=True
        admin=urlunsplit(('postgresql','postgres@','/postgres',urlencode({'host':str(sockets)}),''))
        with psycopg.connect(admin,autocommit=True) as conn:
            if not conn.execute("SELECT 1 FROM pg_database WHERE datname='opsnerd_control'").fetchone():conn.execute('CREATE DATABASE opsnerd_control TEMPLATE template0')
        parsed=urlsplit(admin);control=urlunsplit((parsed.scheme,parsed.netloc,'/opsnerd_control',parsed.query,''))
        os.environ['OPERATIONS_DATABASE_URL']=control;os.environ['OPERATIONS_ADMIN_DATABASE_URL']=admin
        configuration=local/'database.json';configuration.write_text(json.dumps({'control_url':control,'admin_url':admin}));configuration.chmod(0o600)
        yield
    finally:
        if started:pgserver.pg_ctl(['-w','stop'],pgdata=data)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--data-dir',type=Path)
    parser.add_argument('--isolated-demo',action='store_true')
    args=parser.parse_args()
    if args.isolated_demo:
        if os.name!='posix':raise SystemExit('Windows is not yet tested. This practice starter is for Mac and Linux.')
        isolate_demo_environment()
    else:
        from dotenv import load_dotenv
        load_dotenv(ROOT/'.env',override=False)
    local=(args.data_dir or ROOT/'.local').expanduser().absolute();local.mkdir(parents=True,mode=0o700,exist_ok=True)
    if args.isolated_demo:os.environ['DATABASE_PATH']=str(local/'legacy.db')
    secret_path=local/'session-secret'
    if not secret_path.exists():secret_path.write_text(secrets.token_hex(32));secret_path.chmod(0o600)
    os.environ.setdefault('SESSION_SECRET',secret_path.read_text().strip())
    os.environ.setdefault('SIGNUP_INVITE_CODE','local-demo')
    os.environ.setdefault('LLM_PROVIDER','stub')
    os.environ.setdefault('MAX_BODY_BYTES',str(8*1024*1024))
    os.environ['OPERATIONS_UMBRELLA_ENABLED']='1'
    with local_database(local):
        os.chdir(ROOT/'operations_nerd');sys.path.insert(0,str(ROOT/'operations_nerd'))
        import uvicorn
        print(f'Integrated OperationsNerd: http://127.0.0.1:{args.port}/app/',flush=True)
        print('Local practice invitation is configured. No paid model key is required for stub mode.',flush=True)
        uvicorn.run('main:app',host='127.0.0.1',port=args.port)

if __name__=='__main__':main()
