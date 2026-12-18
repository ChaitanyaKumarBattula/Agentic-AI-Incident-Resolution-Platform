"""Opt-in PostgreSQL runbook retrieval; no fallback on database failure."""
import os,math
from sqlalchemy import create_engine,text
class PostgresStore:
    def __init__(self,url=None):
        self.engine=create_engine(url or os.environ['P05_DATABASE_URL'],pool_pre_ping=True)
    def health(self):
        with self.engine.connect() as c:return c.execute(text('select 1')).scalar_one()==1
    def close(self):self.engine.dispose()
    def search(self,scope,case_id,vector,k=3):
        if not 1<=k<=10 or len(vector)!=512 or not all(math.isfinite(float(x)) for x in vector):raise ValueError('bounds')
        with self.engine.connect() as c:
            return [dict(r) for r in c.execute(text("select id,revision,scope,case_id,status,body,embedding <=> cast(:v as vector) as distance from runbooks where scope=:s and status='active' and (case_id is null or case_id=:c) and embedding is not null order by distance,id,revision limit :k"),{'v':str([float(x) for x in vector]),'s':scope,'c':case_id,'k':k}).mappings()]
