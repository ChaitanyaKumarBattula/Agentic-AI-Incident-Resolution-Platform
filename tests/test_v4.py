import pytest
from src.retrieval import Retrieval
from scripts.anomaly_v4 import score
from src.lab import FEATURES
import pandas as pd

def test_normal_support_score():
    b={'center':[0]*9,'scale':[1]*9};d=pd.DataFrame([[0]*9,[0,0,0,8,0,0,0,0,0]],columns=FEATURES)
    assert score(d,b).tolist()==[0,8]

def test_pgvector_scope_and_close(monkeypatch):
    from src import persistence
    monkeypatch.setenv('P05_RETRIEVAL_BACKEND','postgres');closed=[]
    class Store:
        def search(self,scope,case,vector,k):
            assert scope=='lab' and case=='a' and len(vector)==512
            return [dict(id=i,revision=1,scope='lab',case_id=c,status=s,body='pool',distance=.2) for i,c,s in [('a','a','active'),('b','b','active'),('r',None,'revoked')]]
        def close(self):closed.append(True)
    monkeypatch.setattr(persistence,'PostgresStore',Store)
    assert [d['id'] for d in Retrieval().search('pool',case_id='a')]==['a'];assert closed

def test_pgvector_failure_no_fallback(monkeypatch):
    from src import persistence
    monkeypatch.setenv('P05_RETRIEVAL_BACKEND','postgres')
    class Store:
        def search(self,*a):raise RuntimeError('offline')
        def close(self):pass
    monkeypatch.setattr(persistence,'PostgresStore',Store)
    with pytest.raises(RuntimeError):Retrieval().search('pool')
