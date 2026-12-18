"""Explicit migration-owner ingestion of trusted project-authored public runbooks.
Does not reactivate revoked rows or overwrite existing revisions."""
import os,json
from pathlib import Path
from sklearn.feature_extraction.text import HashingVectorizer
from sqlalchemy import create_engine,text

def seed(url):
    docs=[json.loads(p.read_text(encoding='utf-8')) for p in sorted(Path('knowledge_base').glob('*.json'))];vectorizer=HashingVectorizer(n_features=512,alternate_sign=False,ngram_range=(1,2));db=create_engine(url)
    count=0
    try:
        with db.begin() as conn:
            for d in docs:
                if d['scope']!='lab' or d['status']!='active' or d.get('case_id'):continue
                v=vectorizer.transform([d['text']]).toarray()[0].tolist()
                result=conn.execute(text("insert into runbooks(id,revision,scope,status,body,embedding) values(:id,:revision,:scope,:status,:body,cast(:v as vector)) on conflict (id,revision) do nothing"),{'id':d['id'],'revision':d['revision'],'scope':d['scope'],'status':d['status'],'body':d['text'],'v':str(v)})
                count+=result.rowcount
    finally:db.dispose()
    return count
if __name__=='__main__':print('Inserted runbook revisions:',seed(os.environ['P05_DATABASE_URL']))
