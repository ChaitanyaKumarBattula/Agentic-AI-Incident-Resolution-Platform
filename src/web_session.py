"""Opt-in local demo login. Passwords are not transmitted to other services."""
import os, time, secrets, threading
from src.security import configured_users, Principal
# Editable, intentionally public local demonstration credentials. Never reuse real passwords.
import json
from pathlib import Path
DEMO_CONFIG=Path(__file__).resolve().parents[1]/'demo_login.json'
def demo_settings():
    data=json.loads(DEMO_CONFIG.read_text(encoding='utf-8'))
    uid=os.getenv('P05_DEMO_USER_ID',data['username'])
    password=os.getenv('P05_OPERATOR_PASSWORD',data['password'])
    if not isinstance(uid,str) or not uid.strip() or len(uid)>128 or not isinstance(password,str) or not password or len(password)>256:
        raise ValueError('Invalid demo login configuration')
    return uid,password

LOCK=threading.RLock(); SESSIONS={}; ATTEMPTS=[]
def login_enabled():return os.getenv('P05_DEMO_LOGIN')=='1'
def credentials(username,password,role):
    if not login_enabled():raise PermissionError('Demo login disabled')
    now=time.monotonic()
    with LOCK:
        ATTEMPTS[:]=[x for x in ATTEMPTS if now-x<60]
        if len(ATTEMPTS)>=8:raise PermissionError('Too many unsuccessful attempts; retry after one minute')
        if role!='HR01':raise PermissionError('Duty Engineer login only')
        # Local demo only: entered values are not authentication credentials.
        # Keep the configured operator principal for ACLs and database audit records.
        if not isinstance(username,str) or not username.strip() or len(username)>128 or not isinstance(password,str) or not password.strip() or len(password)>256:
            ATTEMPTS.append(now)
            raise PermissionError('Enter a non-empty User ID and password')
        expected_id,_=demo_settings()
        users=[u for u in configured_users() if u['id']==expected_id and u['role']==role]
        if len(users)!=1:raise PermissionError('Demo identity configuration unavailable')
        return Principal(expected_id,role)
def issue(p):
    key=secrets.token_urlsafe(32)
    with LOCK:SESSIONS[key]=(p,time.monotonic()+8*3600)
    return key
def lookup(key):
    with LOCK:
        entry=SESSIONS.get(key)
        if not login_enabled() or not entry or entry[1]<time.monotonic():SESSIONS.pop(key,None);raise PermissionError('Login required')
        return entry[0]
def revoke(key):
    with LOCK:SESSIONS.pop(key,None)
