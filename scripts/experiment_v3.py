"""Generate new disjoint simulator campaigns, train CPU models, freeze validation selection,
then evaluate a new simulator holdout and a separate mixed-window challenge set.
Neither dataset is approved infrastructure telemetry or final acceptance evidence.
"""
import argparse, hashlib, json, platform, random, sys, time, uuid
from datetime import datetime,timezone
from pathlib import Path
import joblib, numpy as np, pandas as pd, sklearn
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, IsolationForest
from sklearn.tree import DecisionTreeClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix
from src.lab import Lab,CLASSES,FEATURES

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def observe(fault,seed,count=3):
    lab=Lab(seed)
    try:
        lab.inject(fault);samples=[lab.sample() for _ in range(count)]
        return {k:sum(s[k] for s in samples)/len(samples) for k in FEATURES}
    finally:lab.close()
def generate(folder):
    rows=[];labels=[]
    for j in range(12):
        campaign=3000+j;split='train' if j<6 else 'validation' if j<9 else 'holdout'
        jobs=[f for f in CLASSES for _ in range(6)];random.Random(90210+j).shuffle(jobs)
        for i,fault in enumerate(jobs):
            eid=f'V3-{campaign}-{i:02}';rows.append({'episode_id':eid,'campaign':campaign,'split':split,**observe(fault,510000+campaign*100+i)});labels.append({'episode_id':eid,'label':fault})
    data=folder/'data';truth=data/'restricted';truth.mkdir(parents=True)
    pd.DataFrame(rows).to_csv(data/'features.csv',index=False);pd.DataFrame(labels).to_csv(truth/'labels.csv',index=False)
    # Separate mixed-window challenge: two different fixture observations combined. Not concurrent fault injection.
    challenges=[];challenge_truth=[]
    for j in range(42):
        a=CLASSES[1+j%6];b=CLASSES[1+(j+1+j//6)%6]
        if a==b:b='NORMAL'
        x,y=observe(a,900000+j*2),observe(b,900001+j*2)
        eid=f'CH-{j:03}';challenges.append({'episode_id':eid,**{k:(x[k]+y[k])/2 for k in FEATURES}});challenge_truth.append({'episode_id':eid,'component_a':a,'component_b':b})
    pd.DataFrame(challenges).to_csv(data/'challenge_features.csv',index=False);pd.DataFrame(challenge_truth).to_csv(truth/'challenge_truth.csv',index=False)
    files=[data/'features.csv',truth/'labels.csv',data/'challenge_features.csv',truth/'challenge_truth.csv']
    manifest={'profile':'new instrumented in-process fixture campaigns; not Docker telemetry or final holdout','samples_per_episode':3,'cadence':'immediate, not approved observation cadence','challenge_profile':'mixed windows from two separately measured fixture episodes; not concurrent faults','campaigns':12,'core_episodes':len(rows),'challenge_episodes':len(challenges),'hashes':{p.relative_to(folder).as_posix():sha(p) for p in files}}
    (data/'manifest.json').write_text(json.dumps(manifest,indent=2));return manifest

def run(output):
    root=Path(output);root.mkdir(parents=True,exist_ok=True);rid=uuid.uuid4().hex;folder=root/rid;folder.mkdir();start=time.monotonic();started=now();manifest=generate(folder)
    data=folder/'data';x=pd.read_csv(data/'features.csv');y=pd.read_csv(data/'restricted/labels.csv');d=x.merge(y,on='episode_id',validate='one_to_one');assert len(d)==len(x)==len(y);assert d.groupby('campaign').split.nunique().max()==1
    tr,va,te=[d[d.split==s].copy() for s in ('train','validation','holdout')];assert all(set(z.label)==set(CLASSES) for z in [tr,va,te]);assert set(tr.campaign).isdisjoint(va.campaign) and set(tr.campaign).isdisjoint(te.campaign) and set(va.campaign).isdisjoint(te.campaign)
    X=lambda z:z[FEATURES];candidates=[('dummy',DummyClassifier(strategy='most_frequent'))]+[(f'logistic_{c}',LogisticRegression(C=c,max_iter=1000,random_state=19)) for c in (.1,1,10)]+[(f'tree_{v}',DecisionTreeClassifier(max_depth=v,random_state=19)) for v in (3,5,8)]+[(f'forest_{v}',RandomForestClassifier(n_estimators=60,max_depth=v,n_jobs=1,random_state=19)) for v in (4,8)]
    fitted=[];validation=[]
    for name,m in candidates:
        model=make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),m);model.fit(X(tr),tr.label);score=float(f1_score(va.label,model.predict(X(va)),average='macro'));validation.append({'candidate':name,'macro_f1':score});fitted.append((score,name,model))
    _,selected,model=max(fitted[1:],key=lambda z:z[0]);p=model.predict_proba(X(va));pred=model.classes_[p.argmax(axis=1)];confidence=p.max(axis=1);thresholds=[]
    for threshold in np.arange(.4,.96,.05):
        threshold=round(float(threshold),2);mask=confidence>=threshold;thresholds.append({'threshold':threshold,'coverage':float(mask.mean()),'selective_accuracy':float((pred[mask]==va.label.to_numpy()[mask]).mean()) if mask.any() else None})
    good=[t for t in thresholds if t['coverage'] and t['selective_accuracy']>=.95];chosen=max(good,key=lambda t:(t['coverage'],t['threshold'])) if good else None
    abstain=chosen['threshold'] if chosen else 1.01
    an=make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),IsolationForest(n_estimators=100,n_jobs=1,random_state=19));an.fit(X(tr[tr.label=='NORMAL']));v=an.decision_function(X(va));normal=va.label=='NORMAL'
    # Normal-only fitting. Experimental threshold constrained by validation normal observations.
    # Strict inequality yields at most 5% false alarms on validation normals by construction.
    anomaly_threshold=float(np.quantile(v[normal],.05,method='lower'));flags=v<anomaly_threshold
    freeze={'selected':selected,'validation_candidates':validation,'abstention_candidates':thresholds,'selected_abstention':abstain,'validation_anomaly_threshold':anomaly_threshold,'validation_normal_false_alarms':int(flags[normal].sum()),'validation_normal_count':int(normal.sum()),'validation_fault_flags':int(flags[~normal].sum()),'validation_fault_count':int((~normal).sum()),'experimental_policy_only':True,'holdout_used_for_selection':False}
    (folder/'selection_frozen.json').write_text(json.dumps(freeze,indent=2));models=folder/'models';models.mkdir();artifact=models/'experimental_bundle.joblib';joblib.dump({'classifier':model,'anomaly_detector':an,'abstention_threshold':abstain,'anomaly_threshold':anomaly_threshold,'features':FEATURES,'run_id':rid,'profile':'experimental_v3_simulator'},artifact)
    def evaluate(z):
        p=model.predict_proba(X(z));pred=model.classes_[p.argmax(axis=1)];conf=p.max(axis=1);accepted=conf>=abstain;flags=an.decision_function(X(z))<anomaly_threshold
        return pred,accepted,conf,flags
    pred,accepted,conf,flags=evaluate(te);n=te.label=='NORMAL';ch=pd.read_csv(data/'challenge_features.csv');cp,ca,cc,cf=evaluate(ch)
    pd.DataFrame({'episode_id':te.episode_id,'prediction':pred,'confidence':conf,'accepted':accepted,'anomaly':flags}).to_csv(folder/'holdout_predictions.csv',index=False);pd.DataFrame({'episode_id':ch.episode_id,'prediction':cp,'confidence':cc,'accepted':ca,'anomaly':cf}).to_csv(folder/'challenge_predictions.csv',index=False)
    reloaded=joblib.load(artifact);assert np.array_equal(reloaded['classifier'].predict(X(te)),pred);assert np.array_equal(reloaded['anomaly_detector'].decision_function(X(te))<anomaly_threshold,flags)
    report={'run_id':rid,'profile':manifest['profile'],'started_utc':started,'finished_utc':now(),'elapsed_s':time.monotonic()-start,'python':sys.version,'platform':platform.platform(),'sklearn':sklearn.__version__,'counts':{s:len(z) for s,z in [('train',tr),('validation',va),('holdout',te)]},'frozen_selection_sha256':sha(folder/'selection_frozen.json'),'selected':selected,'holdout_accuracy':float(accuracy_score(te.label,pred)),'holdout_macro_f1':float(f1_score(te.label,pred,average='macro')),'holdout_classification':classification_report(te.label,pred,output_dict=True,zero_division=0),'holdout_confusion':confusion_matrix(te.label,pred,labels=CLASSES).tolist(),'accepted_count':int(accepted.sum()),'selective_accuracy':float((pred[accepted]==te.label.to_numpy()[accepted]).mean()) if accepted.any() else None,'normal_false_alarms':int(flags[n].sum()),'normal_count':int(n.sum()),'fault_flags':int(flags[~n].sum()),'fault_count':int((~n).sum()),'challenge_count':len(ch),'challenge_accepted':int(ca.sum()),'challenge_anomaly_flags':int(cf.sum()),'challenge_interpretation':'descriptive only; mixed-window challenges have no single-class gold label','artifact_sha256':sha(artifact),'script_sha256':sha(Path(__file__)),'reload_verified':True,'runtime_default_changed':False}
    (folder/'report.json').write_text(json.dumps(report,indent=2));(root/'latest.json').write_text(json.dumps({'run_id':rid,'report':(folder/'report.json').relative_to(root).as_posix()},indent=2));print(json.dumps({k:v for k,v in report.items() if k not in ('holdout_classification','holdout_confusion')},indent=2));return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',default='experiments/local_v3');run(p.parse_args().output)
