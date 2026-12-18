"""Bounded fixture observation, never an approved operational stability gate."""
import time, math

def observe(probe, *, count=3, interval=0.05, clock=time.perf_counter, sleep=time.sleep):
    if not 3<=count<=10 or not 0.05<=interval<=1: raise ValueError('fixture observation bounds')
    start=clock(); samples=[]; offsets=[]
    for i in range(count):
        if i: sleep(interval)
        sample=probe(); offsets.append(clock()-start); samples.append(sample)
    def healthy(x):
        keys=('error_fraction','health_fail','work_count','latency_ms','pool_rejections','allocation_refusals','quota_refusals')
        return all(type(x.get(k)) in (int,float) and math.isfinite(x[k]) and x[k]>=0 for k in keys) and all(x[k]==0 for k in keys if k!='latency_ms') and x['latency_ms']<1
    spaced=all(b-a>=interval*0.99 for a,b in zip(offsets,offsets[1:]))
    return {'observations':samples,'offsets_s':offsets,'elapsed_s':clock()-start,'stable':False,'fixture_probe_success':spaced and all(map(healthy,samples)), 'limitation':'bounded timed fixture observation; operational stability criteria not approved'}
