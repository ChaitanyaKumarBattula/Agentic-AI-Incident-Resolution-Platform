import sys,json,hashlib,unittest,ast,importlib.util
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
ROOT=HERE.parent
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(HERE))
from p05_cloud.inference import Bundle,FEATURES
class Package(unittest.TestCase):
    def test_model_hashes(self):
        m=json.loads((ROOT/'models/supplied/manifest.json').read_text())
        for p,a in m['artifacts'].items():self.assertEqual(hashlib.sha256((ROOT/p).read_bytes()).hexdigest(),a['sha256'])
    def test_prediction_parity(self):
        import os,csv
        from src.models import Models
        old=Path.cwd()
        try:
            os.chdir(ROOT);m=Models();b=Bundle(ROOT/'models/supplied')
            with (ROOT/'datasets/features.csv').open() as f:
                rows=list(csv.DictReader(f))
            self.assertGreater(len(rows),0)
            for row in rows:
                obs={k:float(row[k]) for k in FEATURES}
                self.assertEqual(m.predict(obs),b.predict(obs))
        finally:os.chdir(old)
    def test_bad_observation(self):
        b=Bundle(ROOT/'models/supplied')
        with self.assertRaises(ValueError):b.predict({'invalid':1})
    def test_cloud_source_parses(self):
        for f in HERE.rglob('*.py'):ast.parse(f.read_bytes())
    def test_modules(self):
        self.assertEqual(len(list((HERE/'modules').iterdir())),12)
        for m in (HERE/'modules').iterdir():
            self.assertTrue(all((m/n).is_file() for n in ('main.tf','variables.tf','outputs.tf','versions.tf','README.md')))
    def test_nat_and_security(self):
        v=(HERE/'modules/vpc/main.tf').read_text();self.assertIn('resource "aws_nat_gateway"',v);self.assertIn('count         = 2',v)
        self.assertIn('publicly_accessible = false',(HERE/'modules/rds/main.tf').read_text())
    def test_single_worker(self):
        text=(HERE/'cloud_deploy.py').read_text()
        self.assertIn("'replicas':1,'strategy':{'type':'Recreate'}",text)
        self.assertIn('pg_try_advisory_lock',(ROOT/'src/postgres_runtime.py').read_text())
    def test_approval_gates(self):
        text=(HERE/'cloud_deploy.py').read_text()
        self.assertIn("'APPLY'",text);self.assertIn("'ENDPOINTS'",text);self.assertIn("'CONFIRM-DESTROY'",text)
    def test_workload_identity(self):
        text=(HERE/'workload_identity.tf').read_text()
        self.assertIn('sagemaker:InvokeEndpoint',text);self.assertIn('endpoint/${var.project_id}-${id}',text)
    def test_monitoring_objects(self):
        from p05_cloud.observability import deploy_monitoring
        objs=[];deploy_monitoring(objs.append,lambda *_:None,{'prometheus':'image1','grafana':'image2'},'unused')
        services=[o for o in objs if o['kind']=='Service']
        self.assertEqual({o['metadata']['name'] for o in services},{'prometheus','grafana'})
        self.assertTrue(all(o['spec'].get('type','ClusterIP')=='ClusterIP' for o in services))
if __name__=='__main__':unittest.main()
