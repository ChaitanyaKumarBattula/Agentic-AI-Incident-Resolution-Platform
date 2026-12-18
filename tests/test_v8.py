import csv,json,time,threading
import pytest
from fastapi.testclient import TestClient
from src import api,web_session
from src.engine import Engine
from src.lab import CLASSES
from src.monitoring import Simulator,Monitor,detect,FIELDS
from src.security import Principal
from src.workflow import Workflow

@pytest.fixture
def ctx(tmp_path,monkeypatch):
    e=Engine(str(tmp_path/'case.sqlite')); monkeypatch.setattr(api,'_engine',e);monkeypatch.setattr(api,'_monitor',None)
    monkeypatch.setenv('P05_DEMO_LOGIN','1');monkeypatch.setenv('P05_ENABLE_FIXTURE_UI','1');monkeypatch.setenv('P05_DIAGNOSTIC_TRANSPORT','direct')
    monkeypatch.setenv('P05_USERS_JSON',json.dumps([{'id':'DemoEngineer','role':'HR01','token':'o'*32},{'id':'Approver123','role':'HR02','token':'a'*32}]))
    monkeypatch.setenv('P05_DEMO_USER_ID','DemoEngineer');monkeypatch.setenv('P05_OPERATOR_PASSWORD','DemoOnly123')
    web_session.SESSIONS.clear();web_session.ATTEMPTS.clear()
    yield e,TestClient(api.app),tmp_path
    m=api._monitor
    if m:m.stop();m.thread.join(15)
    for lab in e.labs.values():lab.close()
    e.db.close();web_session.SESSIONS.clear();web_session.ATTEMPTS.clear()

H={'X-Incident-UI':'1'}
def login(c):return c.post('/api/v8/login',headers=H,json={'username':'DemoEngineer','password':'DemoOnly123'})
def post(c,path,data=None):return c.post(path,headers=H,json=data)
def wait(fn,seconds=15):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        x=fn()
        if x:return x
        time.sleep(.01)
    raise AssertionError('timed out')

def test_login_cookie_and_access(ctx):
    _,c,_=ctx
    assert c.get('/api/v8/session').status_code==401
    assert c.post('/api/v8/login',json={'username':'DemoEngineer','password':'DemoOnly123'}).status_code==403
    assert c.post('/api/v8/login',headers=H,json={'username':'DemoEngineer','password':''}).status_code==422
    r=login(c);assert r.status_code==200 and 'HttpOnly' in r.headers['set-cookie'] and 'SameSite=strict' in r.headers['set-cookie']
    assert c.get('/api/v8/session').json()['user_id']=='DemoEngineer'
    assert c.post('/api/v3/fixtures',json={'fault':'INC001'}).status_code==401
    assert post(c,'/api/v8/logout').status_code==200
    assert c.get('/api/v8/session').status_code==401

def test_manual_report_approval_roles(ctx):
    _,c,_=ctx;assert login(c).status_code==200
    x=post(c,'/api/v3/fixtures',{'fault':'INC001','description':'Manual reported fault'}).json();cid=x['id'];assert x['source']=='manual' and x['description']=='Manual reported fault'
    path='/api/v3/incidents/'+cid+'/'
    v=post(c,path+'investigate').json();assert v['status']=='PENDING APPROVAL'
    # Legacy API still enforces separate HR02 authority. Only the opt-in UI path permits the duty engineer to authorize an isolated reset.
    assert post(c,path+'decision',{'decision':'approve','plan_hash':v['plan_hash']}).status_code==403
    body={'decision':'approve','plan_hash':v['plan_hash']}
    approved=post(c,'/api/v8/incidents/'+cid+'/decision',body)
    assert approved.status_code==200,approved.text
    assert any(f['task']=='Duty Engineer decision' and f['payload']['actor']=='DemoEngineer' for f in approved.json()['agent_trace'])
    assert post(c,path+'execute',{'grant_id':approved.json()['grant_id']}).json()['status']=='RESOLVED'

def test_synthetic_telemetry_schema_and_independence():
    s=Simulator(7)
    try:
        assert tuple(s.row())==FIELDS and not detect(s.row())
        for fault in CLASSES[1:]:
            s.lab.inject(fault);r=s.row();assert tuple(r)==FIELDS and len(detect(r))==1,(fault,r,detect(r))
        s.lab.reset();assert not detect(s.row())
    finally:s.lab.dispose()

def test_cycle_random_without_repetition():
    s=Simulator(9)
    try:
        assert 2<=s.remaining<=3
        first=[];second=[]
        for target in (first,second):
            for _ in range(6):s.introduce();target.append(s.fault);s.lab.reset();s.recovered()
        assert set(first)==set(CLASSES[1:])==set(second) and len(first)==len(set(first))==6 and first!=second and s.cycle==2
    finally:s.lab.dispose()

def test_monitor_full_cycle_and_recovery(ctx):
    e,_,tmp=ctx;p=Principal('DemoEngineer','HR01');a=Principal('Approver123','HR02');w=Workflow(e);m=Monitor(e,p,'test',interval=.025,path=tmp,seed=10);m.start();cases=[];faults=[]
    try:
        for _ in range(6):
            def pending():
                m.touch();s=m.snapshot();c=s['case_result'];return c if c and c['status']=='PENDING APPROVAL' and c['id'] not in cases else None
            c=wait(pending);cid=c['id'];cases.append(cid);faults.append(m.sim.fault)
            assert c['source']=='automatic' and detect(c['detection_observation']) and c['telemetry_source']=='synthetic_health_telemetry'
            # While approval is pending the same incident stays active and unhealthy.
            time.sleep(.06);m.touch();s=m.snapshot();assert s['case_id']==cid and detect(s['latest'])
            grant=w.demo_decide(p,cid,'approve',c['plan_hash'])['grant_id'];assert w.execute(p,cid,grant)['status']=='RESOLVED'
            def recovered():m.touch();return m.snapshot()['phase']=='MONITORING' or (m.snapshot()['case_id']!=cid and m.snapshot()['phase'] in ('INVESTIGATING','AWAITING APPROVAL'))
            wait(recovered)
        assert len(set(cases))==6 and set(faults)==set(CLASSES[1:])
        rows=list(csv.DictReader(m.path.open()));assert list(rows[0])==list(FIELDS) and len(rows)>=18
        assert all(any(x['event']=='automatic threshold detection' for x in e.timeline(cid)) for cid in cases)
    finally:m.stop();m.thread.join(15)
    assert not m.thread.is_alive() and m.phase=='STOPPED'

def test_monitor_stop_revokes_pending_and_new_cycle(ctx):
    e,_,tmp=ctx;p=Principal('DemoEngineer','HR01');m=Monitor(e,p,'old',interval=.03,path=tmp,seed=2);m.start()
    try:
        c=wait(lambda:m.snapshot()['case_result'] if m.snapshot()['phase']=='AWAITING APPROVAL' else None)
        cid=c['id'];assert c['status']=='PENDING APPROVAL'
    finally:m.stop();m.thread.join(15)
    assert e.get(cid)['status']=='ESCALATED' and cid not in e.labs
    n=Monitor(e,p,'new',interval=.03,path=tmp,seed=3)
    try:assert n.id!=m.id and n.sim.cycle==1 and not detect(n.sim.row())
    finally:n.sim.lab.dispose()

def test_monitor_session_and_stop(ctx,monkeypatch):
    e,c,tmp=ctx
    class FastMonitor(Monitor):
        def __init__(self,e,p,session):super().__init__(e,p,session,interval=.03,path=tmp,seed=2)
    monkeypatch.setattr(api,'Monitor',FastMonitor)
    assert post(c,'/api/v8/monitor/start').status_code==401
    assert login(c).status_code==200
    s=post(c,'/api/v8/monitor/start').json();assert s['running'];assert post(c,'/api/v8/monitor/start').json()['id']==s['id']
    other=TestClient(api.app);assert login(other).status_code==200
    assert post(other,'/api/v8/monitor/start').status_code==409
    assert other.get('/api/v8/monitor').json()['running'] is False
    assert post(c,'/api/v8/monitor/stop').status_code==200;api._monitor.thread.join(15);assert not api._monitor.thread.is_alive()
    s2=post(c,'/api/v8/monitor/start').json();assert s2['id']!=s['id'] and s2['cycle']==1

def test_page_assets_and_branding(ctx):
    _,c,_=ctx;page=c.get('/');assert page.status_code==200 and 'Manual Reporting' in page.text and 'Automatic Detection' in page.text and 'P05 Incident Operations' not in page.text
    assert c.get('/assets/dashboard.js').status_code==200 and c.get('/assets/dashboard.css').status_code==200

def test_rejection_holds_fault_and_no_new_incident(ctx):
    e,_,tmp=ctx;p=Principal('DemoEngineer','HR01');a=Principal('Approver123','HR02');w=Workflow(e);m=Monitor(e,p,'reject',interval=.03,path=tmp,seed=2);m.start()
    try:
        c=wait(lambda:m.snapshot()['case_result'] if m.snapshot()['phase']=='AWAITING APPROVAL' else None);cid=c['id'];assert w.demo_decide(p,cid,'reject',c['plan_hash'])['status']=='REJECTED'
        wait(lambda:m.snapshot()['phase']=='ESCALATED');time.sleep(.1);m.touch();s=m.snapshot();assert s['case_id']==cid and detect(s['latest']) and s['cycle']==1
    finally:m.stop();m.thread.join(15)

def test_launcher_rejects_non_app_database(monkeypatch):
    from scripts.launch_application import db_url
    monkeypatch.setenv('P05_DATABASE_URL','postgresql+psycopg://postgres:dummy@127.0.0.1:5432/postgres')
    with pytest.raises(RuntimeError):db_url()
    monkeypatch.setenv('P05_DATABASE_URL','postgresql+psycopg://p05_app:dummy@127.0.0.1:5433/p05_db')
    assert ':5433/p05_db' in db_url()

def test_demo_login_opt_in(ctx,monkeypatch):
    _,c,_=ctx;monkeypatch.delenv('P05_DEMO_LOGIN');assert login(c).status_code==403
