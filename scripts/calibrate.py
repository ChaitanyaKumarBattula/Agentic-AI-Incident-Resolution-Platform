"""Development-only calibration. Never reads holdout observations for tuning."""
import json,hashlib
from pathlib import Path
import pandas as pd,numpy as np,joblib
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from src.lab import FEATURES

def main():
    f=Path('datasets/features.csv');l=Path('datasets/restricted/labels.csv');d=pd.read_csv(f).merge(pd.read_csv(l),on='episode_id',validate='one_to_one');t=d[d.split=='train'];v=d[d.split=='validation'];assert not set(t.campaign)&set(v.campaign)
    model=make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=1000,random_state=7));model.fit(t[FEATURES],t.label);prob=model.predict_proba(v[FEATURES]);pred=model.classes_[prob.argmax(axis=1)];confidence=prob.max(axis=1);candidates=[]
    for threshold in np.arange(.4,.96,.05):
        mask=confidence>=threshold; candidates.append({'threshold':round(float(threshold),2),'coverage':float(mask.mean()),'selective_accuracy':float((pred[mask]==v.label.to_numpy()[mask]).mean()) if mask.any() else None})
    qualified=[x for x in candidates if x['coverage'] and x['selective_accuracy']>=.95];selected=max(qualified,key=lambda x:(x['coverage'],x['threshold'])) if qualified else None
    normal=t[t.label=='NORMAL'][FEATURES];center=normal.median();scale=(normal.quantile(.75)-normal.quantile(.25)).clip(lower=.001);score=lambda x:((x-center).abs()/scale).max(axis=1);threshold=float(score(normal).quantile(.95));flags=score(v[FEATURES])>threshold;n=v.label=='NORMAL';out={'profile':'V1 fixture development only; experimental criteria, not accepted policy','train_count':len(t),'validation_count':len(v),'dataset_sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'labels_sha256':hashlib.sha256(l.read_bytes()).hexdigest(),'abstention_candidates':candidates,'selected':selected,'normal_only_baseline':{'threshold':threshold,'validation_false_alarms':int(flags[n].sum()),'normal_count':int(n.sum()),'detected':int(flags[~n].sum()),'fault_count':int((~n).sum())},'holdout_used_for_tuning':False,'runtime_integration':False};p=Path('models/development');p.mkdir(exist_ok=True);joblib.dump({'model':model,'selected':selected,'features':FEATURES,'center':center,'scale':scale,'threshold':threshold},p/'calibration.joblib');out['artifact_sha256']=hashlib.sha256((p/'calibration.joblib').read_bytes()).hexdigest();Path('reports/v2-calibration.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
if __name__=='__main__':main()
