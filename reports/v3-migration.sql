BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001_initial

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE principals (id text PRIMARY KEY, role text NOT NULL);

CREATE TABLE cases (id text PRIMARY KEY, owner_id text REFERENCES principals(id), state text NOT NULL, revision integer NOT NULL DEFAULT 0, body jsonb NOT NULL);

CREATE TABLE case_acl (case_id text REFERENCES cases(id), user_id text REFERENCES principals(id), PRIMARY KEY(case_id,user_id));

CREATE TABLE evidence (id text PRIMARY KEY, case_id text REFERENCES cases(id), body jsonb NOT NULL);

CREATE TABLE audit_events (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, case_id text REFERENCES cases(id), event text NOT NULL, ts timestamptz DEFAULT now(), body jsonb NOT NULL);

CREATE TABLE grants (id text PRIMARY KEY, case_id text REFERENCES cases(id), plan_hash text NOT NULL, actor text REFERENCES principals(id), expires_at timestamptz NOT NULL, used boolean NOT NULL DEFAULT false);

CREATE TABLE actions (id text PRIMARY KEY, grant_id text UNIQUE REFERENCES grants(id), case_id text REFERENCES cases(id), status text NOT NULL);

CREATE TABLE worker_leases (case_id text PRIMARY KEY REFERENCES cases(id), worker_id text NOT NULL, expires_at timestamptz NOT NULL);

CREATE TABLE checkpoints (id text PRIMARY KEY, case_id text REFERENCES cases(id), body jsonb NOT NULL);

CREATE TABLE runbooks (id text, revision integer, scope text NOT NULL, case_id text REFERENCES cases(id), status text NOT NULL, body text NOT NULL, embedding vector(512), PRIMARY KEY(id,revision));

INSERT INTO alembic_version (version_num) VALUES ('0001_initial') RETURNING alembic_version.version_num;

-- Running upgrade 0001_initial -> 0002_runtime

ALTER TABLE cases ADD COLUMN source_key text UNIQUE;

CREATE INDEX ix_audit_case_seq ON audit_events(case_id,seq);

CREATE INDEX ix_grants_case ON grants(case_id);

UPDATE alembic_version SET version_num='0002_runtime' WHERE alembic_version.version_num = '0001_initial';

COMMIT;

