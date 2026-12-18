"""Reproduce one configured-interval monitoring cycle segment in a disposable test ledger.
Test principals approve fixture-only reset; this is not real human approval evidence.
"""
import csv, json, os, shutil, tempfile, time
from pathlib import Path
from datetime import datetime
from src.engine import Engine
from src.monitoring import Monitor, detect, FIELDS
from src.security import Principal
from src.workflow import Workflow

def main():
    os.environ.update(P05_STORE='sqlite',P05_RETRIEVAL_BACKEND='memory',P05_REASONING_PROVIDER='mock',P05_DIAGNOSTIC_TRANSPORT='direct',P05_USERS_JSON=json.dumps([{'id':'test-duty','role':'HR01','token':'o'*32},{'id':'test-approver','role':'HR02','token':'a'*32}]))
    os.environ.pop('P05_ALLOW_LOCAL_LLM',None)
    with tempfile.TemporaryDirectory() as tmp:
        e=Engine(str(Path(tmp)/'ledger.sqlite'));p=Principal('test-duty','HR01');a=Principal('test-approver','HR02');w=Workflow(e);m=Monitor(e,p,'timing-demo',path=tmp,seed=8)
        def wait(predicate,timeout=None):
            timeout=timeout if timeout is not None else max(25, 8*m.interval+10)
            end=time.monotonic()+timeout
            while time.monotonic()<end:
                m.touch();s=m.snapshot()
                if predicate(s):return s
                time.sleep(.05)
            raise RuntimeError('Monitor demo timed out')
        m.start()
        try:
            s=wait(lambda s:s['phase']=='AWAITING APPROVAL');c=s['case_result'];assert c['status']=='PENDING APPROVAL' and c['source']=='automatic'
            n=s['rows'];s=wait(lambda s:s['rows']>n);assert s['case_id']==c['id'] and detect(s['latest'])
            w.assign(p,c['id'],a.user_id);v=w.decide(a,c['id'],'approve',c['plan_hash']);assert w.execute(p,c['id'],v['grant_id'])['status']=='RESOLVED'
            wait(lambda s:s['phase']=='MONITORING' and s['case_id'] is None)
        finally:m.stop();m.thread.join(20)
        assert not m.thread.is_alive()
        rows=list(csv.DictReader(m.path.open(encoding='utf-8')));assert list(rows[0])==list(FIELDS)
        numeric=lambda r:{**r,**{k:float(r[k]) for k in ('db_pool_pct','cpu_pct','memory_pct','query_ms','disk_pct')}}
        health=[not detect(numeric(r)) for r in rows]
        first_bad=health.index(False);assert first_bad in (2,3) and all(health[-3:])
        delta=[(datetime.fromisoformat(b['timestamp'])-datetime.fromisoformat(a['timestamp'])).total_seconds() for a,b in zip(rows,rows[1:])];assert all(max(0,m.interval-1)<=x<=m.interval+2 for x in delta),delta
        shutil.copyfile(m.path,'reports/current-health-sample.csv')
        report={'profile':'synthetic_health_telemetry_mock_fixture_test','interval_s':m.interval,'rows':len(rows),'initial_healthy':first_bad,'unhealthy':health.count(False),'post_reset_healthy':3,'spacing_seconds':delta,'source':c['source'],'final_case_status':e.get(c['id'])['status'],'approval':'test principals, fixture only','operational_stability':False}
        Path('reports/current-health-timing.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));e.db.close()
if __name__=='__main__':main()
