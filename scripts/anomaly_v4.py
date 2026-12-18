"""Independent simulator campaign: normal-only support distance with validation calibration.
Not infrastructure evidence. No runtime model replacement."""
import hashlib,json,uuid,time
from pathlib import Path
import numpy as np,pandas as pd,joblib
from src.lab import CLASSES,FEATURES
from scripts.experiment_v3 import observe
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

# Include explicit zero-in-normal counters; floor scales to avoid divide-by-zero.
COUNTERS=['error_fraction','pool_rejections','work_count','allocation_refusals','quota_refusals','health_fail','log_count']

def score(rows, baseline):
    a=rows[FEATURES].to_numpy(float); center=np.asarray(baseline['center']); scale=np.asarray(baseline['scale']);return np.max(np.abs(a-center)/scale,axis=1)

def run(root='experiments/anomaly_v4'):
    folder=Path(root)/uuid.uuid4().hex;folder.mkdir(parents=True);start=time.monotonic();rows=[]
    for j in range(9):
        split='train' if j<3 else 'validation' if j<6 else 'holdout'
        for i,f in enumerate(CLASSES):
            for k in range(6):
                rows.append({'episode_id':f'A4-{j}-{i}-{k}','campaign':j+8000,'split':split,'label':f,**observe(f,810000+j*1000+i*10+k)})
    d=pd.DataFrame(rows);d.drop(columns='label').to_csv(folder/'features.csv',index=False);d[['episode_id','label']].to_csv(folder/'labels.csv',index=False)
    tr=d[(d.split=='train')&(d.label=='NORMAL')];va=d[d.split=='validation'];te=d[d.split=='holdout'];a=tr[FEATURES].to_numpy(float)
    center=np.median(a,axis=0);scale=np.maximum(np.max(np.abs(a-center),axis=0),[.05,.1,.05,1,1,1,1,1,1]);baseline={'center':center.tolist(),'scale':scale.tolist(),'features':FEATURES,'profile':'normal-only robust max deviation simulator'}
    vs=score(va,baseline);normal=va.label=='NORMAL';threshold=max(1.,float(np.max(vs[normal])));baseline['threshold']=threshold
    (folder/'selection.json').write_text(json.dumps(baseline,indent=2));joblib.dump(baseline,folder/'baseline.joblib');loaded=joblib.load(folder/'baseline.joblib');s=score(te,loaded);flags=s>threshold;n=te.label=='NORMAL';pd.DataFrame({'episode_id':te.episode_id,'score':s,'flag':flags}).to_csv(folder/'predictions.csv',index=False)
    report={'profile':'new in-process simulator campaign only','train_normal_count':len(tr),'validation_count':len(va),'holdout_count':len(te),'threshold':threshold,'validation_false_alarms':int((vs[normal]>threshold).sum()),'validation_fault_detected':int((vs[~normal]>threshold).sum()),'normal_false_alarms':int(flags[n].sum()),'normal_count':int(n.sum()),'fault_detected':int(flags[~n].sum()),'fault_count':int((~n).sum()),'per_fault':{f:int(flags[te.label==f].sum()) for f in CLASSES[1:]},'runtime_default_changed':False,'elapsed_s':time.monotonic()-start,'hashes':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}}
    (folder/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2));return report
if __name__=='__main__':run()
