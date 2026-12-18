"""Offline deterministic workflow prototype. No real LLM or infrastructure writes.
SQLite persistence is a deliberate prototype fallback, not PostgreSQL/LangGraph conformance.
"""
import sqlite3,json,uuid,time,hashlib,threading,math
from src.lab import Lab,CLASSES
from src.retrieval import Retrieval
from src.models import Models

def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'))
def digest(v):return hashlib.sha256(canonical(v).encode()).hexdigest()
class Engine:
 def __init__(self,path='reports/control.sqlite',origin='supplied',backend='sqlite',url=None):
  self.lock=threading.RLock();self.models=Models(origin);self.retrieval=Retrieval();self.labs={};self.backend=backend
  if backend=='postgres':
   from src.postgres_runtime import PostgresConnection
   self.db=PostgresConnection(url)
  elif backend=='sqlite':
   self.db=sqlite3.connect(path,check_same_thread=False);self.db.row_factory=sqlite3.Row
   self.db.executescript('''create table if not exists cases(id text primary key,state text not null,source_key text unique,body text not null);
create table if not exists events(seq integer primary key autoincrement,case_id text,ts real,event text,body text);
create table if not exists grants(id text primary key,case_id text,plan_hash text,actor text,expiry real,used integer default 0);
create table if not exists actions(id text primary key,grant_id text unique,case_id text,status text);
create table if not exists principals(id text primary key,role text not null);
create table if not exists case_acl(case_id text,user_id text,primary key(case_id,user_id));''');self.db.commit()
  else:raise ValueError('unsupported persistence backend')
  for r in self.db.execute("select id,case_id from actions where status='INTENT'").fetchall():
   c=self.get(r['case_id']);c['status']='ESCALATED';self.db.execute("update actions set status='UNVERIFIED' where id=?",(r['id'],));self._event(c['id'],'restart reconciliation',{'action_id':r['id']});self._save(c)
  # Process-local fixture state cannot be recovered after restart. Revoke stale approvals.
  for r in self.db.execute("select id from cases where state in ('IN PROGRESS','PENDING APPROVAL')").fetchall():
   c=self.get(r['id'])
   if c.get('profile')=='v3_isolated_fixture':
    self.db.execute('update grants set used=1 where case_id=?',(c['id'],));c['status']='ESCALATED';self._event(c['id'],'fixture unavailable after restart',{});self._save(c)
 def _event(self,c,event,data): self.db.execute('insert into events(case_id,ts,event,body) values(?,?,?,?)',(c,time.time(),event,canonical(data)))
 def _save(self,c):self.db.execute('update cases set state=?,body=? where id=?',(c['status'],canonical(c),c['id']));self.db.commit()
 def get(self,cid):
  with self.lock:
   r=self.db.execute('select body from cases where id=?',(cid,)).fetchone()
   if not r:raise KeyError(cid)
   return r[0] if isinstance(r[0],dict) else json.loads(r[0])
 def create(self,description,source='manual',source_key=None,owner_id=None):
  if source not in ('manual','automatic','external') or not description or len(description)>1000:raise ValueError('invalid alert')
  with self.lock:
   if source_key:
    r=self.db.execute('select id from cases where source_key=?',(source_key,)).fetchone()
    if r:return self.get(r[0])
   c={'id':uuid.uuid4().hex,'description':description,'source':source,'status':'IN PROGRESS','severity':'P4','revision':0,'profile':'offline_fixture','evidence':[]}
   try:
    self.db.execute('insert into cases values(?,?,?,?)',(c['id'],c['status'],source_key,canonical(c)))
    self._event(c['id'],'registered',{'source':source})
    if owner_id:
     self.ensure_principal(owner_id,'HR01');self.db.execute('insert or ignore into case_acl values(?,?)',(c['id'],owner_id))
     if self.backend=='postgres':self.db.execute('update cases set owner_id=? where id=?',(owner_id,c['id']))
    self.db.commit()
   except Exception:self.db.rollback();raise
   return c
 def ensure_principal(self,uid,role):
  self.db.execute('insert or ignore into principals values(?,?)',(uid,role))
  if self.db.execute('select role from principals where id=?',(uid,)).fetchone()[0]!=role:raise PermissionError('identity role changed')
 def release_fixture(self,cid):
  with self.lock:
   lab=self.labs.pop(cid,None)
   if lab:lab.close()
 def attach_fixture(self,cid,fault):
  # Explicit isolated CLI/test harness; V3 UI entry is opt-in, never an agent tool.
  with self.lock:
   c=self.get(cid)
   if c['revision'] or c['status']!='IN PROGRESS' or cid in self.labs:raise ValueError('fixture already started')
   if fault not in CLASSES:raise ValueError('unknown fault')
   lab=Lab();lab.inject(fault);self.labs[cid]=lab
 def investigate(self,cid):
  with self.lock:
   c=self.get(cid)
   if c['status']!='IN PROGRESS':raise ValueError('invalid state')
   lab=self.labs.get(cid)
   if not lab:c['status']='ESCALATED';self._event(cid,'no live evidence',{});self._save(c);return c
   o=lab.sample(); p=self.models.predict(o); evidence={'id':uuid.uuid4().hex,'observation':o};c['evidence'].append(evidence);c['prediction']=p;c['severity']='P2' if o['health_fail'] else 'P3' if o['latency_ms']>1 else 'P4'
   # Deterministic evidence ranking, not LLM. Rules consume observations, never fixture label.
   hypotheses=[('pool exhaustion',o['pool_rejections']),('CPU work',o['work_count']),('memory pressure',o['allocation_refusals']),('storage quota',o['quota_refusals']),('service failure',int(o['health_fail'] and not(o['pool_rejections'] or o['allocation_refusals'] or o['quota_refusals']))),('slow query',int(o['latency_ms']>1 and not o['work_count']))];hypotheses.sort(key=lambda x:-x[1]);c['hypotheses']=[{'cause':n,'support':v,'evidence_id':evidence['id']} for n,v in hypotheses];c['runbooks']=self.retrieval.search(' '.join(o['logs'])+' '+hypotheses[0][0]);
   if not hypotheses[0][1]:c['status']='UNRESOLVED';self._event(cid,'no supported fault',{});self._save(c);return c
   c['revision']+=1;c['plan']={'case_id':cid,'revision':c['revision'],'action':'reset_fixture','target':cid,'params':{},'policy_version':1};c['plan_hash']=digest(c['plan']);c['status']='PENDING APPROVAL';self._event(cid,'plan proposed',{'plan_hash':c['plan_hash'],'profile':'deterministic'});self._save(c);return c
 def decide(self,cid,actor,role,decision,plan_hash,ttl=300,*,demo_operator=False):
  with self.lock:
   c=self.get(cid)
   if not actor:raise PermissionError('approver required')
   if demo_operator:
    # Only the explicitly enabled, isolated simulator may use operator self-authorization.
    import os
    plan=c.get('plan',{})
    if role!='HR01' or os.getenv('P05_DEMO_LOGIN')!='1' or os.getenv('P05_ENABLE_FIXTURE_UI')!='1' or c.get('profile')!='v3_isolated_fixture' or cid not in self.labs or plan!={'case_id':cid,'revision':c['revision'],'action':'reset_fixture','target':cid,'params':{},'policy_version':1} or digest(plan)!=plan_hash:raise PermissionError('demo fixture authorization denied')
    from src.access import Access
    from src.security import Principal
    Access(self).require(Principal(actor,role),cid)
   elif role!='HR02':raise PermissionError('approver required')
   if c['status']!='PENDING APPROVAL' or plan_hash!=c.get('plan_hash'):raise ValueError('stale plan')
   if decision not in ('approve','reject','more_info') or not 0<ttl<=300:raise ValueError('invalid decision')
   if decision!='approve':c['status']='REJECTED' if decision=='reject' else 'IN PROGRESS';self._event(cid,decision,{'actor':actor});self._save(c);return c
   try:
    gid=uuid.uuid4().hex;self.ensure_principal(actor,role);self.db.execute('insert into grants values(?,?,?,?,?,0)',(gid,cid,plan_hash,actor,time.time()+ttl));c['grant_id']=gid;c['status']='IN PROGRESS';self._event(cid,'approved',{'actor':actor,'grant_id':gid});self._save(c);return c
   except Exception:self.db.rollback();raise
 def execute(self,cid,grant_id):
  with self.lock:
   c=self.get(cid);plan=c.get('plan',{});lab=self.labs.get(cid)
   # Validate exact allowlist and grant before touching even a fixture.
   if not lab or c['status']!='IN PROGRESS' or plan!={'case_id':cid,'revision':c['revision'],'action':'reset_fixture','target':cid,'params':{},'policy_version':1} or digest(plan)!=c.get('plan_hash'):raise PermissionError('policy denied')
   try:
    self.db.execute('begin immediate');g=self.db.execute('select * from grants where id=?',(grant_id,)).fetchone()
    if not g or g['used'] or g['expiry']<=time.time() or g['case_id']!=cid or g['plan_hash']!=digest(plan):raise PermissionError('invalid grant')
    self.db.execute('update grants set used=1 where id=?',(grant_id,));self.db.execute('insert into actions values(?,?,?,?)',(digest(plan),grant_id,cid,'INTENT'));self._event(cid,'execution intent',{'grant':grant_id});self.db.commit()
   except Exception:self.db.rollback();raise
   # No blind retry after intent, even if interrupted. Only resets process-local fixture.
   try:
    from src.stability import observe
    lab.reset(); c['recovery']=observe(lab.health);healthy=c['recovery']['fixture_probe_success'];c['status']='RESOLVED' if healthy else 'UNRESOLVED';self.db.execute('update actions set status=? where id=?',('VERIFIED' if healthy else 'UNVERIFIED',digest(plan)));self._event(cid,'verification',c['recovery']);self._save(c);return c
   except Exception as exc:
    self.db.rollback();c=self.get(cid);c['status']='ESCALATED';self.db.execute('update actions set status=? where id=?',('UNVERIFIED',digest(plan)));self._event(cid,'execution outcome uncertain',{'error_type':type(exc).__name__,'retry':False});self._save(c)
    if c.get('profile')=='v3_isolated_fixture':self.release_fixture(cid)
    return c
 def cancel(self,cid):
  with self.lock:
   c=self.get(cid)
   if c.get('cancelled'):return c
   if c['status']=='RESOLVED':raise ValueError('closed')
   self.db.execute('update grants set used=1 where case_id=?',(cid,));c['status']='ESCALATED';c['cancelled']=True;self._event(cid,'cancelled',{});self._save(c)
   if c.get('profile')=='v3_isolated_fixture':self.release_fixture(cid)
   return c
 def timeline(self,cid):
  with self.lock:
   self.get(cid);return [dict(r) for r in self.db.execute('select * from events where case_id=? order by seq',(cid,))]
