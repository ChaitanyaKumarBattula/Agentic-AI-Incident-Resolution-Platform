import pytest,time,json,hashlib
from src.engine import Engine,digest
from src.lab import CLASSES
from src.models import Models
from src.retrieval import Retrieval
from src import api
from fastapi.testclient import TestClient
@pytest.fixture
def eng(tmp_path):
 e=Engine(str(tmp_path/'db'));yield e
 for lab in e.labs.values():lab.close()
 e.db.close()
def planned(e,f='INC001'):
 c=e.create('test');e.attach_fixture(c['id'],f);return e.investigate(c['id'])
@pytest.mark.parametrize('fault',CLASSES[1:])
def test_fixture_recovery(eng,fault):
 c=planned(eng,fault);assert c['status']=='PENDING APPROVAL';cid=c['id'];c=eng.decide(cid,'human','HR02','approve',c['plan_hash']);c=eng.execute(cid,c['grant_id']);assert c['status']=='RESOLVED';assert not c['recovery']['stable'];assert c['recovery']['fixture_probe_success'];assert len(eng.timeline(cid))==5

def test_no_grant(eng):
 c=planned(eng);with_error=lambda:eng.execute(c['id'],'missing')
 with pytest.raises(PermissionError):with_error()
 assert eng.labs[c['id']].health()['error_fraction']>0

def test_wrong_role(eng):
 c=planned(eng)
 with pytest.raises(PermissionError):eng.decide(c['id'],'agent','AG06','approve',c['plan_hash'])

def test_wrong_hash(eng):
 c=planned(eng)
 with pytest.raises(ValueError):eng.decide(c['id'],'human','HR02','approve','wrong')

def test_rejection(eng):
 c=planned(eng);c=eng.decide(c['id'],'human','HR02','reject',c['plan_hash']);assert c['status']=='REJECTED'
 with pytest.raises(PermissionError):eng.execute(c['id'],'none')

def test_expiry(eng):
 c=planned(eng);c=eng.decide(c['id'],'human','HR02','approve',c['plan_hash'],ttl=.001);time.sleep(.01)
 with pytest.raises(PermissionError):eng.execute(c['id'],c['grant_id'])

def test_replay(eng):
 c=planned(eng);c=eng.decide(c['id'],'human','HR02','approve',c['plan_hash']);eng.execute(c['id'],c['grant_id'])
 with pytest.raises(PermissionError):eng.execute(c['id'],c['grant_id'])

def test_cross_case(eng):
 a=planned(eng);b=planned(eng);a=eng.decide(a['id'],'human','HR02','approve',a['plan_hash']);b=eng.decide(b['id'],'human','HR02','approve',b['plan_hash'])
 with pytest.raises(PermissionError):eng.execute(b['id'],a['grant_id'])

def test_tamper(eng):
 c=planned(eng);c=eng.decide(c['id'],'human','HR02','approve',c['plan_hash']);c['plan']['action']='shell';eng._save(c)
 with pytest.raises(PermissionError):eng.execute(c['id'],c['grant_id'])

def test_cancel(eng):
 c=planned(eng);c=eng.decide(c['id'],'human','HR02','approve',c['plan_hash']);eng.cancel(c['id'])
 with pytest.raises(PermissionError):eng.execute(c['id'],c['grant_id'])

def test_dedup(eng):assert eng.create('a','external','key')['id']==eng.create('b','external','key')['id']
def test_no_evidence(eng):assert eng.investigate(eng.create('test')['id'])['status']=='ESCALATED'
def test_normal(eng):assert planned(eng,'NORMAL')['status']=='UNRESOLVED'
def test_scope():assert Retrieval().search('pool',scope='other')==[]
def test_retrieval():assert Retrieval().search('connection pool')[0]['id'].startswith('RB01')
def test_api(eng,monkeypatch):
 monkeypatch.setattr(api,'_engine',eng);monkeypatch.setenv('P05_OPERATOR_TOKEN','a'*24);monkeypatch.setenv('P05_APPROVER_TOKEN','b'*24);client=TestClient(api.app);h={'Authorization':'Bearer '+'a'*24};assert client.get('/api/v1/incidents/no').status_code==401
 r=client.post('/api/v1/incidents',json={'description':'slow'},headers=h);assert r.status_code==201;cid=r.json()['id'];assert client.get('/api/v1/reports/'+cid,headers=h).status_code==200;assert client.post('/api/v1/incidents',json={'description':'x','fault':'INC001'},headers=h).status_code==422
 assert client.post('/api/v1/approvals/'+cid+'/decision',json={'decision':'approve','plan_hash':'a'*64},headers=h).status_code==403
