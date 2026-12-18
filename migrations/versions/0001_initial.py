from alembic import op
revision='0001_initial'
down_revision=None
branch_labels=None
depends_on=None
DDL=[
'CREATE EXTENSION IF NOT EXISTS vector',
'CREATE TABLE principals (id text PRIMARY KEY, role text NOT NULL)',
'CREATE TABLE cases (id text PRIMARY KEY, owner_id text REFERENCES principals(id), state text NOT NULL, revision integer NOT NULL DEFAULT 0, body jsonb NOT NULL)',
'CREATE TABLE case_acl (case_id text REFERENCES cases(id), user_id text REFERENCES principals(id), PRIMARY KEY(case_id,user_id))',
'CREATE TABLE evidence (id text PRIMARY KEY, case_id text REFERENCES cases(id), body jsonb NOT NULL)',
'CREATE TABLE audit_events (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, case_id text REFERENCES cases(id), event text NOT NULL, ts timestamptz DEFAULT now(), body jsonb NOT NULL)',
'CREATE TABLE grants (id text PRIMARY KEY, case_id text REFERENCES cases(id), plan_hash text NOT NULL, actor text REFERENCES principals(id), expires_at timestamptz NOT NULL, used boolean NOT NULL DEFAULT false)',
'CREATE TABLE actions (id text PRIMARY KEY, grant_id text UNIQUE REFERENCES grants(id), case_id text REFERENCES cases(id), status text NOT NULL)',
'CREATE TABLE worker_leases (case_id text PRIMARY KEY REFERENCES cases(id), worker_id text NOT NULL, expires_at timestamptz NOT NULL)',
'CREATE TABLE checkpoints (id text PRIMARY KEY, case_id text REFERENCES cases(id), body jsonb NOT NULL)',
"CREATE TABLE runbooks (id text, revision integer, scope text NOT NULL, case_id text REFERENCES cases(id), status text NOT NULL, body text NOT NULL, embedding vector(512), PRIMARY KEY(id,revision))" ]
def upgrade():
    for ddl in DDL:op.execute(ddl)
def downgrade():
    for name in ['runbooks','checkpoints','worker_leases','actions','grants','audit_events','evidence','case_acl','cases','principals']:op.execute('DROP TABLE '+name)
