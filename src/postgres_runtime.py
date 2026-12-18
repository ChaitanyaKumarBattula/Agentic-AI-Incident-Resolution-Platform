"""Single-worker PostgreSQL adapter for the existing case ledger.
Explicit opt-in; requires Alembic head and a least-privilege database role.
No database connection is attempted in the default SQLite mode.
"""
from sqlalchemy.engine import make_url

class Row(dict):
    def __getitem__(self,key):
        return list(self.values())[key] if isinstance(key,int) else super().__getitem__(key)

class Cursor:
    def __init__(self,cursor):self.cursor=cursor
    def _row(self,r):return None if r is None else Row(zip([c.name for c in self.cursor.description],r))
    def fetchone(self):return self._row(self.cursor.fetchone())
    def fetchall(self):return [self._row(r) for r in self.cursor.fetchall()]
    def __iter__(self):return iter(self.fetchall())

# Fixed statements, not user-provided SQL. PostgreSQL schema is defined by migrations.
SQL={
 'insert into events(case_id,ts,event,body) values(?,?,?,?)':'insert into audit_events(case_id,ts,event,body) values(%s,to_timestamp(%s),%s,cast(%s as jsonb))',
 'update cases set state=?,body=? where id=?':'update cases set state=%s,body=cast(%s as jsonb),revision=cast(cast(%s as jsonb)->>\'revision\' as integer) where id=%s',
 'insert into cases values(?,?,?,?)':'insert into cases(id,state,source_key,body) values(%s,%s,%s,cast(%s as jsonb))',
 'insert into grants values(?,?,?,?,?,0)':'insert into grants(id,case_id,plan_hash,actor,expires_at,used) values(%s,%s,%s,%s,to_timestamp(%s),false)',
 'select * from grants where id=?':'select id,case_id,plan_hash,actor,extract(epoch from expires_at) as expiry,used from grants where id=%s',
 'update grants set used=1 where id=?':'update grants set used=true where id=%s',
 'update grants set used=1 where case_id=?':'update grants set used=true where case_id=%s',
 'select * from events where case_id=? order by seq':'select seq,case_id,extract(epoch from ts)::double precision as ts,event,body::text as body from audit_events where case_id=%s order by seq',
 'insert or ignore into case_acl values(?,?)':'insert into case_acl(case_id,user_id) values(%s,%s) on conflict do nothing',
 'insert or ignore into principals values(?,?)':'insert into principals(id,role) values(%s,%s) on conflict do nothing',
 'update cases set owner_id=? where id=?':'update cases set owner_id=%s where id=%s',
}
# The remaining shared SQL is syntactically compatible after parameter translation.
SHARED={
 'select id,case_id from actions where status=\'INTENT\'',
 "update actions set status='UNVERIFIED' where id=?",
 'select body from cases where id=?','select id from cases where source_key=?',
 'select 1 from case_acl where case_id=? and user_id=?',
 'insert into actions values(?,?,?,?)','update actions set status=? where id=?',
 'select role from principals where id=?','select id from cases where state in (\'IN PROGRESS\',\'PENDING APPROVAL\')',
}

def translate(sql,args=()):
    if sql in SQL:
        if sql=='update cases set state=?,body=? where id=?':args=(args[0],args[1],args[1],args[2])
        return SQL[sql],args
    if sql in SHARED:return sql.replace('?','%s'),args
    raise ValueError('SQL not permitted by runtime adapter')

class PostgresConnection:
    def __init__(self,url):
        import psycopg
        u=make_url(url)
        if u.drivername not in ('postgresql','postgresql+psycopg'):raise ValueError('PostgreSQL URL required')
        self.conn=psycopg.connect(u.set(drivername='postgresql').render_as_string(hide_password=False),autocommit=True,connect_timeout=5)
        self.active=False
        try:
            row=self.conn.execute('select version_num from alembic_version').fetchone()
            if not row or row[0]!='0002_runtime':raise RuntimeError('Run Alembic migrations before starting PostgreSQL mode')
            if not self.conn.execute('select pg_try_advisory_lock(5010503)').fetchone()[0]:raise RuntimeError('Another P05 PostgreSQL worker is active')
        except Exception:self.conn.close();raise
    def execute(self,sql,args=()):
        if sql=='begin immediate':
            if self.active:raise RuntimeError('transaction already active')
            self.conn.execute('BEGIN');self.active=True;return None
        query,params=translate(sql,args)
        if not query.startswith('select') and not self.active:self.conn.execute('BEGIN');self.active=True
        try:return Cursor(self.conn.execute(query,params))
        except Exception:self.rollback();raise
    def commit(self):
        if self.active:self.conn.execute('COMMIT');self.active=False
    def rollback(self):
        if self.active:self.conn.execute('ROLLBACK');self.active=False
    def close(self):
        self.rollback();self.conn.close()
