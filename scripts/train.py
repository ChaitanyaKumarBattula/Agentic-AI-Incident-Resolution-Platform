import argparse,hashlib,json,platform,time,uuid,datetime,os,sys
from pathlib import Path
import pandas as pd,joblib,sklearn
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier,IsolationForest
from sklearn.metrics import accuracy_score,f1_score,classification_report,confusion_matrix
from src.lab import FEATURES,CLASSES

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(origin):
 start=time.monotonic(); stamp=datetime.datetime.now(datetime.timezone.utc).isoformat(); rid=uuid.uuid4().hex
 a=pd.read_csv('datasets/features.csv'); b=pd.read_csv('datasets/restricted/labels.csv'); d=a.merge(b,on='episode_id',validate='one_to_one'); assert len(d)==len(a)==len(b); assert d.groupby('campaign').split.nunique().max()==1
 tr,va,te=[d[d.split==s] for s in ('train','validation','test')]; assert all(set(z.label)==set(CLASSES) for z in (tr,va,te)); X=lambda z:z[FEATURES]
 candidates=[('dummy',DummyClassifier(strategy='most_frequent'))]+[(f'logistic_{c}',LogisticRegression(C=c,max_iter=1000,random_state=7)) for c in (.1,1,10)]+[(f'tree_{c}',DecisionTreeClassifier(max_depth=c,random_state=7)) for c in (3,5,8)]+[(f'forest_{c}',RandomForestClassifier(n_estimators=60,max_depth=c,n_jobs=1,random_state=7)) for c in (4,8)]
 scores=[]; fitted=[]
 for name,est in candidates:
  m=make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),est);m.fit(X(tr),tr.label);score=f1_score(va.label,m.predict(X(va)),average='macro');scores.append({'name':name,'macro_f1':score});fitted.append((score,name,m))
 _,name,model=max(fitted[1:],key=lambda v:v[0]); normal=tr[tr.label=='NORMAL']; an=make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),IsolationForest(n_estimators=60,random_state=7,n_jobs=1));an.fit(X(normal));v=an.decision_function(X(va));choices=sorted(set(v)); threshold=max(choices,key=lambda t:f1_score(va.label!='NORMAL',v<t,zero_division=0));
 # Freeze selection before evaluating prototype holdout; no subsequent tuning.
 folder=Path('models')/origin;folder.mkdir(parents=True,exist_ok=True); paths=[]
 for filename,obj in [('incident_classifier.joblib',{'pipeline':model,'features':FEATURES,'origin':origin,'run_id':rid}),('anomaly_detector.joblib',{'pipeline':an,'features':FEATURES,'threshold':float(threshold),'origin':origin,'run_id':rid})]:
  p=folder/filename;tmp=p.with_suffix('.tmp');joblib.dump(obj,tmp);os.replace(tmp,p);paths.append(p)
 pred=model.predict(X(te)); flags=an.decision_function(X(te))<threshold; n=te.label=='NORMAL'; report={'run_id':rid,'origin':origin,'evidence':'prototype fixture data only; not accepted lab evaluation','started_utc':stamp,'finished_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'elapsed_s':time.monotonic()-start,'python':sys.version,'platform':platform.platform(),'sklearn':sklearn.__version__,'seed':7,'dataset_hash':sha('datasets/features.csv'),'labels_hash':sha('datasets/restricted/labels.csv'),'script_hash':sha(__file__),'counts':{s:len(z) for s,z in zip(('train','validation','test'),(tr,va,te))},'validation':scores,'selected':name,'test_accuracy':accuracy_score(te.label,pred),'test_macro_f1':f1_score(te.label,pred,average='macro'),'classification':classification_report(te.label,pred,output_dict=True,zero_division=0),'confusion':confusion_matrix(te.label,pred,labels=CLASSES).tolist(),'anomaly_threshold':float(threshold),'anomaly_detected':int(flags[~n].sum()),'anomaly_fault_count':int((~n).sum()),'false_alarms':int(flags[n].sum()),'normal_count':int(n.sum()),'artifacts':{p.as_posix():{'sha256':sha(p),'bytes':p.stat().st_size} for p in paths}}
 p=Path('reports')/rid;p.mkdir(parents=True);(p/'training.json').write_text(json.dumps(report,indent=2));(folder/'manifest.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--origin',choices=['supplied','local'],default='local');run(p.parse_args().origin)
