"""Read-only MCP stdio diagnostic server. Default is a normal fixture; optional
snapshot contains measurements only, produced by the case-scoped parent harness.
No target paths or write operations are accepted as tool arguments.
"""
from mcp.server.fastmcp import FastMCP
from src.lab import Lab,FEATURES
from src.agentic import DiagnosticTools
import os,json,math
from pathlib import Path
mcp=FastMCP('p05-read-only')
case=os.environ['P05_MCP_CASE_ID']
path=os.getenv('P05_MCP_SNAPSHOT_PATH')
if path:
    p=Path(path)
    if p.stat().st_size>8192:raise ValueError('snapshot too large')
    raw=json.loads(p.read_text(encoding='utf-8'))
    if raw.get('case_id')!=case or set(raw.get('observation',{}))!=set(FEATURES):raise ValueError('snapshot schema/scope mismatch')
    obs=raw['observation']
    if not all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in obs.values()):raise ValueError('invalid observation')
    sampler=lambda:dict(obs)
else:
    lab=Lab();sampler=lab.sample
tools=DiagnosticTools(case,sampler)
@mcp.tool()
def diagnostic(case_id:str,name:str)->dict:
    """Read bounded measured fixture observations for the assigned case only."""
    return tools.call(case_id,name)
if __name__=='__main__':mcp.run(transport='stdio')
