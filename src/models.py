import json,hashlib,joblib,sklearn
from pathlib import Path
import pandas as pd
from src.lab import FEATURES
class Models:
 def __init__(self,origin='supplied'):
  if origin not in ('supplied','local'):raise ValueError('invalid origin')
  base=Path('models')/origin; self.manifest=json.loads((base/'manifest.json').read_text());self.origin=origin
  if self.manifest['sklearn']!=sklearn.__version__:raise ValueError('scikit-learn mismatch')
  # Only load artifacts from a trusted project distribution. Hashes are integrity checks, not trust establishment.
  artifacts={}
  for key, record in self.manifest['artifacts'].items():
   canonical=key.replace(chr(92), "/")
   if canonical in artifacts:raise ValueError("duplicate artifact path in manifest")
   artifacts[canonical]=record
  self.items=[]
  for name in ('incident_classifier','anomaly_detector'):
   p=base/(name+'.joblib'); expected=artifacts[p.as_posix()]['sha256']
   if hashlib.sha256(p.read_bytes()).hexdigest()!=expected:raise ValueError('artifact hash mismatch')
   a=joblib.load(p)
   if a['features']!=FEATURES or a['origin']!=origin:raise ValueError('schema/origin mismatch')
   self.items.append(a)
 def predict(self,obs):
  x=pd.DataFrame([{k:obs[k] for k in FEATURES}]);a,b=self.items; prob=a['pipeline'].predict_proba(x)[0]; idx=prob.argmax();score=float(prob[idx]);label=str(a['pipeline'].classes_[idx]); anomaly=float(b['pipeline'].decision_function(x)[0]);return {'label':label if score>=.65 else 'ABSTAIN','confidence':score,'anomaly_score':anomaly,'anomaly':anomaly<b['threshold'],'origin':self.origin,'run_id':a['run_id'],'confidence_threshold':.65,'threshold_status':'prototype default; not validated'}
