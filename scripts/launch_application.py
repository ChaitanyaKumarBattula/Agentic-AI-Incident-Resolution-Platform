"""Local Windows presentation launcher. Reuse provisioned services, never recreate databases."""
import json, os, secrets, shutil, socket, subprocess, sys, time, urllib.request, webbrowser
from pathlib import Path
from sqlalchemy.engine import URL, make_url

ROOT=Path(__file__).resolve().parents[1]
SETTINGS=ROOT/'.launch.local.json'
HTTP=urllib.request.build_opener(urllib.request.ProxyHandler({}))

def run(args,**kwargs):return subprocess.run(args,check=True,**kwargs)
def read_json(url,timeout=3):
    with HTTP.open(url,timeout=timeout) as r:return json.load(r)
def wait_for(fn,seconds=35):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            if fn():return True
        except (OSError,ValueError,subprocess.SubprocessError):pass
        time.sleep(1)
    return False

def ensure_docker():
    probe=lambda: subprocess.run(['docker','info','--format','{{.ServerVersion}}'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
    if not probe():
        desktop=Path(os.getenv('PROGRAMFILES',r'C:\Program Files'))/'Docker'/'Docker'/'Docker Desktop.exe'
        if not desktop.is_file():raise RuntimeError('Start Docker Desktop locally before launching')
        subprocess.Popen([str(desktop)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        if not wait_for(probe,90):raise RuntimeError('Docker Engine not ready')
    status=run(['docker','inspect','--format','{{.State.Running}}','p05-postgres'],capture_output=True,text=True).stdout.strip()
    if status!='true':run(['docker','start','p05-postgres'])
    if not wait_for(lambda: subprocess.run(['docker','exec','p05-postgres','pg_isready','-U','postgres'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0):raise RuntimeError('Dedicated PostgreSQL container not ready')

def ensure_ollama():
    url='http://127.0.0.1:11434/api/tags'
    try:models=read_json(url)
    except OSError:
        binary=shutil.which('ollama')
        if not binary:
            p=Path(os.getenv('LOCALAPPDATA',''))/'Programs'/'Ollama'/'ollama.exe'
            if p.is_file():binary=str(p)
        if not binary:raise RuntimeError('Install Ollama locally before launching')
        subprocess.Popen([binary,'serve'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if not wait_for(lambda:read_json(url)):raise RuntimeError('Ollama service not ready')
        models=read_json(url)
    if not any(m.get('name')=='qwen2.5:1.5b' or m.get('model')=='qwen2.5:1.5b' for m in models.get('models',[])):raise RuntimeError('Run ollama pull qwen2.5:1.5b first')

def save_database_password(password):
    if not isinstance(password,str) or not password.strip():raise ValueError('Password required')
    # Local plaintext configuration, excluded from Git. Replace atomically.
    import tempfile
    fd, name=tempfile.mkstemp(prefix='.launch.local.',suffix='.tmp',dir=SETTINGS.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump({'database_password':password},f)
        os.replace(name,SETTINGS)
    finally:
        if os.path.exists(name):os.unlink(name)


def db_url():
    if os.getenv('P05_DATABASE_URL'):
        url=make_url(os.environ['P05_DATABASE_URL'])
        if (url.username,url.host,url.port,url.database)!=('p05_app','127.0.0.1',5433,'p05_db') or url.drivername!='postgresql+psycopg':raise RuntimeError('Launcher requires the isolated p05_app database URL on 127.0.0.1:5433/p05_db; clear P05_DATABASE_URL and retry')
        return os.environ['P05_DATABASE_URL']
    try:
        data=json.loads(SETTINGS.read_text(encoding='utf-8'))
        password=data['database_password']
        if not isinstance(password,str) or not password.strip():raise ValueError('Empty password')
    except (OSError,ValueError,KeyError,TypeError):
        raise RuntimeError('Local database credentials missing or invalid. Run Project_SETUP.cmd to validate and save them.') from None
    return URL.create('postgresql+psycopg',username='p05_app',password=password,host='127.0.0.1',port=5433,database='p05_db').render_as_string(hide_password=False)

def chrome(url):
    for base in [os.getenv('PROGRAMFILES'),os.getenv('PROGRAMFILES(X86)'),os.getenv('LOCALAPPDATA')]:
        if base:
            exe=Path(base)/'Google'/'Chrome'/'Application'/'chrome.exe'
            if exe.is_file():subprocess.Popen([str(exe),url]);return
    exe=shutil.which('chrome') or shutil.which('chromium')
    if exe:subprocess.Popen([exe,url]);return
    webbrowser.open(url)

def port_free(port):
    with socket.socket() as s:
        return s.connect_ex(('127.0.0.1',port))!=0

def main():
    os.chdir(ROOT)
    if not port_free(8000):raise RuntimeError('Port 8000 already in use; stop the existing application first')
    for dependency in ('langgraph','mcp','psycopg','pgvector'):
        if __import__('importlib.util',fromlist=['find_spec']).find_spec(dependency) is None:raise RuntimeError('Run Project_SETUP.cmd before launching')
    ensure_docker();ensure_ollama()
    from src.web_session import demo_settings
    uid,_=demo_settings()
    env={**os.environ,'P05_DATABASE_URL':db_url(),'P05_STORE':'postgres','P05_RETRIEVAL_BACKEND':'postgres','P05_ENABLE_FIXTURE_UI':'1','P05_REASONING_PROVIDER':'local_ollama','P05_ALLOW_LOCAL_LLM':'1','P05_LOCAL_MODEL':'qwen2.5:1.5b','P05_DIAGNOSTIC_TRANSPORT':'mcp','P05_DEMO_LOGIN':'1','P05_MODEL_ORIGIN':'supplied','P05_USERS_JSON':json.dumps([{'id':uid,'role':'HR01','token':secrets.token_hex(32)}])}
    env.pop('P05_TEST_POSTGRES_URL',None)
    run([sys.executable,'-m','scripts.check_store'],env=env)
    print('Starting Agentic AI Incident Resolution Platform at http://127.0.0.1:8000')
    proc=subprocess.Popen([sys.executable,'-m','uvicorn','src.api:app','--host','127.0.0.1','--port','8000'],env=env)
    try:
        def ready():
            if proc.poll() is not None:raise RuntimeError('Application server exited')
            with HTTP.open('http://127.0.0.1:8000/api/v8/ready',timeout=5) as response:return response.status==200
        if not wait_for(ready,30):raise RuntimeError('Application server not ready')
        chrome('http://127.0.0.1:8000/');return proc.wait()
    except KeyboardInterrupt:return 0
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
if __name__=='__main__':
    try:raise SystemExit(main() or 0)
    except (RuntimeError,OSError,ValueError,subprocess.SubprocessError) as exc:
        print('FAIL -',type(exc).__name__);print(str(exc) if isinstance(exc,RuntimeError) else 'Check local Docker, Ollama, database settings and dependencies.');raise SystemExit(1)
