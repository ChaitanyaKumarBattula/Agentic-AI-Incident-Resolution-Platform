import csv,json,random,time,hashlib,sys
from pathlib import Path
from src.lab import Lab,CLASSES,FEATURES

def main():
 root=Path('datasets'); root.mkdir(exist_ok=True); (root/'restricted').mkdir(exist_ok=True)
 rows=[]; truth=[]; start=time.monotonic()
 # 10 independent campaigns; each has 5 episodes per class; campaign disjoint 6/2/2.
 for campaign in range(10):
  split='train' if campaign<6 else 'validation' if campaign<8 else 'test'
  jobs=[f for f in CLASSES for _ in range(5)];random.Random(110+campaign).shuffle(jobs)
  for i,f in enumerate(jobs):
   lab=Lab(campaign*100+i); lab.inject(f); samples=[lab.sample() for _ in range(2)]; lab.close()
   eid=f'E{campaign:02}-{i:02}'; rows.append({'episode_id':eid,'campaign':campaign,'split':split,**{k:sum(s[k] for s in samples)/len(samples) for k in FEATURES}});truth.append({'episode_id':eid,'label':f})
 for path,data in [(root/'features.csv',rows),(root/'restricted/labels.csv',truth)]:
  with path.open('w',newline='') as h:w=csv.DictWriter(h,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
 manifest={'origin':'instrumented in-process simulated fault fixtures; NOT real container telemetry','episodes':len(rows),'samples_per_episode':2,'cadence':'immediate; not approved 120s/5s protocol','challenge_count':0,'features':FEATURES,'elapsed_s':time.monotonic()-start,'hashes':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [root/'features.csv',root/'restricted/labels.csv']}}
 (root/'manifest.json').write_text(json.dumps(manifest,indent=2));print(json.dumps(manifest))
if __name__=='__main__':main()
