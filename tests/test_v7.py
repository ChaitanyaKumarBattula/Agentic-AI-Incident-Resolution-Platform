import io,json,pytest
from src.local_reasoning import LocalProvider, configured_provider, URL

def state():return {'case_id':'private-case','description':'private description','budget':4,'evidence':[]}

def response(tool):return io.BytesIO(json.dumps({'message':{'content':json.dumps({'tool':tool})}}).encode())

def test_local_provider_request():
    def opener(req,timeout):
        assert req.full_url==URL and timeout==120
        assert b'private' not in req.data
        assert json.loads(req.data)['options']['num_predict']==40
        return response('health')
    assert LocalProvider('test-model',opener).select(state())=='health'

@pytest.mark.parametrize('tool',['shell','finish','reset_fixture'])
def test_local_provider_denies(tool):
    with pytest.raises(ValueError):LocalProvider('test',lambda *a,**k:response(tool)).select(state())

def test_local_provider_requires_opt_in(monkeypatch):
    monkeypatch.setenv('P05_REASONING_PROVIDER','local_ollama')
    with pytest.raises(PermissionError):configured_provider()

def test_local_provider_failure_not_mock():
    def fail(*a,**k):raise TimeoutError('offline')
    with pytest.raises(TimeoutError):LocalProvider('test',fail).select(state())


def test_normal_has_only_finish_after_health():
    from src.local_reasoning import allowed_tools
    s=state();s['evidence']=[{'tool':'health','observation':{'health_fail':0,'latency_ms':0.01}}]
    assert allowed_tools(s)==['finish']
    assert LocalProvider('test',lambda *a,**k:response('finish')).select(s)=='finish'

def test_fault_requires_corroboration_and_rejects_premature_finish():
    from src.local_reasoning import allowed_tools
    s=state();s['evidence']=[{'tool':'health','observation':{'pool_rejections':8,'health_fail':1}}]
    assert allowed_tools(s)==['pool']
    with pytest.raises(ValueError): LocalProvider('test',lambda *a,**k:response('finish')).select(s)
    s['evidence'].append({'tool':'pool','observation':{'pool_rejections':8}})
    assert allowed_tools(s)==['finish']

def test_multiple_signals_leave_model_choice():
    from src.local_reasoning import allowed_tools
    s=state();s['evidence']=[{'tool':'health','observation':{'pool_rejections':8,'work_count':4}}]
    assert set(allowed_tools(s))=={'pool','cpu'}
    assert LocalProvider('test',lambda *a,**k:response('cpu')).select(s)=='cpu'

@pytest.mark.parametrize('fault',['NORMAL','INC001','INC002','INC003','INC004','INC005','INC006'])
def test_constrained_provider_fixture_workflow(tmp_path,monkeypatch,fault):
    from src.engine import Engine
    from src.workflow import Workflow
    from src.security import Principal
    import src.local_reasoning as reasoning
    def opener(req,timeout):
        allowed=json.loads(req.data)['format']['properties']['tool']['enum']
        return response(allowed[0]) # simulated provider, never actual inference
    monkeypatch.setattr(reasoning,'configured_provider',lambda:LocalProvider('test',opener))
    monkeypatch.setenv('P05_USERS_JSON',json.dumps([{'id':'op','role':'HR01','token':'o'*24},{'id':'ap','role':'HR02','token':'a'*24}]))
    op=Principal('op','HR01');ap=Principal('ap','HR02');e=Engine(str(tmp_path/'db'));w=Workflow(e)
    try:
        cid=w.create_fixture(op,fault)['id'];w.assign(op,cid,'ap');c=w.investigate(op,cid)
        assert c['diagnostic_profile'].startswith('local_ollama_')
        if fault=='NORMAL': assert c['status']=='UNRESOLVED';return
        assert c['status']=='PENDING APPROVAL' and c['hypotheses'][0]['corroborated']
        c=w.decide(ap,cid,'approve',c['plan_hash']);c=w.execute(op,cid,c['grant_id'])
        assert c['status']=='RESOLVED' and not c['recovery']['stable']
    finally:
        for lab in e.labs.values():lab.close()
        e.db.close()
