"""Bounded diagnostic graph; mock provider only, no action tools."""
from typing import TypedDict,Protocol
from dataclasses import dataclass
from src.retrieval import Retrieval
class State(TypedDict,total=False):
    case_id:str
    description:str
    evidence:list[dict]
    hypotheses:list[dict]
    citations:list[dict]
    budget:int
    next_tool:str
    status:str
    profile:str
class Provider(Protocol):
    def select(self,state:State)->str: ...
class MockProvider:
    def select(self,state):
        if not state.get('evidence'): return 'health'
        if len(state['evidence'])>=3:return 'finish'
        o=state['evidence'][0]['observation']
        for tool,key in [('pool','pool_rejections'),('cpu','work_count'),('memory','allocation_refusals'),('disk','quota_refusals'),('service','health_fail')]:
            if o.get(key):
                if len(state['evidence'])==1:return tool
                return 'finish' if state['evidence'][-1]['observation'].get(key) else tool
        if o.get('latency_ms',0)>1:
            return 'query' if len(state['evidence'])==1 or state['evidence'][-1]['observation'].get('latency_ms',0)<=1 else 'finish'
        return 'finish'
@dataclass
class DiagnosticTools:
    case_id:str
    sampler:object
    def call(self,case_id,name):
        if case_id!=self.case_id or name not in {'health','pool','cpu','memory','disk','service','query'}:raise PermissionError('scope or tool denied')
        o=self.sampler()
        fields={'health':('latency_ms','health_fail','error_fraction','pool_rejections','work_count','allocation_refusals','quota_refusals'),'pool':('pool_rejections','error_fraction'),'cpu':('work_count','latency_ms'),'memory':('allocation_refusals','error_fraction'),'disk':('quota_refusals','error_fraction'),'service':('health_fail','error_fraction'),'query':('latency_ms','max_ms','pool_rejections')}
        return {k:o[k] for k in fields[name] if k in o}
class Supervisor:
    def __init__(self,tools,provider=None):self.tools=tools;self.provider=provider or MockProvider()
    def route(self,s):
        if s['budget']<=0:return {'next_tool':'finish','status':'BUDGET_EXHAUSTED'}
        tool=self.provider.select(s)
        if tool not in {'health','pool','cpu','memory','disk','service','query','finish'}:raise PermissionError('provider tool denied')
        return {'next_tool':tool}
    def collect(self,s):
        o=self.tools.call(s['case_id'],s['next_tool']);return {'evidence':s.get('evidence',[])+[{'tool':s['next_tool'],'observation':o}], 'budget':s['budget']-1}
    def assess(self,s):
        o=s['evidence'][0]['observation'] if s.get('evidence') else {}
        later=s['evidence'][1:] if s.get('evidence') else []
        corroborated={k for item in later for k,v in item['observation'].items() if (v>1 if k=='latency_ms' else bool(v))}
        keys={'pool exhaustion':'pool_rejections','CPU work':'work_count','memory pressure':'allocation_refusals','storage quota':'quota_refusals','service failure':'health_fail','slow query':'latency_ms'}
        support={k:float(o.get(v,0)>0) for k,v in keys.items()}
        support['service failure']=float(bool(o.get('health_fail')) and not any(o.get(k) for k in ('pool_rejections','allocation_refusals','quota_refusals')))
        support['slow query']=float(o.get('latency_ms',0)>1 and not o.get('work_count'))
        h=sorted([{'cause':n,'support':v+float(bool(v and keys[n] in corroborated)),'corroborated':bool(v and keys[n] in corroborated)} for n,v in support.items()],key=lambda x:-x['support'])
        r=Retrieval(); citations=r.refined(s['description'],h,case_id=s['case_id'])
        return {'hypotheses':h,'citations':citations,'status':s.get('status','REVIEW_REQUIRED') if o else 'NO_EVIDENCE'}
    def run(self,state):
        s=dict(state);s['profile']='mock_direct_fallback'
        if not isinstance(s.get('budget'),int) or not 0<=s['budget']<=8:raise ValueError('diagnostic budget out of bounds')
        while True:
            s.update(self.route(s))
            if s['next_tool']=='finish':break
            s.update(self.collect(s))
        s.update(self.assess(s));return s
    def graph(self,checkpointer=None):
        from langgraph.graph import StateGraph,START,END
        g=StateGraph(State);g.add_node('supervisor',self.route);g.add_node('diagnostic',self.collect);g.add_node('assessment',self.assess);g.add_edge(START,'supervisor');g.add_conditional_edges('supervisor',lambda s:'assessment' if s['next_tool']=='finish' else 'diagnostic',{'assessment':'assessment','diagnostic':'diagnostic'});g.add_edge('diagnostic','supervisor');g.add_edge('assessment',END);return g.compile(checkpointer=checkpointer,interrupt_before=['assessment'] if checkpointer else [])
