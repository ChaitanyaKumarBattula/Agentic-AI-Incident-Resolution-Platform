"""Local individual token identities, not external IdP authentication."""
import os,json,secrets
from dataclasses import dataclass
@dataclass(frozen=True)
class Principal:
    user_id: str
    role: str

def configured_users():
    raw=os.getenv('P05_USERS_JSON')
    if raw:
        users=json.loads(raw)
    else:
        users=[{'id':'local-operator','role':'HR01','token':os.getenv('P05_OPERATOR_TOKEN','')},{'id':'local-approver','role':'HR02','token':os.getenv('P05_APPROVER_TOKEN','')}]
    if not isinstance(users,list) or not users: raise ValueError('Invalid users configuration')
    ids=[u['id'] for u in users]; tokens=[u['token'] for u in users]
    if len(set(ids))!=len(ids) or len(set(tokens))!=len(tokens) or any(not isinstance(t,str) or len(t)<20 for t in tokens) or any(not isinstance(u['id'],str) or not u['id'] or u['role'] not in ('HR01','HR02') for u in users): raise ValueError('Invalid users configuration')
    return users

def authenticate(header):
    if not header.startswith('Bearer '): raise PermissionError('Bearer required')
    token=header[7:]
    for u in configured_users():
        if secrets.compare_digest(token.encode(),u['token'].encode()): return Principal(u['id'],u['role'])
    raise PermissionError('Unauthorized')
