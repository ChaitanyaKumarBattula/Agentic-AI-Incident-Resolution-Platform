"""Serve the exact two supplied artifacts through SageMaker's container contract."""
import hashlib,json,math,os
from pathlib import Path
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict
import joblib,pandas as pd,sklearn
FEATURES=['latency_ms','max_ms','error_fraction','pool_rejections','work_count','allocation_refusals','quota_refusals','health_fail','log_count']
class Bundle:
    def __init__(self,directory):
        p=Path(directory); m=json.loads((p/'manifest.json').read_text())
        if m['sklearn']!=sklearn.__version__:raise ValueError('Model version mismatch')
        items=[]
        for name in ('incident_classifier','anomaly_detector'):
            f=p/(name+'.joblib')
            if hashlib.sha256(f.read_bytes()).hexdigest()!=m['artifacts']['models/supplied/'+f.name]['sha256']:raise ValueError('Artifact hash mismatch')
            a=joblib.load(f)
            if a['features']!=FEATURES or a['origin']!='supplied':raise ValueError('Invalid artifact schema')
            items.append(a)
        self.a,self.b=items
    def predict(self,obs):
        if set(obs)!=set(FEATURES) or any(type(v) not in (int,float) or not math.isfinite(v) for v in obs.values()):raise ValueError('Invalid observation')
        x=pd.DataFrame([{k:obs[k] for k in FEATURES}])
        p=self.a['pipeline'].predict_proba(x)[0];i=p.argmax();score=float(p[i]);anomaly=float(self.b['pipeline'].decision_function(x)[0])
        return {'label':str(self.a['pipeline'].classes_[i]) if score>=.65 else 'ABSTAIN','confidence':score,'anomaly_score':anomaly,'anomaly':anomaly<self.b['threshold'],'origin':'supplied','run_id':self.a['run_id'],'confidence_threshold':.65,'threshold_status':'prototype default; not validated'}
app=FastAPI(); bundle=None
def get_bundle():
    global bundle
    if bundle is None:bundle=Bundle(os.getenv('MODEL_DIR','/opt/ml/model'))
    return bundle
@app.get('/ping')
@app.post('/ping')
def ping():get_bundle();return {}
class Request(BaseModel):
    model_config=ConfigDict(extra='forbid')
    observation:dict
@app.post('/invocations')
def invoke(body:Request):
    try:return get_bundle().predict(body.observation)
    except ValueError:raise HTTPException(422,'Invalid observation')
if __name__=='__main__':
    import uvicorn
    get_bundle();uvicorn.run(app,host='0.0.0.0',port=8080)
