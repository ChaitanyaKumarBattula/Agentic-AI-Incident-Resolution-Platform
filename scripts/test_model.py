"""Independent reload and reproduction of the frozen prototype test, not retuning."""
import argparse,json,datetime
from pathlib import Path
import pandas as pd
from sklearn.metrics import accuracy_score,f1_score
from src.models import Models
from src.lab import FEATURES

def main():
 p=argparse.ArgumentParser();p.add_argument('--origin',choices=['supplied','local'],default='supplied');origin=p.parse_args().origin;m=Models(origin);d=pd.read_csv('datasets/features.csv').merge(pd.read_csv('datasets/restricted/labels.csv'),on='episode_id',validate='one_to_one');d=d[d.split=='test'];a,b=m.items;pred=a['pipeline'].predict(d[FEATURES]);flags=b['pipeline'].decision_function(d[FEATURES])<b['threshold'];result={'origin':origin,'run_id':a['run_id'],'timestamp':datetime.datetime.now(datetime.timezone.utc).isoformat(),'profile':'prototype fixture holdout reproduction','count':len(d),'accuracy':accuracy_score(d.label,pred),'macro_f1':f1_score(d.label,pred,average='macro'),'anomaly_detection_count':int(flags[d.label!='NORMAL'].sum()),'normal_false_alarms':int(flags[d.label=='NORMAL'].sum())};out=Path('reports')/a['run_id']/'reload_test.json';out.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
