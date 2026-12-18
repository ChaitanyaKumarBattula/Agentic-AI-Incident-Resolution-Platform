"""Bounded in-process experimental workload; NOT Docker infrastructure telemetry.
Fault switches emulate conditions; measurements are actual timings of this workload.
No host stress, process termination, or external targets.
"""
import time, random, sqlite3, statistics
CLASSES=['NORMAL']+[f'INC{i:03}' for i in range(1,7)]
class Lab:
 def __init__(self, seed=1):
  self.rng=random.Random(seed); self.fault='NORMAL'; self.db=sqlite3.connect(':memory:',check_same_thread=False)
  self.db.execute('create table items(id integer primary key, name text)'); self.db.executemany('insert into items values (?,?)',[(i,f'item{i}') for i in range(300)]); self.db.commit()
 def inject(self, fault):
  if fault not in CLASSES: raise ValueError('unknown fixture')
  self.fault=fault
 def sample(self):
  f=self.fault; times=[]; errors=0; logs=[]; pool=0; work=0; memory=0; storage=0
  for _ in range(8):
   t=time.perf_counter_ns()
   try:
    if f=='INC001': pool+=1; raise RuntimeError('connection unavailable')
    if f=='INC003': memory+=1; raise RuntimeError('allocation refused by fixture')
    if f=='INC004': raise RuntimeError('service unavailable')
    if f=='INC006': storage+=1; raise RuntimeError('scratch quota refused by fixture')
    if f=='INC002': work+=sum(i*i for i in range(self.rng.randint(1500,3500)))>0
    if f=='INC005': self.db.execute('select count(*) from items a, items b where a.name like b.name').fetchone()
    else: self.db.execute('select name from items where id=?',(self.rng.randrange(300),)).fetchone()
   except RuntimeError as e: errors+=1; logs.append(str(e))
   times.append((time.perf_counter_ns()-t)/1e6)
  return {'latency_ms':statistics.median(times),'max_ms':max(times),'error_fraction':errors/8,'pool_rejections':pool,'work_count':work,'allocation_refusals':memory,'quota_refusals':storage,'health_fail':int(errors>0),'log_count':len(logs),'logs':logs}
 def health(self): return self.sample()
 def reset(self): self.fault='NORMAL'
 def close(self): self.db.close()
FEATURES=['latency_ms','max_ms','error_fraction','pool_rejections','work_count','allocation_refusals','quota_refusals','health_fail','log_count']
