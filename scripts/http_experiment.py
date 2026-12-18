"""CPU experiment on bounded loopback HTTP profiles, not Docker or real faults."""
import csv,json,time,threading,urllib.request,random,hashlib,platform
from pathlib import Path
from http.server import HTTPServer
from src.lab_service import make_handler,SCENARIOS
from src.lab_collector import collect
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report,accuracy_score, f1_score
import joblib

FEATURES=['error_fraction','pool_rejections','work_count','allocation_refusals','quota_refusals','health_fail','service_ms_mean']
def episode(scenario):
    token='local-experiment-token-only'; handler=make_handler(token,scenario)
    server=HTTPServer(('127.0.0.1',0),handler); thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True);thread.start()
    def opener(req,timeout):
        return urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{server.server_port}'+req.selector,headers=dict(req.header_items())),timeout=timeout)
    try: rows=collect(token,cycles=1,opener=opener)
    finally: server.shutdown();thread.join();server.server_close();handler.close_workload()
    if any('service_ms' not in r for r in rows):raise RuntimeError('incomplete observation')
    x=[sum(r['status']!=200 for r in rows)/len(rows)]+[sum(r[k] for r in rows) for k in FEATURES[1:-1]]+[sum(r['service_ms'] for r in rows)/len(rows)]
    return x,rows

def main():
    out=Path('experiments/http_v6');out.mkdir(parents=True,exist_ok=True)
    records=[]; raw=[]; rng=random.Random(67)
    for split,n in [('train',12),('validation',4),('holdout',4)]:
        labels=list(SCENARIOS)*n;rng.shuffle(labels)
        for label in labels:
            x,rows=episode(label); eid=len(records);records.append([eid,split,label,*x]);raw.append({'episode':eid,'observations':rows})
    def data(split):
        r=[a for a in records if a[1]==split];return [a[3:] for a in r],[a[2] for a in r]
    x,y=data('train');v,z=data('validation'); h,t=data('holdout'); candidates=[]; models=[]
    for c in (.1,1,10):
        m=make_pipeline(StandardScaler(),LogisticRegression(C=c,random_state=67,max_iter=1000));m.fit(x,y);score=f1_score(z,m.predict(v),average='macro');candidates.append({'C':c,'validation_macro_f1':score});models.append(m)
    idx=max(range(len(candidates)),key=lambda i:candidates[i]['validation_macro_f1']);m=models[idx];p=m.predict(h)
    with (out/'episodes.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['episode','split','scenario',*FEATURES]);w.writerows(records)
    (out/'observations.json').write_text(json.dumps(raw,indent=2));joblib.dump(m,out/'classifier.joblib')
    report={'profile':'bounded loopback HTTP startup profiles; not independent operational faults; logical counters intentionally distinguish profiles','python':platform.python_version(),'samples':len(records),'counts':{s:len(data(s)[1]) for s in ('train','validation','holdout')},'candidates':candidates,'selected':candidates[idx],'accuracy':accuracy_score(t,p),'macro_f1':f1_score(t,p,average='macro'),'classification':classification_report(t,p,output_dict=True,zero_division=0),'runtime_default_changed':False,'artifact_sha256':hashlib.sha256((out/'classifier.joblib').read_bytes()).hexdigest()}
    (out/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':main()
