import json
from pathlib import Path
from src.agentic import Supervisor,DiagnosticTools
from src.lab import Lab,CLASSES

def main():
    rows=[]
    for fault in CLASSES:
        lab=Lab();lab.inject(fault)
        try:rows.append({'fixture':fault,'result':Supervisor(DiagnosticTools('demo',lab.sample)).run({'case_id':'demo','description':'Investigate health','budget':3})})
        finally:lab.close()
    Path('reports/mock_demo.json').write_text(json.dumps(rows,indent=2));print('Mock direct fallback:',len(rows),'cases')
if __name__=='__main__':main()
