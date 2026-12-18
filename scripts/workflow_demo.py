"""End-to-end isolated fixture receipts, no real service changes."""
import json, os, tempfile, time
from pathlib import Path
from src.engine import Engine
from src.workflow import Workflow
from src.security import Principal
from src.lab import CLASSES

def main():
    # Dedicated temporary local identities for this standalone harness only.
    import secrets
    os.environ['P05_USERS_JSON']=json.dumps([{'id':'demo-op','role':'HR01','token':secrets.token_hex(24)},{'id':'demo-approver','role':'HR02','token':secrets.token_hex(24)}])
    op=Principal('demo-op','HR01');approver=Principal('demo-approver','HR02');results=[]
    with tempfile.TemporaryDirectory() as directory:
        e=Engine(str(Path(directory)/'control.sqlite'));w=Workflow(e)
        try:
            for fault in CLASSES:
                start=time.monotonic();c=w.create_fixture(op,fault);cid=c['id'];w.assign(op,cid,approver.user_id);c=w.investigate(op,cid)
                if fault!='NORMAL':
                    assert c['status']=='PENDING APPROVAL',(fault,c['status'],c['hypotheses'])
                    c=w.decide(approver,cid,'approve',c['plan_hash']);c=w.execute(op,cid,c['grant_id']);assert c['status']=='RESOLVED' and not c['recovery']['stable']
                else:assert c['status']=='UNRESOLVED',(fault,c['status'])
                results.append({'fixture_truth_harness_only':fault,'elapsed_s':time.monotonic()-start,'case':c,'timeline':e.timeline(cid)})
        finally:
            for lab in e.labs.values():lab.close()
            e.db.close()
    Path('reports/v3-workflow.json').write_text(json.dumps(results,indent=2));print([(x['fixture_truth_harness_only'],x['case']['status']) for x in results])
if __name__=='__main__':main()
