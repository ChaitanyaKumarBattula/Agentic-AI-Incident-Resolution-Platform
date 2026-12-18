"""Finite read-only observation pilot. No truth labels or arbitrary target input."""
import os, time, json, urllib.request, urllib.error
PATHS=('/health','/catalog','/cart-preview')
COUNTERS=('pool_rejections','work_count','allocation_refusals','quota_refusals','health_fail')
def collect(token, *, base='http://commerce:8080', cycles=5, pause=0.2, opener=urllib.request.urlopen):
    if len(token)<20 or not 1<=cycles<=10 or not 0.1<=pause<=1: raise ValueError('pilot bounds')
    if base!='http://commerce:8080': raise ValueError('target denied')
    deadline=time.perf_counter()+30; rows=[]
    def read(response,row):
        data=json.loads(response.read(4096));row.update(status=response.status,service_ms=data['service_ms'])
        row.update({k:data[k] for k in COUNTERS if k in data})
    for i in range(cycles):
        for path in PATHS:
            if time.perf_counter()>=deadline: raise TimeoutError('pilot deadline')
            t=time.perf_counter(); row={'cycle':i,'endpoint':path,'source':'bounded_http_pilot'}
            try:
                with opener(urllib.request.Request(base+path,headers={'Authorization':'Bearer '+token}),timeout=1) as response:read(response,row)
            except urllib.error.HTTPError as exc:
                with exc:
                    try:read(exc,row)
                    except (ValueError,KeyError,OSError):row.update(status=exc.code,error_type=type(exc).__name__)
            except (OSError,ValueError,KeyError) as exc: row.update(status=0,error_type=type(exc).__name__)
            row['elapsed_ms']=(time.perf_counter()-t)*1000;rows.append(row)
        if i+1<cycles:time.sleep(pause)
    return rows
if __name__=='__main__':
    print(json.dumps(collect(os.environ['P05_LAB_OBSERVATION_TOKEN']),indent=2))
