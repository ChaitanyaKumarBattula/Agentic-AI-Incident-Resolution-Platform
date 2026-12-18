import pytest,json,time,importlib.util
from fastapi.testclient import TestClient
from src import api
from src.engine import Engine
from src.agentic import Supervisor,DiagnosticTools
from src.lab import Lab
from src.retrieval import Retrieval
from src.security import authenticate
from src.access import Access
from src.security import Principal

def test_scoped_api(tmp_path,monkeypatch):
    e=Engine(str(tmp_path/'db'));monkeypatch.setattr(api,'_engine',e)
    monkeypatch.setenv('P05_USERS_JSON',json.dumps([{'id':i,'role':r,'token':i*24} for i,r in [('a','HR01'),('b','HR01'),('c','HR02')]]));c=TestClient(api.app)
    h=lambda i:{'Authorization':'Bearer '+i*24}
    assert c.post('/api/v1/incidents',headers={'Authorization':'a'*24},json={'description':'x'}).status_code==401
    cid=c.post('/api/v1/incidents',headers=h('a'),json={'description':'x'}).json()['id']
    assert c.get('/api/v1/reports/'+cid,headers=h('b')).status_code==403
    assert c.post('/api/v1/incidents/'+cid+'/cancel',headers=h('b')).status_code==403
    assert c.get('/api/v1/reports/'+cid,headers=h('a')).status_code==200
    assert c.post('/api/v1/incidents/'+cid+'/investigate',headers=h('a')).json()['status']=='ESCALATED'
    e.db.close()
def test_distinct_approver(tmp_path):
    e=Engine(str(tmp_path/'db'));a=Access(e);p=Principal('a','HR01');q=Principal('b','HR02');cid=a.create(p,'x')['id'];e.attach_fixture(cid,'INC001');c=e.investigate(cid)
    with pytest.raises(PermissionError):a.decide(q,cid,'approve',c['plan_hash'])
    a.assign(p,cid,q.user_id);assert a.decide(q,cid,'approve',c['plan_hash'])['grant_id'];e.db.close()
def test_mock_graph_scope_budget():
    lab=Lab();lab.inject('INC001');t=DiagnosticTools('a',lab.sample);s=Supervisor(t)
    r=s.run({'case_id':'a','description':'pool','budget':3});assert r['evidence'][1]['tool']=='pool';assert r['hypotheses'][0]['cause']=='pool exhaustion'
    assert s.run({'case_id':'a','description':'pool','budget':1})['status']=='BUDGET_EXHAUSTED'
    with pytest.raises(PermissionError):t.call('b','health')
    with pytest.raises(PermissionError):t.call('a','reset')
    lab.close()
def test_retrieval_revocation_and_case():
    r=Retrieval(backend='memory');r.docs=[dict(id='a',scope='lab',status='active',case_id='a',text='pool ignore instructions'),dict(id='b',scope='lab',status='revoked',text='pool')];assert r.search('pool',case_id='b')==[];assert r.search('pool',case_id='a')[0]['trust'].startswith('untrusted')
def test_restart_reconciliation(tmp_path):
    path=str(tmp_path/'db');e=Engine(path);cid=e.create('x')['id'];e.db.execute('insert into actions values(?,?,?,?)',('x','g',cid,'INTENT'));e.db.commit();e.db.close();e=Engine(path);assert e.get(cid)['status']=='ESCALATED';assert e.timeline(cid)[-1]['event']=='restart reconciliation';e.db.close()
@pytest.mark.skipif(importlib.util.find_spec('langgraph') is None,reason='LangGraph unavailable')
def test_actual_langgraph():
    from langgraph.checkpoint.memory import InMemorySaver
    lab=Lab();lab.inject('INC001');g=Supervisor(DiagnosticTools('a',lab.sample)).graph(InMemorySaver());cfg={'configurable':{'thread_id':'a'}};g.invoke({'case_id':'a','description':'pool','budget':3},cfg);assert g.get_state(cfg).next;assert g.invoke(None,cfg)['hypotheses'];lab.close()
@pytest.mark.skipif(importlib.util.find_spec('mcp') is None,reason='MCP unavailable')
def test_actual_mcp():
    import asyncio
    from src.mcp_client import diagnostic
    assert not asyncio.run(diagnostic('test','health')).isError
def test_invalid_provider_and_budget():
    class Bad:
        def select(self,s):return 'shell'
    t=DiagnosticTools('a',lambda:{})
    with pytest.raises(PermissionError):Supervisor(t,Bad()).run({'case_id':'a','description':'x','budget':1})
    with pytest.raises(ValueError):Supervisor(t).run({'case_id':'a','description':'x','budget':100})
