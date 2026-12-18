"""Actual local inference acceptance probe. No mock fallback; isolated fixtures only."""
import json, os, tempfile, secrets, time
from pathlib import Path
from src.engine import Engine
from src.workflow import Workflow
from src.security import Principal
from src.lab import CLASSES

def main():
    os.environ.update(P05_REASONING_PROVIDER='local_ollama',P05_ALLOW_LOCAL_LLM='1',P05_STORE='sqlite',P05_RETRIEVAL_BACKEND='memory',P05_DIAGNOSTIC_TRANSPORT='direct')
    os.environ.setdefault('P05_LOCAL_MODEL','qwen2.5:1.5b')
    os.environ['P05_USERS_JSON']=json.dumps([{'id':'demo-op','role':'HR01','token':secrets.token_hex(24)},{'id':'demo-approver','role':'HR02','token':secrets.token_hex(24)}])
    op=Principal('demo-op','HR01'); ap=Principal('demo-approver','HR02'); results=[]
    report=Path('reports/local-llm-verification.json')
    with tempfile.TemporaryDirectory() as directory:
        e=Engine(str(Path(directory)/'control.sqlite')); w=Workflow(e)
        try:
            for fault in CLASSES:
                start=time.monotonic(); row={'fixture_truth':fault}; cid=None
                try:
                    c=w.create_fixture(op,fault);cid=c['id'];w.assign(op,cid,ap.user_id);c=w.investigate(op,cid)
                    row['investigation_status']=c['status']
                    if fault!='NORMAL' and c['status']=='PENDING APPROVAL':
                        c=w.decide(ap,cid,'approve',c['plan_hash']);c=w.execute(op,cid,c['grant_id'])
                    row.update(status=c['status'],profile=c.get('diagnostic_profile'),trace=c.get('agent_trace',[]),hypotheses=c.get('hypotheses',[]))
                    row['pass']=c['status']==('UNRESOLVED' if fault=='NORMAL' else 'RESOLVED') and str(c.get('diagnostic_profile','')).startswith('local_ollama_')
                except Exception as exc:
                    row.update(status='ERROR',error_type=type(exc).__name__,**{'pass':False})
                finally:
                    if cid: e.release_fixture(cid)
                row['elapsed_s']=round(time.monotonic()-start,3);results.append(row)
                report.write_text(json.dumps(results,indent=2),encoding='utf-8')
                errors=[f.get('payload',{}) for f in row.get('trace',[]) if f.get('status')=='ESCALATED']
                print(f"{fault}: {row['status']} | {row.get('profile')} | {'PASS' if row['pass'] else 'FAIL'} | {errors or row.get('error_type','')}",flush=True)
        finally:
            for lab in e.labs.values():lab.close()
            e.db.close()
    print(f"Passed {sum(r['pass'] for r in results)}/{len(results)}; report: {report}")
    return 0 if all(r['pass'] for r in results) else 1
if __name__=='__main__':raise SystemExit(main())
