"""V3 case lifecycle integration. Only isolated, explicitly labelled fixtures can be reset.
No live LLM, shell, Docker mutation, or inference of a fixture from a user's description.
"""
import time, uuid, math, os
from enum import Enum
from typing import Any
from pydantic import BaseModel, ConfigDict, Field
from src.lab import FEATURES, CLASSES
from src.agentic import Supervisor, DiagnosticTools
from src.engine import digest
from src.access import Access
from src.security import configured_users

class Role(str, Enum):
    SUP='Supervisor'; MON='AG01 Monitoring'; CLASS='AG02 Classification'; LOG='AG03 Log Analysis'
    ROOT='AG04 Root Cause'; RAG='AG05 Retrieval'; PLAN='AG06 Planning'; SEC='AG07 Security'
    APPROVE='AG08 Approval'; EXEC='AG09 Execution'; VERIFY='AG10 Verification'

class Finding(BaseModel):
    model_config=ConfigDict(extra='forbid')
    id:str=Field(default_factory=lambda:uuid.uuid4().hex)
    case_id:str
    role:Role
    task:str
    status:str
    refs:list[str]=Field(default_factory=list)
    payload:dict[str,Any]=Field(default_factory=dict)
    ts:float=Field(default_factory=time.time)
    schema_version:int=1

def record(e,c,role,task,status,payload=None,refs=()):
    f=Finding(case_id=c['id'],role=role,task=task,status=status,payload=payload or {},refs=list(refs)).model_dump(mode='json')
    c.setdefault('agent_trace',[]).append(f)
    e._event(c['id'],'agent finding',f)
    return f['id']

class Workflow:
    def __init__(self,engine):self.e=engine;self.a=Access(engine)
    def create_fixture(self,p,fault,description=None):
        if fault not in CLASSES:raise ValueError('unknown fixture')
        with self.e.lock:
            if len(self.e.labs)>=8:raise ValueError('maximum active fixture count reached; cancel or finish existing cases')
            c=self.a.create(p,description or 'Explicit isolated fixture demonstration', 'manual')
            self.e.attach_fixture(c['id'],fault)
            c=self.e.get(c['id']);c['profile']='v3_isolated_fixture';c['telemetry_source']='isolated_fixture';self.e._event(c['id'],'fixture attached',{'profile':c['profile']});self.e._save(c)
        return c
    def assign(self,p,cid,uid):
        users=configured_users()
        if not any(u['id']==uid and u['role']=='HR02' for u in users):raise PermissionError('configured approver required')
        self.a.assign(p,cid,uid)
        with self.e.lock:
            self.e._event(cid,'approver assigned',{'actor':p.user_id,'approver':uid});self.e.db.commit()
        return self.e.get(cid)
    def investigate(self,p,cid):
        if p.role!='HR01':raise PermissionError('operator required')
        with self.e.lock:
            self.a.require(p,cid);e=self.e;c=e.get(cid)
            if c['status']!='IN PROGRESS' or c.get('grant_id'):raise ValueError('invalid investigation state')
            lab=e.labs.get(cid)
            if lab is None:
                return e.investigate(cid) # missing evidence is escalated, never guessed
            try:
                return self._investigate_fixture(e,c,lab)
            except Exception as exc:
                e.db.rollback();c=e.get(cid);c['status']='ESCALATED';record(e,c,Role.SUP,'diagnostic failure','ESCALATED',{'error_type':type(exc).__name__});e._save(c);e.release_fixture(cid);return c
    def _investigate_fixture(self,e,c,lab):
            cid=c['id']
            # Initial monitoring and classification use actual fixture measurement.
            from src.local_reasoning import configured_provider
            provider=configured_provider()
            record(e,c,Role.SUP,'route','started',{'profile':'local_ollama' if provider else 'deterministic_mock'})
            raw=lab.sample();valid=all(isinstance(raw.get(k),(int,float)) and math.isfinite(raw[k]) for k in FEATURES)
            if not valid:
                c['status']='ESCALATED';record(e,c,Role.MON,'validate','invalid');e._save(c);e.release_fixture(cid);return c
            obs={k:raw[k] for k in FEATURES};eid=uuid.uuid4().hex
            c['evidence'].append({'id':eid,'observation':obs,'source':'isolated_fixture','ts':time.time()})
            record(e,c,Role.MON,'probe','complete',{'observation_ref':eid},[eid]);c['prediction']=e.models.predict(obs)
            record(e,c,Role.CLASS,'predict','complete',c['prediction'],[eid]);record(e,c,Role.LOG,'pattern counts','complete',{'error_count':raw['log_count'],'raw_logs_retained':False},[eid])
            tools=DiagnosticTools(cid,lab.sample);transport='direct_fixture'
            if os.getenv('P05_DIAGNOSTIC_TRANSPORT','direct')=='mcp':
                from src.mcp_client import MCPDiagnosticTools
                tools=MCPDiagnosticTools(cid,lab.sample);transport='mcp_stdio_snapshot'
            elif os.getenv('P05_DIAGNOSTIC_TRANSPORT','direct')!='direct':raise ValueError('unknown diagnostic transport')
            s=Supervisor(tools,provider);initial={'case_id':cid,'description':c['description'],'budget':4}
            try:
                import langgraph.graph
            except ImportError:
                out=s.run(initial)
                if provider:out['profile']='local_ollama_direct'
            else:
                out=s.graph().invoke(initial);out['profile']='local_ollama_langgraph' if provider else 'mock_langgraph'
            refs=[eid]
            for item in out['evidence']:
                k=uuid.uuid4().hex;refs.append(k);c['evidence'].append({'id':k,'source':'isolated_fixture','ts':time.time(),**item})
            c['hypotheses']=out['hypotheses'];c['diagnostic_profile']=out['profile'];c['diagnostic_transport']=transport;c['runbooks']=out['citations']
            record(e,c,Role.ROOT,'rank and check alternatives','complete',{'hypotheses':c['hypotheses'],'profile':out['profile']},refs)
            record(e,c,Role.RAG,'scoped retrieval','complete' if c['runbooks'] else 'no_match',{'citations':[d['id'] for d in c['runbooks']]},refs)
            h=c['hypotheses'];supported=h and h[0]['support']>0
            confirmed=supported and h[0]['corroborated'] and (len(h)<2 or h[0]['support']>h[1]['support'])
            c['severity']='P2' if obs['health_fail'] else 'P3' if obs['latency_ms']>1 else 'P4'
            if out['status'] in ('BUDGET_EXHAUSTED','NO_EVIDENCE') or not confirmed or not c['runbooks']:
                c['status']='ESCALATED' if out['status']!='REVIEW_REQUIRED' or supported else 'UNRESOLVED';record(e,c,Role.SUP,'stop',c['status']);e._save(c);e.release_fixture(cid);return c
            c['revision']+=1;c['plan']={'case_id':cid,'revision':c['revision'],'action':'reset_fixture','target':cid,'params':{},'policy_version':1};c['plan_hash']=digest(c['plan'])
            record(e,c,Role.PLAN,'propose fixture reset','complete',{'plan_hash':c['plan_hash'],'alternative':'escalate without change'},refs)
            record(e,c,Role.SEC,'allowlist validation','approval_required',{'action':'reset_fixture','real_mutation':False},refs)
            c['status']='PENDING APPROVAL';record(e,c,Role.APPROVE,'interrupt','waiting',{'plan_hash':c['plan_hash']});e._event(cid,'plan proposed',{'plan_hash':c['plan_hash'],'profile':out['profile']});e._save(c);return c
    def decide(self,p,cid,decision,plan_hash):
        with self.e.lock:
            self.a.require(p,cid);current=self.e.get(cid)
            if current.get('profile')=='v3_isolated_fixture' and not any(f['role']==Role.SEC.value and f['status']=='approval_required' for f in current.get('agent_trace',[])):raise PermissionError('security trace required')
            c=self.a.decide(p,cid,decision,plan_hash)
            record(self.e,c,Role.APPROVE,'human decision',decision,{'actor':p.user_id,'plan_hash':plan_hash});self.e._save(c)
            if c['status']=='REJECTED':self.e.release_fixture(cid)
            return c
    def demo_decide(self,p,cid,decision,plan_hash):
        """Duty Engineer can authorize only the isolated demo reset, with an honest actor trace."""
        with self.e.lock:
            self.a.require(p,cid);c=self.e.get(cid)
            if not any(f['role']==Role.SEC.value and f['status']=='approval_required' and f.get('case_id')==cid for f in c.get('agent_trace',[])):
                raise PermissionError('security trace required')
            c=self.e.decide(cid,p.user_id,p.role,decision,plan_hash,demo_operator=True)
            record(self.e,c,Role.APPROVE,'Duty Engineer decision',decision,{'actor':p.user_id,'plan_hash':plan_hash,'scope':'isolated demonstration only'});self.e._save(c)
            if c['status']=='REJECTED':self.e.release_fixture(cid)
            if decision=='more_info':return self.investigate(p,cid)
            return c
    def execute(self,p,cid,grant_id):
        if p.role!='HR01':raise PermissionError('operator required')
        with self.e.lock:
            self.a.require(p,cid);c=self.e.get(cid)
            if c.get('profile')!='v3_isolated_fixture' or c.get('grant_id')!=grant_id:raise PermissionError('fixture or grant mismatch')
            if not any(f['role']==Role.APPROVE.value and f['status']=='approve' and f['payload'].get('plan_hash')==c.get('plan_hash') for f in c.get('agent_trace',[])):raise PermissionError('approved plan trace required')
            c=self.e.execute(cid,grant_id)
            if 'recovery' not in c:return c
            record(self.e,c,Role.EXEC,'bounded fixture reset','complete',{'grant_id':grant_id})
            record(self.e,c,Role.VERIFY,'independent post-action probes','fixture_probe_success' if c['recovery']['fixture_probe_success'] else 'failed',c['recovery'])
            record(self.e,c,Role.SUP,'report',c['status'],{'stability_confirmed':False});self.e._save(c);self.e.release_fixture(cid);return c
