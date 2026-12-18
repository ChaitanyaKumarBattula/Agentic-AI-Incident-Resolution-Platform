import pytest, json, io, threading, urllib.request, urllib.error
from http.server import HTTPServer
from src.stability import observe
from src.lab_service import make_handler
from src.lab_collector import collect

def healthy(): return dict(error_fraction=0,health_fail=0,work_count=0,latency_ms=.1,pool_rejections=0,allocation_refusals=0,quota_refusals=0)
def test_timed_fixture_observation():
    r=observe(healthy);assert r['fixture_probe_success'] and not r['stable'] and len(r['observations'])==3 and r['elapsed_s']>=.099

def test_observation_recurrence():
    samples=iter([healthy(),{**healthy(),'health_fail':1},healthy()]);assert not observe(lambda:next(samples))['fixture_probe_success']

def test_observation_missing_and_bounds():
    assert not observe(lambda:{})['fixture_probe_success']
    with pytest.raises(ValueError):observe(healthy,count=100)

def test_commerce_http():
    token='x'*24;ready=threading.Event();shared={}
    def run():
        with HTTPServer(('127.0.0.1',0),make_handler(token)) as server:
            shared['server']=server;ready.set();server.serve_forever()
    thread=threading.Thread(target=run,daemon=True);thread.start();assert ready.wait(3)
    server=shared['server'];base=f'http://127.0.0.1:{server.server_port}'
    try:
        with pytest.raises(urllib.error.HTTPError) as exc:urllib.request.urlopen(base+'/catalog',timeout=2)
        assert exc.value.code==401
        def opener(req,timeout):return urllib.request.urlopen(urllib.request.Request(base+req.selector,headers=dict(req.header_items())),timeout=timeout)
        rows=collect(token,cycles=2,opener=opener);assert len(rows)==6 and all(r['status']==200 for r in rows)
        with pytest.raises(urllib.error.HTTPError) as exc:urllib.request.urlopen(urllib.request.Request(base+'/catalog',data=b'{}',headers={'Authorization':'Bearer '+token}),timeout=2)
        assert exc.value.code==405
    finally:server.shutdown();thread.join(3)

def test_collector_bounds():
    with pytest.raises(ValueError):collect('x'*24,base='http://example.com')
    with pytest.raises(ValueError):collect('x'*24,cycles=100)
