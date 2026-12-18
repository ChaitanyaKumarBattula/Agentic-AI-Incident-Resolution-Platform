import json,tempfile
from pathlib import Path
from src.engine import Engine
from src.lab import CLASSES

def main():
 with tempfile.TemporaryDirectory() as t:
  e=Engine(str(Path(t)/'control.db'));results=[]
  for f in CLASSES[1:]:
   c=e.create('fixture demonstration');cid=c['id'];e.attach_fixture(cid,f);c=e.investigate(cid);c=e.decide(cid,'demo-operator','HR02','approve',c['plan_hash']);c=e.execute(cid,c['grant_id']);results.append({'fixture':f,'case':c,'timeline':e.timeline(cid)})
  Path('reports/demo.json').write_text(json.dumps({'profile':'deterministic fixture only','results':results},indent=2));print([(r['fixture'],r['case']['status']) for r in results]);e.db.close()
if __name__=='__main__':main()
