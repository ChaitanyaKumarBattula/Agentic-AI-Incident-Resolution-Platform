"""Two-second synthetic telemetry; independent threshold detection and shared fixture.
The health percentages are simulated, not host metrics. One monitor per server.
"""
import csv, random, threading, time, uuid
from datetime import datetime, timezone
from pathlib import Path
from src.lab import Lab, CLASSES
from src.access import Access
from src.workflow import Workflow

FIELDS=('timestamp','db_pool_pct','cpu_pct','memory_pct','service_health','query_ms','disk_pct')
THRESHOLDS={'db_pool_pct':90,'cpu_pct':90,'memory_pct':90,'query_ms':500,'disk_pct':90}

def detect(row):
    """Reads only the public seven-column row, never simulator truth."""
    hits=[k for k,v in THRESHOLDS.items() if row[k]>=v]
    if row['service_health']!='UP': hits.append('service_health')
    return hits

class SharedLab:
    """Monitor owns lifetime; engine release does not destroy the shared workload."""
    def __init__(self): self.lab=Lab(); self.lock=threading.RLock()
    def sample(self):
        with self.lock:return self.lab.sample()
    health=sample
    def inject(self,fault):
        with self.lock:self.lab.inject(fault)
    def reset(self):
        with self.lock:self.lab.reset()
    def close(self):pass
    def dispose(self):
        with self.lock:self.lab.close()

class Simulator:
    def __init__(self,seed=None):
        self.rng=random.Random(seed); self.lab=SharedLab(); self.order=[]; self.last_order=[]; self.cycle=0; self.fault=None; self.remaining=0; self.next_cycle(); self.healthy_gap()
    def next_cycle(self):
        old=self.last_order[:]; self.order=CLASSES[1:].copy(); self.rng.shuffle(self.order)
        if self.order==old:self.order=self.order[1:]+self.order[:1]
        self.last_order=self.order[:]; self.cycle+=1
    def healthy_gap(self):self.remaining=self.rng.randint(2,3)
    def introduce(self):
        if not self.order:self.next_cycle()
        self.fault=self.order.pop(0); self.lab.inject(self.fault)
    def recovered(self):self.fault=None;self.healthy_gap()
    def next_reading(self,allow_new_fault):
        if allow_new_fault and self.fault is None:
            if self.remaining>0:self.remaining-=1
            else:self.introduce()
        return self.row()
    def row(self):
        o=self.lab.sample();r=self.rng
        # Translate actual fixture counters into illustrative health readings; no fault label exposed.
        return dict(timestamp=datetime.now(timezone.utc).isoformat(timespec='seconds'),
            db_pool_pct=r.randint(96,100) if o['pool_rejections'] else r.randint(30,55),
            cpu_pct=r.randint(94,100) if o['work_count'] else r.randint(25,55),
            memory_pct=r.randint(94,100) if o['allocation_refusals'] else r.randint(40,65),
            service_health='DOWN' if o['health_fail'] and not(o['pool_rejections'] or o['allocation_refusals'] or o['quota_refusals']) else 'UP',
            query_ms=r.randint(700,1100) if o['latency_ms']>1 and not o['work_count'] else r.randint(80,160),
            disk_pct=r.randint(94,100) if o['quota_refusals'] else r.randint(45,65))

class Monitor:
    def __init__(self,e,p,session,interval=5,path=None,seed=None):
        self.e=e;self.p=p;self.session=session;self.interval=interval;self.sim=Simulator(seed);self.id=uuid.uuid4().hex
        self.path=Path(path or 'reports/health_telemetry')/f'{self.id}.csv'; self.path.parent.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock();self.stop_event=threading.Event();self.heartbeat=time.monotonic();self.case_id=None;self.latest=None;self.history=[];self.phase='MONITORING';self.error=None;self.job=None;self.result=None;self.timeline=[];self.recovery_count=0;self.recovery_attempts=0;self.count=0
        self.thread=threading.Thread(target=self.run,daemon=True,name='health-monitor')
    def start(self):self.thread.start()
    def snapshot(self):
        with self.lock:return {'id':self.id,'phase':self.phase,'latest':self.latest,'history':list(self.history),'case_id':self.case_id,'case_result':self.result,'timeline':list(self.timeline),'cycle':self.sim.cycle,'rows':self.count,'error':self.error,'interval_s':self.interval,'thresholds':THRESHOLDS,'source':'synthetic_health_telemetry','running':not self.stop_event.is_set()}
    def touch(self):self.heartbeat=time.monotonic()
    def stop(self):self.stop_event.set()
    def investigate(self,hits,row):
        try:
            with self.e.lock:
                if self.stop_event.is_set():return
                c=Access(self.e).create(self.p,'Automatic threshold alert: '+', '.join(hits),'automatic',self.id+':'+str(self.count))
                cid=c['id'];self.e.labs[cid]=self.sim.lab;c['profile']='v3_isolated_fixture';c['telemetry_source']='synthetic_health_telemetry';c['detection_observation']=row
                self.e._event(cid,'automatic threshold detection',{'metrics':hits,'observation':row});self.e._save(c)
                with self.lock:self.case_id=cid;self.timeline=self.e.timeline(cid)
            if not self.stop_event.is_set():
                c=Workflow(self.e).investigate(self.p,cid)
                with self.e.lock:timeline=self.e.timeline(cid)
                with self.lock:self.result=c;self.timeline=timeline
        except Exception as exc:
            with self.lock:self.error=type(exc).__name__;self.phase='ESCALATED'
    def tick(self):
        # Never block the two-second collector on LLM/DB lock. Only inspect ledger when available.
        if self.case_id and self.e.lock.acquire(blocking=False):
            try:
                c=self.e.get(self.case_id)
                with self.lock:self.result=c;self.timeline=self.e.timeline(self.case_id)
                if c['status'] in ('REJECTED','ESCALATED','UNRESOLVED'):
                    self.phase='ESCALATED';self.error='Incident did not resolve; monitoring paused. Stop and restart to begin a fresh cycle.'
                elif c['status']=='RESOLVED' and self.phase!='ESCALATED':self.phase='RECOVERY'
                elif c['status']=='PENDING APPROVAL':self.phase='AWAITING APPROVAL'
                elif c['status']=='IN PROGRESS' and c.get('grant_id'):self.phase='APPROVED'
            finally:self.e.lock.release()
        row=self.sim.next_reading(self.phase=='MONITORING');hits=detect(row)
        if self.phase=='RECOVERY':
            self.recovery_count=0 if hits else self.recovery_count+1
            self.recovery_attempts+=1
            if self.recovery_count>=3:
                self.sim.recovered();self.sim.remaining=0;self.phase='MONITORING';self.case_id=None;self.recovery_count=0;self.recovery_attempts=0
            elif self.recovery_attempts>=6:
                self.phase='ESCALATED';self.error='Post-reset health monitor did not confirm three consecutive healthy readings; no new fault introduced.'
        elif self.phase=='MONITORING':
            if hits:
                self.phase='INVESTIGATING';self.result=None;self.timeline=[];self.job=threading.Thread(target=self.investigate,args=(hits,row.copy()),daemon=True);self.job.start()
        with self.lock:
            self.latest=row;self.history=(self.history+[row])[-20:];self.count+=1
        new=not self.path.exists()
        with self.path.open('a',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=FIELDS)
            if new:w.writeheader()
            w.writerow(row)
    def run(self):
        try:
            while not self.stop_event.is_set():
                if time.monotonic()-self.heartbeat>10:break
                start=time.monotonic();self.tick()
                if self.stop_event.wait(max(0,self.interval-(time.monotonic()-start))):break
        except Exception as exc:
            with self.lock:self.error=type(exc).__name__;self.phase='ESCALATED'
        finally:
            self.stop_event.set()
            if self.job:self.job.join()
            try:
                if self.case_id:
                    with self.e.lock:
                        c=self.e.get(self.case_id)
                        if c['status'] in ('IN PROGRESS','PENDING APPROVAL'):self.e.cancel(self.case_id)
            finally:
                self.sim.lab.dispose()
                with self.lock:self.phase='STOPPED'
