"""Optional actual protocol client, bounded per invocation. No direct fallback on error."""
import asyncio,sys,os,json,tempfile,math
from pathlib import Path
from src.lab import FEATURES
NAMES={'health','pool','cpu','memory','disk','service','query'}
async def diagnostic(case_id,name,snapshot_path=None,request_case_id=None):
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    if name not in NAMES:raise PermissionError('tool denied')
    env={**{k:os.environ[k] for k in ('PATH','SYSTEMROOT','WINDIR','TEMP','TMP','HOME','USERPROFILE','LANG') if k in os.environ},'P05_MCP_CASE_ID':case_id}
    if snapshot_path:env['P05_MCP_SNAPSHOT_PATH']=str(snapshot_path)
    params=StdioServerParameters(command=sys.executable,args=['-m','src.mcp_server'],env=env)
    async with asyncio.timeout(10):
        async with stdio_client(params) as (r,w):
            async with ClientSession(r,w) as session:
                await session.initialize();listed=await session.list_tools()
                if {t.name for t in listed.tools}!={'diagnostic'}:raise RuntimeError('unexpected tool inventory')
                result=await session.call_tool('diagnostic',{'case_id':request_case_id or case_id,'name':name})
                if result.isError:raise RuntimeError('diagnostic failed')
                return result
class MCPDiagnosticTools:
    def __init__(self,case_id,sampler):self.case_id=case_id;self.sampler=sampler
    def call(self,case_id,name):
        if case_id!=self.case_id or name not in NAMES:raise PermissionError('scope or tool denied')
        raw=self.sampler();obs={k:raw[k] for k in FEATURES}
        if not all(type(v) in (int,float) and math.isfinite(v) for v in obs.values()):raise ValueError('invalid observation')
        with tempfile.TemporaryDirectory(prefix='p05-mcp-') as tmp:
            p=Path(tmp)/'snapshot.json';p.write_text(json.dumps({'case_id':case_id,'observation':obs}),encoding='utf-8')
            result=asyncio.run(diagnostic(case_id,name,p))
        data=getattr(result,'structuredContent',None)
        if not isinstance(data,dict):
            texts=[i.text for i in result.content if getattr(i,'type',None)=='text'];data=json.loads(texts[0]) if len(texts)==1 else None
        if isinstance(data,dict) and set(data)=={'result'}:data=data['result']
        from src.agentic import DiagnosticTools
        expected=DiagnosticTools(case_id,lambda:obs).call(case_id,name)
        if not isinstance(data,dict) or data!=expected:raise ValueError('MCP observation schema or integrity mismatch')
        return data
