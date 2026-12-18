"""Shared demonstration decisions, cancellation, configurable login, no relaxation of technical API policy."""
import json
import pytest
from fastapi.testclient import TestClient
from src import api,web_session
from src.security import Principal
from src.workflow import Workflow
from src.monitoring import Monitor,detect
from test_v8 import ctx,login,post,wait,H

def fixture(c):
    x=post(c,'/api/v3/fixtures',{'fault':'INC001'});assert x.status_code==201,x.text
    return x.json()['id']
def investigate(c,cid):
    r=post(c,f'/api/v3/incidents/{cid}/investigate');assert r.status_code==200,r.text
    assert r.json()['status']=='PENDING APPROVAL';return r.json()
def decide(c,cid,case,decision='approve'):
    return post(c,f'/api/v8/incidents/{cid}/decision',{'decision':decision,'plan_hash':case['plan_hash']})

def test_editable_demo_credentials(ctx,monkeypatch):
    _,c,tmp=ctx;config=tmp/'demo.json';config.write_text(json.dumps({'username':'DemoEngineer','password':'My Demo Password'}));monkeypatch.setattr(web_session,'DEMO_CONFIG',config)
    monkeypatch.delenv('P05_DEMO_USER_ID',raising=False);monkeypatch.delenv('P05_OPERATOR_PASSWORD',raising=False)
    monkeypatch.setenv('P05_USERS_JSON',json.dumps([{'id':'DemoEngineer','role':'HR01','token':'z'*32}]))
    assert c.post('/api/v8/login',headers=H,json={'username':'AnyDemoUser','password':'AnyNonemptyPassword'}).json()['user_id']=='DemoEngineer'
    assert post(c,'/api/v8/logout').status_code==200
    assert c.post('/api/v8/login',headers=H,json={'username':'DemoEngineer','password':''}).status_code==422
    assert c.post('/api/v8/login',headers=H,json={'username':'DemoEngineer','password':'My Demo Password'}).json()['user_id']=='DemoEngineer'
    cid=fixture(c);v=investigate(c,cid);r=decide(c,cid,v);assert r.status_code==200,r.text
    assert any(f['payload'].get('actor')=='DemoEngineer' for f in r.json()['agent_trace'] if f['task']=='Duty Engineer decision')

def test_request_evidence_revises_plan_and_invalidates_old(ctx):
    _,c,_=ctx;assert login(c).status_code==200;cid=fixture(c);v=investigate(c,cid)
    r=decide(c,cid,v,'more_info');assert r.status_code==200,r.text;v2=r.json()
    assert v2['status']=='PENDING APPROVAL' and v2['revision']==v['revision']+1 and v2['plan_hash']!=v['plan_hash'] and len(v2['evidence'])>len(v['evidence'])
    assert decide(c,cid,v).status_code in (403,409)
    assert decide(c,cid,v2,'reject').json()['status']=='REJECTED'

def test_cancellation_revokes_grant_and_preserves_audit(ctx):
    e,c,_=ctx;assert login(c).status_code==200;cid=fixture(c);v=investigate(c,cid);r=decide(c,cid,v);assert r.status_code==200
    grant=r.json()['grant_id'];path=f'/api/v8/incidents/{cid}/cancel'
    assert post(c,path).json()['cancelled'];assert post(c,path).json()['cancelled'];assert cid not in e.labs
    assert post(c,f'/api/v3/incidents/{cid}/execute',{'grant_id':grant}).status_code==403
    events=e.timeline(cid);assert sum(t['event']=='cancelled' for t in events)==1;assert any(t['event']=='approved' for t in events)
    next_cid=fixture(c);assert next_cid!=cid

def test_demo_decision_denies_nonfixture_and_wrong_actor(ctx,monkeypatch):
    e,c,_=ctx;assert login(c).status_code==200;cid=fixture(c);v=investigate(c,cid)
    other=TestClient(api.app);assert decide(other,cid,v).status_code==401
    monkeypatch.setenv('P05_ENABLE_FIXTURE_UI','0');assert decide(c,cid,v).status_code==403
    monkeypatch.setenv('P05_ENABLE_FIXTURE_UI','1')
    with e.lock:
        cc=e.get(cid);cc['profile']='real_infrastructure';e._save(cc)
    assert decide(c,cid,v).status_code==403
    with e.lock:
        cc=e.get(cid);cc['profile']='v3_isolated_fixture';e._save(cc)
    other_p=Principal('other-engineer','HR01')
    with pytest.raises(PermissionError):Workflow(e).demo_decide(other_p,cid,'approve',v['plan_hash'])

def test_auto_same_ui_decision_and_recovery(ctx,monkeypatch):
    e,c,tmp=ctx
    class FastMonitor(Monitor):
        def __init__(self,e,p,session):super().__init__(e,p,session,interval=.03,path=tmp,seed=2)
    monkeypatch.setattr(api,'Monitor',FastMonitor)
    assert login(c).status_code==200;assert post(c,'/api/v8/monitor/start').status_code==200
    m=api._monitor
    def pending():
        m.touch();s=m.snapshot();return s['case_result'] if s['phase']=='AWAITING APPROVAL' else None
    v=wait(pending);cid=v['id'];assert v['source']=='automatic' and detect(m.snapshot()['latest'])
    r=decide(c,cid,v);assert r.status_code==200,r.text;assert post(c,f'/api/v3/incidents/{cid}/execute',{'grant_id':r.json()['grant_id']}).json()['status']=='RESOLVED'
    wait(lambda:m.snapshot()['phase']=='RECOVERY' or m.snapshot()['case_id']!=cid)
    assert not detect(m.snapshot()['latest']) or m.snapshot()['phase']=='RECOVERY'

def test_auto_cancel_stops_monitor_and_preserves_case(ctx,monkeypatch):
    e,c,tmp=ctx
    class FastMonitor(Monitor):
        def __init__(self,e,p,session):super().__init__(e,p,session,interval=.03,path=tmp,seed=2)
    monkeypatch.setattr(api,'Monitor',FastMonitor);assert login(c).status_code==200;assert post(c,'/api/v8/monitor/start').status_code==200
    m=api._monitor;v=wait(lambda:m.snapshot()['case_result'] if m.snapshot()['phase']=='AWAITING APPROVAL' else None);cid=v['id']
    assert post(c,f'/api/v8/incidents/{cid}/cancel').status_code==200;m.thread.join(15);assert not m.thread.is_alive()
    assert e.get(cid)['cancelled'] and cid not in e.labs and any(t['event']=='cancelled' for t in e.timeline(cid))
    assert decide(c,cid,v).status_code==409

def test_shared_panel_has_no_secondary_login_or_text_only_section(ctx):
    _,c,_=ctx;html=c.get('/').text
    assert 'id="approvalPanel"' in html and html.count('id="approvalPanel"')==1
    assert 'id="approve"' in html and 'id="reject"' in html and 'id="more"' in html
    for marker in ('approverPassword','approverUser','id="assign"','id="list"','Register text-only report','Report without attached telemetry'):
        assert marker not in html
    assert 'id="investigate" class="secondary" disabled' in html

import os,importlib.util,uuid
@pytest.mark.skipif(not os.getenv('P05_TEST_POSTGRES_URL') or importlib.util.find_spec('psycopg') is None,reason='dedicated migrated PostgreSQL test database/driver not configured')
def test_demo_operator_live_postgres(monkeypatch):
    from src.engine import Engine
    op=Principal('v9-demo-'+uuid.uuid4().hex,'HR01')
    monkeypatch.setenv('P05_DEMO_LOGIN','1');monkeypatch.setenv('P05_ENABLE_FIXTURE_UI','1')
    monkeypatch.setenv('P05_USERS_JSON',json.dumps([{'id':op.user_id,'role':op.role,'token':'x'*32}]))
    e=Engine(backend='postgres',url=os.environ['P05_TEST_POSTGRES_URL']);w=Workflow(e)
    try:
        cid=w.create_fixture(op,'INC001')['id'];v=w.investigate(op,cid);assert v['status']=='PENDING APPROVAL'
        v=w.demo_decide(op,cid,'approve',v['plan_hash']);gid=v['grant_id']
        assert e.db.execute('select * from grants where id=?',(gid,)).fetchone()['actor']==op.user_id
        assert w.execute(op,cid,gid)['status']=='RESOLVED'
        assert any(x['event']=='approved' and json.loads(x['body'])['actor']==op.user_id for x in e.timeline(cid))
    finally:
        for lab in e.labs.values():lab.close()
        e.db.close()
