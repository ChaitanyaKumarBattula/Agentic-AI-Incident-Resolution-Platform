"""Loopback, offline prototype API. No external services or paid calls.
Separate configured operator and approver tokens; no default credentials.
"""
import os,secrets,threading
from fastapi import FastAPI,HTTPException,Depends,Header,Request as HTTPRequest, Response, Cookie
from fastapi.responses import HTMLResponse
from pydantic import BaseModel,Field,ConfigDict
from typing import Literal
from pathlib import Path
from src.engine import Engine
app=FastAPI(title='Agentic AI Incident Resolution Platform'); _engine=None; _lock=threading.Lock()
def engine():
 global _engine
 with _lock:
  if _engine is None:_engine=Engine(path=os.getenv('P05_SQLITE_PATH','reports/control.sqlite'),origin=os.environ.get('P05_MODEL_ORIGIN','supplied'),backend=os.getenv('P05_STORE','sqlite'),url=os.getenv('P05_DATABASE_URL'))
 return _engine

from src.security import authenticate
from src.access import Access
from src.agentic import Supervisor,DiagnosticTools

def auth(request:HTTPRequest,authorization:str=Header(default='')):
 try:
  if authorization:return authenticate(authorization)
  if request.method not in ('GET','HEAD') and request.headers.get('X-Incident-UI')!='1':raise PermissionError('UI request required')
  from src.web_session import lookup
  return lookup(request.cookies.get('incident_session',''))
 except PermissionError:raise HTTPException(401,'Unauthorized')
 except (ValueError,KeyError,TypeError):raise HTTPException(503,'Invalid identity configuration')
def access():return Access(engine())
def scoped(p,cid,fn,*args):
 call(access().require,p,cid);return call(fn,cid,*args)
class Request(BaseModel):
 model_config=ConfigDict(extra='forbid');description:str=Field(min_length=1,max_length=1000)
class Alert(Request):source_key:str=Field(min_length=1,max_length=100)
class Decision(BaseModel):
 model_config=ConfigDict(extra='forbid');decision:Literal['approve','reject','more_info'];plan_hash:str=Field(min_length=64,max_length=64)
def call(fn,*a):
 try:return fn(*a)
 except KeyError:raise HTTPException(404,'Case not found')
 except PermissionError:raise HTTPException(403,'Denied')
 except ValueError as e:raise HTTPException(409,str(e))
@app.get('/',response_class=HTMLResponse)
def home():return Path('dashboard/index.html').read_text(encoding='utf-8')
@app.post('/api/v1/incidents',status_code=201)
def create(body:Request,role=Depends(auth)):return call(access().create,role,body.description)
@app.post('/api/v1/alerts',status_code=202)
def alert(body:Alert,role=Depends(auth)):return call(access().create,role,body.description,'external',body.source_key)
@app.get('/api/v1/incidents/{cid}')
def view(cid:str,role=Depends(auth)):return scoped(role,cid,engine().get)
@app.get('/api/v1/incidents/{cid}/timeline')
def timeline(cid:str,role=Depends(auth)):return scoped(role,cid,engine().timeline)
@app.post('/api/v1/incidents/{cid}/cancel',status_code=202)
def cancel(cid:str,role=Depends(auth)):
 if role.role!='HR01':raise HTTPException(403,'Operator required')
 return scoped(role,cid,engine().cancel)
@app.post('/api/v1/approvals/{cid}/decision')
def decide(cid:str,body:Decision,role=Depends(auth)):
 guard_monitor_case(cid)
 call(access().require,role,cid)
 if engine().get(cid).get('profile')=='v3_isolated_fixture':return call(Workflow(engine()).decide,role,cid,body.decision,body.plan_hash)
 return call(access().decide,role,cid,body.decision,body.plan_hash)
@app.get('/api/v1/reports/{cid}')
def report(cid:str,role=Depends(auth)):return {'case':scoped(role,cid,engine().get),'timeline':scoped(role,cid,engine().timeline),'profile':scoped(role,cid,engine().get)['profile']}
# No real fault injection, arbitrary execution or real remediation.

@app.post('/api/v1/incidents/{cid}/investigate')
def investigate(cid:str,role=Depends(auth)):
 if role.role!='HR01':raise HTTPException(403,'Operator required')
 # No live evidence source configured. Existing engine escalates rather than fabricate observations.
 call(access().require,role,cid)
 if engine().get(cid).get('profile')=='v3_isolated_fixture':return call(Workflow(engine()).investigate,role,cid)
 return scoped(role,cid,engine().investigate)

from src.workflow import Workflow
from src.security import configured_users
class Assignee(BaseModel):
 model_config=ConfigDict(extra='forbid');user_id:str=Field(min_length=1,max_length=128)
class Execution(BaseModel):
 model_config=ConfigDict(extra='forbid');grant_id:str=Field(min_length=32,max_length=32)
class FixtureRequest(BaseModel):
 model_config=ConfigDict(extra='forbid');fault:Literal['NORMAL','INC001','INC002','INC003','INC004','INC005','INC006'];description:str|None=Field(default=None,max_length=1000)
@app.get('/api/v3/identity')
def identity(role=Depends(auth)):return {'user_id':role.user_id,'role':role.role,'fixture_enabled':os.getenv('P05_ENABLE_FIXTURE_UI')=='1'}
@app.get('/api/v3/approvers')
def approvers(role=Depends(auth)):
 if role.role!='HR01':raise HTTPException(403,'Operator required')
 return [{'user_id':u['id']} for u in configured_users() if u['role']=='HR02']
@app.post('/api/v3/fixtures',status_code=201)
def fixture(body:FixtureRequest,role=Depends(auth)):
 if os.getenv('P05_ENABLE_FIXTURE_UI')!='1':raise HTTPException(403,'Fixture UI disabled')
 return call(Workflow(engine()).create_fixture,role,body.fault,body.description)
@app.post('/api/v3/incidents/{cid}/assign')
def assign(cid:str,body:Assignee,role=Depends(auth)):return call(Workflow(engine()).assign,role,cid,body.user_id)
@app.post('/api/v3/incidents/{cid}/investigate')
def investigate_v3(cid:str,role=Depends(auth)):return call(Workflow(engine()).investigate,role,cid)
@app.post('/api/v3/incidents/{cid}/decision')
def decision_v3(cid:str,body:Decision,role=Depends(auth)):
 guard_monitor_case(cid);return call(Workflow(engine()).decide,role,cid,body.decision,body.plan_hash)
@app.post('/api/v3/incidents/{cid}/execute')
def execute_v3(cid:str,body:Execution,role=Depends(auth)):
 guard_monitor_case(cid)
 if os.getenv('P05_ENABLE_FIXTURE_UI')!='1':raise HTTPException(403,'Fixture UI disabled')
 return call(Workflow(engine()).execute,role,cid,body.grant_id)

# V8 local demo UI; existing Bearer API remains supported.
from src import web_session
from src.monitoring import Monitor
from src.security import Principal
from fastapi.responses import FileResponse
_monitor=None
_monitor_lock=threading.RLock()
def guard_monitor_case(cid):
 with _monitor_lock:
  if _monitor and _monitor.case_id==cid and _monitor.stop_event.is_set():raise HTTPException(409,'Monitoring session has stopped; pending correction is no longer available')
class Login(BaseModel):
 model_config=ConfigDict(extra='forbid');username:str=Field(min_length=1,max_length=128);password:str=Field(min_length=1,max_length=256)
def ui_session(request:HTTPRequest,role=Depends(auth)):
 key=request.cookies.get('incident_session','')
 try:
  if not key or role.role!='HR01' or web_session.lookup(key)!=role:raise PermissionError()
 except PermissionError:raise HTTPException(403,'Operator session required')
 return key,role
@app.get('/legacy',response_class=HTMLResponse)
def legacy():return Path('dashboard/legacy.html').read_text(encoding='utf-8')
@app.get('/assets/dashboard.js')
def dashboard_js():return FileResponse('dashboard/dashboard.js',media_type='text/javascript')
@app.get('/assets/dashboard.css')
def dashboard_css():return FileResponse('dashboard/dashboard.css',media_type='text/css')
@app.post('/api/v8/login')
def login(body:Login,response:Response,request:HTTPRequest):
 if request.headers.get('X-Incident-UI')!='1':raise HTTPException(403,'UI request required')
 p=call(web_session.credentials,body.username,body.password,'HR01');key=web_session.issue(p)
 response.set_cookie('incident_session',key,httponly=True,samesite='strict',max_age=28800,path='/')
 return {'user_id':p.user_id,'role':'Duty Engineer'}
@app.post('/api/v8/logout')
def logout(response:Response,session=Depends(ui_session)):
 key,_=session
 with _monitor_lock:
  if _monitor and _monitor.session==key:_monitor.stop()
 web_session.revoke(key);response.delete_cookie('incident_session');return {'status':'signed out'}
@app.get('/api/v8/session')
def session_info(session=Depends(ui_session)):
 return {'user_id':session[1].user_id,'role':'Duty Engineer'}
@app.post('/api/v8/incidents/{cid}/decision')
def ui_decision(cid:str,body:Decision,session=Depends(ui_session)):
 guard_monitor_case(cid)
 return call(Workflow(engine()).demo_decide,session[1],cid,body.decision,body.plan_hash)
@app.post('/api/v8/incidents/{cid}/cancel')
def ui_cancel(cid:str,session=Depends(ui_session)):
 call(access().require,session[1],cid)
 with _monitor_lock:
  if _monitor and _monitor.case_id==cid:
   if _monitor.session!=session[0]:raise HTTPException(403,'Monitoring session required')
   _monitor.stop()
 c=call(engine().cancel,cid)
 return c
@app.post('/api/v8/monitor/start')
def monitor_start(session=Depends(ui_session)):
 global _monitor
 if os.getenv('P05_ENABLE_FIXTURE_UI')!='1':raise HTTPException(403,'Isolated workload disabled')
 key,p=session
 with _monitor_lock:
  if _monitor and _monitor.thread.is_alive():
   if _monitor.session==key and not _monitor.stop_event.is_set():_monitor.touch();return _monitor.snapshot()
   raise HTTPException(409,'Previous monitoring session is stopping or another operator owns it')
  _monitor=Monitor(engine(),p,key);_monitor.start();return _monitor.snapshot()
@app.get('/api/v8/monitor')
def monitor_status(session=Depends(ui_session)):
 with _monitor_lock:
  if not _monitor or _monitor.session!=session[0]:return {'running':False,'phase':'STOPPED'}
  _monitor.touch();return _monitor.snapshot()
@app.post('/api/v8/monitor/stop')
def monitor_stop(session=Depends(ui_session)):
 with _monitor_lock:
  if _monitor and _monitor.session==session[0]:_monitor.stop()
 return {'status':'stopping'}

@app.get("/api/v8/ready")
def ready():
 try:engine()
 except Exception:raise HTTPException(503,"Application dependencies are not ready")
 return {"ready":True}
