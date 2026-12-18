"""Case ACL persisted in the same SQLite connection; local single-process fallback."""
class Access:
    def __init__(self,engine):
        self.e=engine
    def create(self,p,description,source='manual',key=None):
        if p.role!='HR01':raise PermissionError('operator required')
        with self.e.lock:
            c=self.e.create(description,source,f'{p.user_id}:{key}' if key else None,owner_id=p.user_id)
            self.require(p,c['id']);return c
    def require(self,p,cid):
        with self.e.lock:
            stored=self.e.db.execute('select role from principals where id=?',(p.user_id,)).fetchone()
            if not stored or stored[0]!=p.role:raise PermissionError('unregistered or changed identity')
            if not self.e.db.execute('select 1 from case_acl where case_id=? and user_id=?',(cid,p.user_id)).fetchone():raise PermissionError('case access denied')
    def assign(self,p,cid,uid):
        if p.role!='HR01' or uid==p.user_id:raise PermissionError('distinct assignee required')
        with self.e.lock:
            self.require(p,cid)
            try:
                self.e.ensure_principal(uid,'HR02');self.e.db.execute('insert or ignore into case_acl values(?,?)',(cid,uid));self.e.db.commit()
            except Exception:self.e.db.rollback();raise
    def decide(self,p,cid,decision,plan_hash):
        self.require(p,cid)
        if p.role!='HR02':raise PermissionError('approver required')
        return self.e.decide(cid,p.user_id,p.role,decision,plan_hash)
