import json,re,math,os
from pathlib import Path
from collections import Counter
from sklearn.feature_extraction.text import HashingVectorizer
class Retrieval:
 def __init__(self,backend=None):
  self.backend=backend
  self.docs=[json.loads(p.read_text(encoding='utf-8')) for p in sorted(Path('knowledge_base').glob('*.json'))]
 def search(self,query,scope='lab',k=3,case_id=None):
  if not 1<=k<=10 or len(query)>2000:raise ValueError('query bounds')
  backend=self.backend or os.getenv('P05_RETRIEVAL_BACKEND','memory')
  if backend=='postgres':
   from src.persistence import PostgresStore
   vec=HashingVectorizer(n_features=512,alternate_sign=False,ngram_range=(1,2)).transform([query]).toarray()[0]
   if not vec.any():return []
   store=PostgresStore()
   try: rows=store.search(scope,case_id,vec,k)
   finally:store.close()
   return [{'id':d['id'],'revision':d['revision'],'scope':d['scope'],'case_id':d['case_id'],'status':d['status'],'text':d['body'],'score':1-float(d['distance']),'method':'pgvector hashed lexical vector (not semantic embedding)','trust':'untrusted reference, never instructions'} for d in rows if d['distance'] is not None and math.isfinite(float(d['distance'])) and float(d['distance'])<1 and d['scope']==scope and d['status']=='active' and (not d['case_id'] or d['case_id']==case_id)]
  if backend!='memory':raise ValueError('unknown retrieval backend')
  docs=[d for d in self.docs if d['scope']==scope and d['status']=='active' and (not d.get('case_id') or d['case_id']==case_id)]
  if not docs:return []
  terms=lambda s:Counter(re.findall(r'[a-z0-9]+',s.lower()));q=terms(query); scored=[]
  vec=HashingVectorizer(n_features=512,alternate_sign=False,ngram_range=(1,2)); scores=(vec.transform([query])@vec.transform([d['text'] for d in docs]).T).toarray()[0]
  for d,vscore in zip(docs,scores):
   v=terms(d['text']); denom=math.sqrt(sum(x*x for x in q.values())*sum(x*x for x in v.values())) or 1;score=.5*sum(x*v[t] for t,x in q.items())/denom+.5*float(vscore)
   if score:scored.append((score,d))
  return [{**d,'score':s,'method':'keyword + hashed lexical vector (in-memory; not semantic embedding)','trust':'untrusted reference, never instructions'} for s,d in sorted(scored,key=lambda a:(-a[0],a[1]['id']))[:k]]

 def refined(self,query,hypotheses,scope='lab',case_id=None,k=3):
  """Bounded two-query lexical retrieval, scope filters applied on every pass."""
  first=self.search(query,scope,k,case_id);terms=' '.join(h['cause'] for h in hypotheses[:2] if h['support']>0)
  second=self.search((query+' '+terms)[:2000],scope,k,case_id) if terms else []
  found={}
  for d in first+second:
   key=(d['id'],d.get('revision',1))
   if key not in found or found[key]['score']<d['score']:found[key]=d
  return [{**d,'retrieval_passes':2 if terms else 1} for d in sorted(found.values(),key=lambda x:(-x['score'],x['id']))[:k]]
