"""Opt-in local Ollama diagnostic selector. No external URL, credentials or write tools."""
import json, os, re, urllib.request

TOOLS = ('health','pool','cpu','memory','disk','service','query','finish')
URL = 'http://127.0.0.1:11434/api/chat'
TIMEOUT = 120

def allowed_tools(state):
    rows=state.get('evidence',[])
    if not rows: return ['health']
    o=rows[0]['observation']
    candidates=[t for t,k in [('pool','pool_rejections'),('cpu','work_count'),('memory','allocation_refusals'),('disk','quota_refusals')] if o.get(k,0)>0]
    if o.get('health_fail',0) and not any(o.get(k,0) for k in ('pool_rejections','allocation_refusals','quota_refusals')): candidates.append('service')
    if o.get('latency_ms',0)>1 and not o.get('work_count',0): candidates.append('query')
    if not candidates: return ['finish']
    # The safety envelope permits only evidence-supported diagnostics.
    # A completed corroborating probe permits assessment, not execution.
    keys={'pool':'pool_rejections','cpu':'work_count','memory':'allocation_refusals','disk':'quota_refusals','service':'health_fail','query':'latency_ms'}
    if any(any(r.get('observation',{}).get(keys[t],0)>(1 if t=='query' else 0) for t in candidates) for r in rows[1:]): return ['finish']
    pending=[t for t in candidates if t not in {r.get('tool') for r in rows}]
    return pending or ['finish']
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise PermissionError('redirect denied')

class LocalProvider:
    def __init__(self, model, opener=None):
        if not re.fullmatch(r'[A-Za-z0-9_.:-]{1,100}', model): raise ValueError('invalid local model name')
        self.model=model
        self.opener=opener or urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open
    def select(self, state):
        # No case IDs, descriptions, raw logs, runbooks, tokens or arbitrary text transmitted.
        observations=[]
        for row in state.get('evidence',[])[:8]:
            observations.append({k:v for k,v in row.get('observation',{}).items() if k in {'latency_ms','max_ms','health_fail','error_fraction','pool_rejections','work_count','allocation_refusals','quota_refusals'} and type(v) in (int,float)})
        allowed=allowed_tools(state)
        payload={'model':self.model,'stream':False,'format':{'type':'object','properties':{'tool':{'type':'string','enum':allowed}},'required':['tool'],'additionalProperties':False},'options':{'temperature':0,'num_predict':40,'num_ctx':2048},'messages':[{'role':'system','content':'Choose exactly one tool from allowed_tools. Use numeric observations to choose among permitted read-only diagnostics. Never propose actions. Return only a JSON object with the key tool.'},{'role':'user','content':json.dumps({'observations':observations,'remaining_budget':state['budget'],'allowed_tools':allowed,'prior_tools':[r.get('tool') for r in state.get('evidence',[])]},allow_nan=False)}]}
        req=urllib.request.Request(URL,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'},method='POST')
        with self.opener(req,timeout=TIMEOUT) as response:
            raw=response.read(65537)
        if len(raw)>65536:raise ValueError('response too large')
        answer=json.loads(json.loads(raw)['message']['content'])
        if not isinstance(answer,dict) or set(answer)!={'tool'} or answer['tool'] not in allowed:raise ValueError('invalid provider decision')
        if not observations and answer['tool']!='health':raise ValueError('initial health probe required')
        return answer['tool']

def configured_provider():
    mode=os.getenv('P05_REASONING_PROVIDER','mock')
    if mode=='mock':return None
    if mode!='local_ollama' or os.getenv('P05_ALLOW_LOCAL_LLM')!='1':raise PermissionError('local reasoning not authorized')
    return LocalProvider(os.environ['P05_LOCAL_MODEL'])
