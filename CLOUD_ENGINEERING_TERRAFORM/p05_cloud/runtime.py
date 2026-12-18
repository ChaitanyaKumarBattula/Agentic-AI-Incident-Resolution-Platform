"""Cloud-only adapter. The original single-worker ledger and fixture policy remain authoritative."""
import os,json,secrets,hashlib,time,math
from contextlib import asynccontextmanager
from sqlalchemy.engine import URL
import redis,boto3
from fastapi import Request
from fastapi.responses import JSONResponse
from prometheus_client import Counter,Histogram,Gauge,start_http_server
from src.security import Principal
R=redis.Redis(host=os.environ['REDIS_HOST'],port=6379,password=os.environ['REDIS_PASSWORD'],ssl=True,ssl_cert_reqs='required',socket_timeout=5,decode_responses=True)
os.environ['P05_DATABASE_URL']=URL.create('postgresql+psycopg',username='p05_app',password=os.environ['DB_PASSWORD'],host=os.environ['DB_HOST'],database='p05_db',query={'sslmode':'require'}).render_as_string(hide_password=False)
os.environ.update(P05_STORE='postgres',P05_RETRIEVAL_BACKEND='postgres',P05_MODEL_ORIGIN='supplied',P05_DEMO_LOGIN='1',P05_ENABLE_FIXTURE_UI='1',P05_DEMO_USER_ID='CloudEngineer',P05_OPERATOR_PASSWORD=os.environ['DEMO_PASSWORD'],P05_REASONING_PROVIDER='local_ollama',P05_ALLOW_LOCAL_LLM='1',P05_LOCAL_MODEL='qwen2.5:1.5b',P05_DIAGNOSTIC_TRANSPORT='mcp')
os.environ['P05_USERS_JSON']=json.dumps([{'id':'CloudEngineer','role':'HR01','token':os.environ['OPERATOR_TOKEN']},{'id':'CloudApprover','role':'HR02','token':os.environ['APPROVER_TOKEN']}])
from src import web_session,engine,api
from src.lab import FEATURES
from src import workflow,local_reasoning,mcp_client
from src.monitoring import Monitor
CALLS=Counter('p05_api_requests','API requests',['method','status'])
LATENCY=Histogram('p05_api_seconds','API request duration')
MODEL=Histogram('p05_sagemaker_seconds','SageMaker inference duration')
LLM=Histogram('p05_llm_seconds','Local reasoning duration')
TOOLS=Counter('p05_mcp_tool_calls','MCP tool calls',['outcome'])
FINDINGS=Counter('p05_agent_findings','Agent findings',['role','status'])
RECOVERY=Counter('p05_recovery_results','Fixture execution results',['status'])
ACTIVE=Gauge('p05_monitor_active','Active simulated monitoring session')
def session_key(key):return 'p05:session:'+hashlib.sha256(key.encode()).hexdigest()
def credentials(username,password,role):
    if role!='HR01' or not isinstance(username,str) or not isinstance(password,str):raise PermissionError('Duty Engineer login required')
    if int(R.eval("local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],60) end; return n",1,'p05:login:window'))>8:raise PermissionError('Retry after one minute')
    if not secrets.compare_digest(username.encode(),b'CloudEngineer') or not secrets.compare_digest(password.encode(),os.environ['DEMO_PASSWORD'].encode()):raise PermissionError('Invalid credential')
    return Principal('CloudEngineer','HR01')
def issue(p):
    key=secrets.token_urlsafe(32);R.set(session_key(key),json.dumps([p.user_id,p.role]),ex=28800);return key
def lookup(key):
    if not key or len(key)>200:raise PermissionError('Login required')
    raw=R.get(session_key(key))
    if not raw:raise PermissionError('Login required')
    uid,role=json.loads(raw)
    if (uid,role)!=('CloudEngineer','HR01'):raise PermissionError('Invalid session')
    return Principal(uid,role)
def revoke(key):R.delete(session_key(key))
web_session.credentials=credentials;web_session.issue=issue;web_session.lookup=lookup;web_session.revoke=revoke
class RemoteModels:
    def __init__(self,origin='supplied'):
        if origin!='supplied':raise ValueError('Cloud uses checked supplied models')
        self.client=boto3.client('sagemaker-runtime',region_name=os.environ['AWS_REGION'],config=__import__('botocore.config',fromlist=['Config']).Config(connect_timeout=5,read_timeout=45,retries={'total_max_attempts':1}))
    def predict(self,obs):
        if set(obs)!=set(FEATURES) or any(type(v) not in (int,float) or not math.isfinite(v) for v in obs.values()):raise ValueError('Invalid observation')
        with MODEL.time():
            result=self.client.invoke_endpoint(EndpointName=os.environ['INCIDENT_ENDPOINT'],ContentType='application/json',Body=json.dumps({'observation':obs},allow_nan=False))
            raw=json.loads(result['Body'].read(65536))
        if not isinstance(raw,dict) or raw.get('label') not in {'INC001','INC002','INC003','INC004','INC005','INC006','NORMAL','ABSTAIN'} or type(raw.get('anomaly')) is not bool or not all(type(raw.get(k)) in (float,int) and math.isfinite(raw[k]) for k in ('confidence','anomaly_score')):raise ValueError('Invalid inference response')
        return raw
engine.Models=RemoteModels
old_select=local_reasoning.LocalProvider.select
def select(self,state):
    with LLM.time():return old_select(self,state)
local_reasoning.LocalProvider.select=select
old_tool=mcp_client.MCPDiagnosticTools.call
def tool(self,*args):
    try:r=old_tool(self,*args)
    except Exception:TOOLS.labels('failure').inc();raise
    TOOLS.labels('success').inc();return r
mcp_client.MCPDiagnosticTools.call=tool
old_record=workflow.record
def record(e,c,role,task,status,payload=None,refs=()):
    result=old_record(e,c,role,task,status,payload,refs)
    FINDINGS.labels(role.value,status).inc();return result
workflow.record=record
old_execute=engine.Engine.execute
def execute(self,*args):
    result=old_execute(self,*args);RECOVERY.labels(result.get('status','unknown')).inc();return result
engine.Engine.execute=execute
RELEASE="if redis.call('GET',KEYS[1])==ARGV[1] then return redis.call('DEL',KEYS[1]) else return 0 end"
RENEW="if redis.call('GET',KEYS[1])==ARGV[1] then return redis.call('EXPIRE',KEYS[1],ARGV[2]) else return 0 end"
old_start=Monitor.start;old_tick=Monitor.tick;old_run=Monitor.run
def start(self):
    self.cloud_lease=secrets.token_hex(32)
    if not R.set('p05:monitor:lease',self.cloud_lease,nx=True,ex=60):raise RuntimeError('Existing monitoring lease')
    try:old_start(self)
    except Exception:R.eval(RELEASE,1,'p05:monitor:lease',self.cloud_lease);raise
def tick(self):
    if not R.eval(RENEW,1,'p05:monitor:lease',self.cloud_lease,60):raise RuntimeError('Monitoring lease lost')
    return old_tick(self)
def run(self):
    ACTIVE.set(1)
    try:return old_run(self)
    finally:
        ACTIVE.set(0)
        try:R.eval(RELEASE,1,'p05:monitor:lease',self.cloud_lease)
        except redis.RedisError:pass
Monitor.start=start;Monitor.tick=tick;Monitor.run=run
app=api.app
@app.on_event('startup')
def startup():
    R.ping();api.engine() # PostgreSQL advisory lock, migrations and restart reconciliation
    start_http_server(9000)
@app.on_event('shutdown')
def shutdown():
    if api._monitor:api._monitor.stop()
    if api._engine:api._engine.db.close()
@app.get('/api/health')
def health():
    try:
        R.ping();e=api.engine()
        if e.db.conn.closed:raise RuntimeError('Ledger unavailable')
        import psycopg
        with psycopg.connect(host=os.environ['DB_HOST'],dbname='p05_db',user='p05_app',password=os.environ['DB_PASSWORD'],sslmode='require',connect_timeout=3) as c:c.execute('SELECT 1').fetchone()
        import urllib.request
        with urllib.request.urlopen('http://127.0.0.1:11434/api/tags',timeout=3) as resp:
            models=json.load(resp)['models']
        if not any(m.get('name')=='qwen2.5:1.5b' for m in models):raise RuntimeError('Model loading')
        return {'status':'ready','postgres':'connected','redis':'connected','ollama':'ready'}
    except Exception:return JSONResponse({'status':'not_ready'},503)
@app.middleware('http')
async def coordinate(request:Request,call_next):
    # PostgreSQL single-worker lock and original in-process engine lock remain authoritative.
    # Serialize mutating HTTP requests using a bounded Redis lease; never retry a correction.
    key='p05:http:mutation';owner=secrets.token_hex(32);locked=False
    started=time.monotonic()
    try:
        if request.method not in ('GET','HEAD','OPTIONS'):
            locked=bool(R.set(key,owner,nx=True,ex=900))
            if not locked:return JSONResponse({'detail':'Another operation is in progress'},409)
        response=await call_next(request)
        if os.getenv('HTTPS_ENABLED')=='true':
            response.raw_headers=[(k,v+b'; Secure' if k.lower()==b'set-cookie' and b'; secure' not in v.lower() else v) for k,v in response.raw_headers]
        CALLS.labels(request.method,str(response.status_code)).inc();return response
    except redis.RedisError:return JSONResponse({'detail':'Coordination service unavailable'},503)
    finally:
        LATENCY.observe(time.monotonic()-started)
        if locked:
            try:R.eval(RELEASE,1,key,owner)
            except redis.RedisError:pass
