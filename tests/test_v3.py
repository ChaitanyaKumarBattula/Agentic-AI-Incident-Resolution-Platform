import json, os, pytest
from fastapi.testclient import TestClient
from src import api
from src.engine import Engine
from src.workflow import Workflow, Role
from src.lab import CLASSES
from src.security import Principal

@pytest.fixture
def context(tmp_path,monkeypatch):
    e=Engine(str(tmp_path/'db'));monkeypatch.setattr(api,'_engine',e)
    monkeypatch.setenv('P05_USERS_JSON',json.dumps([{'id':i,'role':r,'token':i*24} for i,r in [('a','HR01'),('b','HR02'),('c','HR01')]]))
    monkeypatch.setenv('P05_ENABLE_FIXTURE_UI','1')
    yield e, TestClient(api.app), Workflow(e)
    for lab in e.labs.values():lab.close()
    e.db.close()

def h(i):return {'Authorization':'Bearer '+i*24}
def post(c,path,i='a',body=None):return c.post('/api/v3/'+path,headers=h(i),json=body)

@pytest.mark.parametrize('fault',CLASSES)
def test_v3_workflow(context,fault):
    e,c,w=context
    r=post(c,'fixtures',body={'fault':fault});assert r.status_code==201;cid=r.json()['id'];path='incidents/'+cid+'/'
    assert post(c,path+'assign',body={'user_id':'b'}).status_code==200
    r=post(c,path+'investigate');assert r.status_code==200;v=r.json()
    assert c.get('/api/v1/reports/'+cid,headers=h('c')).status_code==403
    if fault=='NORMAL':assert v['status']=='UNRESOLVED';return
    assert v['status']=='PENDING APPROVAL';assert v['hypotheses'][0]['corroborated']
    payload={'decision':'approve','plan_hash':v['plan_hash']}
    assert post(c,path+'decision','a',payload).status_code==403
    assert post(c,path+'execute',body={'grant_id':'x'*32}).status_code==403
    r=post(c,path+'decision','b',payload);assert r.status_code==200;gid=r.json()['grant_id']
    assert post(c,path+'execute','b',{'grant_id':gid}).status_code==403
    r=post(c,path+'execute',body={'grant_id':gid});assert r.status_code==200;v=r.json();assert v['status']=='RESOLVED';assert v['recovery']['stable'] is False
    assert {x['role'] for x in v['agent_trace']}=={r.value for r in Role}
    assert post(c,path+'execute',body={'grant_id':gid}).status_code==403
    report=c.get('/api/v1/reports/'+cid,headers=h('a')).json();assert report['case']['id']==cid
    assert any(x['event']=='verification' for x in report['timeline'])

def test_disabled_fixture(context,monkeypatch):
    _,c,_=context;monkeypatch.delenv('P05_ENABLE_FIXTURE_UI')
    assert post(c,'fixtures',body={'fault':'INC001'}).status_code==403

def test_invalid_approver(context):
    _,c,_=context;cid=post(c,'fixtures',body={'fault':'INC001'}).json()['id']
    assert post(c,'incidents/'+cid+'/assign',body={'user_id':'c'}).status_code==403
    assert post(c,'incidents/'+cid+'/assign',body={'user_id':'unknown'}).status_code==403

def test_cancel_grant(context):
    e,c,w=context;cid=post(c,'fixtures',body={'fault':'INC001'}).json()['id'];path='incidents/'+cid+'/'
    post(c,path+'assign',body={'user_id':'b'});v=post(c,path+'investigate').json();v=post(c,path+'decision','b',{'decision':'approve','plan_hash':v['plan_hash']}).json()
    assert c.post('/api/v1/incidents/'+cid+'/cancel',headers=h('a')).status_code==202
    assert post(c,path+'execute',body={'grant_id':v['grant_id']}).status_code==403
    assert e.timeline(cid)[-1]['event']=='cancelled'

def test_manual_no_fixture(context):
    _,c,_=context;cid=c.post('/api/v1/incidents',headers=h('a'),json={'description':'INC001 pool exhaustion'}).json()['id']
    v=post(c,'incidents/'+cid+'/investigate').json();assert v['status']=='ESCALATED';assert v['evidence']==[]

def test_atomic_registration_rollback(context,monkeypatch):
    e,c,w=context
    def fail(*args):raise RuntimeError('simulated write failure')
    monkeypatch.setattr(e,'ensure_principal',fail)
    with pytest.raises(RuntimeError):w.a.create(Principal('a','HR01'),'transaction rollback')
    assert e.db.execute('select count(*) from cases').fetchone()[0]==0
    assert e.db.execute('select count(*) from events').fetchone()[0]==0

def test_restart_pending_fixture(tmp_path,monkeypatch):
    monkeypatch.setenv('P05_USERS_JSON',json.dumps([{'id':i,'role':r,'token':i*24} for i,r in [('a','HR01'),('b','HR02')]]));path=str(tmp_path/'db');e=Engine(path);w=Workflow(e);op=Principal('a','HR01');ap=Principal('b','HR02');cid=w.create_fixture(op,'INC001')['id'];w.assign(op,cid,'b');v=w.investigate(op,cid);v=w.decide(ap,cid,'approve',v['plan_hash']);gid=v['grant_id'];e.release_fixture(cid);e.db.close()
    e=Engine(path);assert e.get(cid)['status']=='ESCALATED';assert e.db.execute('select used from grants where id=?',(gid,)).fetchone()[0]==1
    with pytest.raises(PermissionError):Workflow(e).execute(op,cid,gid)
    assert e.timeline(cid)[-1]['event']=='fixture unavailable after restart';e.db.close()

def test_uncertain_execution_no_retry(context,monkeypatch):
    e,c,w=context;op=Principal('a','HR01');ap=Principal('b','HR02');cid=w.create_fixture(op,'INC001')['id'];w.assign(op,cid,'b');v=w.investigate(op,cid);v=w.decide(ap,cid,'approve',v['plan_hash']);gid=v['grant_id']
    def fail():raise RuntimeError('simulated reset failure')
    monkeypatch.setattr(e.labs[cid],'reset',fail);v=w.execute(op,cid,gid);assert v['status']=='ESCALATED';assert e.timeline(cid)[-1]['event']=='execution outcome uncertain';assert cid not in e.labs
    with pytest.raises(PermissionError):w.execute(op,cid,gid)

def test_concurrent_execution_one_intent(context):
    from concurrent.futures import ThreadPoolExecutor
    e,c,w=context;op=Principal('a','HR01');ap=Principal('b','HR02');cid=w.create_fixture(op,'INC001')['id'];w.assign(op,cid,'b');v=w.investigate(op,cid);v=w.decide(ap,cid,'approve',v['plan_hash']);gid=v['grant_id']
    def execute():
        try:return w.execute(op,cid,gid)['status']
        except PermissionError:return 'DENIED'
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:execute(),range(2)))
    assert sorted(results)==['DENIED','RESOLVED'];assert sum(x['event']=='execution intent' for x in e.timeline(cid))==1

def test_diagnostic_failure_escalates(context,monkeypatch):
    e,c,w=context;op=Principal('a','HR01');cid=w.create_fixture(op,'INC001')['id']
    def fail():raise TimeoutError('simulated read timeout')
    monkeypatch.setattr(e.labs[cid],'sample',fail);v=w.investigate(op,cid);assert v['status']=='ESCALATED';assert 'plan' not in v;assert cid not in e.labs

def test_retrieval_refinement_scope():
    from src.retrieval import Retrieval
    r=Retrieval(backend='memory');r.docs=[{'id':'a','revision':1,'scope':'lab','case_id':'a','status':'active','text':'pool connection'},{'id':'b','revision':1,'scope':'lab','status':'revoked','text':'pool connection'}]
    assert r.refined('pool',[{'cause':'connection','support':2}],case_id='b')==[]
    assert r.refined('pool',[{'cause':'connection','support':2}],case_id='a')[0]['retrieval_passes']==2

def test_conflicting_diagnosis_not_corroborated():
    from src.agentic import Supervisor,DiagnosticTools
    samples=iter([{'pool_rejections':8,'health_fail':1},{'pool_rejections':0},{'pool_rejections':0}]);v=Supervisor(DiagnosticTools('a',lambda:next(samples))).run({'case_id':'a','description':'health','budget':4});assert len(v['evidence'])==3;assert not v['hypotheses'][0]['corroborated']

def test_identity_preflight_rejects_short(context,monkeypatch):
    from src.security import configured_users
    monkeypatch.delenv('P05_USERS_JSON');monkeypatch.setenv('P05_OPERATOR_TOKEN','short');monkeypatch.setenv('P05_APPROVER_TOKEN','short2')
    with pytest.raises(ValueError):configured_users()

def test_postgres_sql_mapping():
    from src.postgres_runtime import translate
    sql,args=translate('update cases set state=?,body=? where id=?',('RESOLVED','{"revision":1}','x'))
    assert sql.count('%s')==len(args)==4 and 'jsonb' in sql
    with pytest.raises(ValueError):translate('DROP TABLE cases')

import importlib.util
@pytest.mark.skipif(importlib.util.find_spec('mcp') is None,reason='MCP unavailable')
def test_v3_actual_mcp_snapshot():
    import asyncio
    from src.mcp_client import MCPDiagnosticTools,diagnostic
    from src.lab import Lab
    lab=Lab();lab.inject('INC001')
    try:
        assert MCPDiagnosticTools('case-a',lab.sample).call('case-a','pool')['pool_rejections']==8
        with pytest.raises(Exception):asyncio.run(diagnostic('case-a','health',request_case_id='case-b'))
    finally:lab.close()

@pytest.mark.skipif(not os.getenv('P05_TEST_POSTGRES_URL') or importlib.util.find_spec('psycopg') is None,reason='dedicated migrated PostgreSQL test database/driver not configured')
def test_v3_live_postgres(monkeypatch):
    # Explicit opt-in, disposable database only. Adds a uniquely identified test case/audit record.
    import uuid
    op=Principal('test-op-'+uuid.uuid4().hex,'HR01');ap=Principal('test-ap-'+uuid.uuid4().hex,'HR02')
    monkeypatch.setenv('P05_USERS_JSON',json.dumps([{'id':op.user_id,'role':op.role,'token':'a'*24},{'id':ap.user_id,'role':ap.role,'token':'b'*24}]))
    e=Engine(backend='postgres',url=os.environ['P05_TEST_POSTGRES_URL']);w=Workflow(e)
    try:
        cid=w.create_fixture(op,'INC001')['id'];w.assign(op,cid,ap.user_id);v=w.investigate(op,cid);assert v['status']=='PENDING APPROVAL';v=w.decide(ap,cid,'approve',v['plan_hash']);v=w.execute(op,cid,v['grant_id']);assert v['status']=='RESOLVED';assert any(t['event']=='verification' for t in e.timeline(cid))
    finally:
        for lab in e.labs.values():lab.close()
        e.db.close()
    e=Engine(backend='postgres',url=os.environ['P05_TEST_POSTGRES_URL'])
    try:assert e.get(cid)['status']=='RESOLVED'
    finally:e.db.close()
