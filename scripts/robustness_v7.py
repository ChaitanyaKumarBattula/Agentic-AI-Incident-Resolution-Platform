"""New bounded loopback campaigns; evaluate removal of profile-specific counters.
Not operational fault validation; no runtime model promotion.
"""
import csv,json,random,hashlib,platform
from pathlib import Path
from scripts.http_experiment import episode,SCENARIOS
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score,f1_score,confusion_matrix
import joblib

def main():
    out=Path('experiments/robustness_v7');out.mkdir(parents=True,exist_ok=True)
    rng=random.Random(707); records=[]; raw=[]
    # Separate collection campaigns, training/validation/holdout assigned before collection.
    for campaign,split in enumerate(['train','train','validation','holdout','holdout']):
        labels=list(SCENARIOS)*5;rng.shuffle(labels)
        for label in labels:
            _,rows=episode(label)
            # Observables only, intentionally excluding synthetic logical counters.
            features=[float(r['status']!=200) for r in rows]+[r['service_ms'] for r in rows]
            records.append([len(records),campaign,split,label,*features]);raw.append({'episode':len(records)-1,'observations':rows})
    def data(split):
        rs=[r for r in records if r[2]==split];return [r[4:] for r in rs],[r[3] for r in rs]
    x,y=data('train');v,z=data('validation');h,t=data('holdout'); candidates=[]; models=[]
    for c in (.1,1,10):
        m=make_pipeline(StandardScaler(),LogisticRegression(C=c,max_iter=1000,random_state=707));m.fit(x,y);models.append(m);candidates.append({'C':c,'validation_macro_f1':f1_score(z,m.predict(v),average='macro')})
    idx=max(range(len(candidates)),key=lambda i:candidates[i]['validation_macro_f1']);m=models[idx];p=m.predict(h)
    joblib.dump(m,out/'classifier.joblib')
    with (out/'episodes.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['episode','campaign','split','label','health_error','catalog_error','cart_error','health_ms','catalog_ms','cart_ms']);w.writerows(records)
    (out/'observations.json').write_text(json.dumps(raw))
    report={'profile':'bounded loopback HTTP startup profiles; distinct collection campaigns in same environment; no logical counters in features; not operational generalization','python':platform.python_version(),'counts':{s:len(data(s)[1]) for s in ('train','validation','holdout')},'candidates':candidates,'selected':candidates[idx],'accuracy':accuracy_score(t,p),'macro_f1':f1_score(t,p,average='macro'),'labels':list(SCENARIOS),'confusion_matrix':confusion_matrix(t,p,labels=SCENARIOS).tolist(),'runtime_default_changed':False,'artifact_sha256':hashlib.sha256((out/'classifier.joblib').read_bytes()).hexdigest()}
    (out/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':main()
