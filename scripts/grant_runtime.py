"""Run explicitly using migration-owner URL after Alembic head; grants only runtime tables."""
import os
from sqlalchemy import create_engine,text
DDL=[
'GRANT SELECT ON alembic_version TO p05_app',
'GRANT SELECT, INSERT, UPDATE ON cases, principals, case_acl, grants, actions TO p05_app',
'GRANT SELECT, INSERT ON audit_events TO p05_app',
'GRANT USAGE, SELECT ON SEQUENCE audit_events_seq_seq TO p05_app',
'GRANT SELECT ON runbooks TO p05_app',
]
if __name__=='__main__':
    try:
        db=create_engine(os.environ['P05_DATABASE_URL'])
        with db.begin() as conn:
            if conn.execute(text('select version_num from alembic_version')).scalar_one()!='0002_runtime':raise ValueError('migration head required')
            for sql in DDL:conn.execute(text(sql))
    except Exception as exc:
        print('FAIL - runtime grants:',type(exc).__name__);raise SystemExit(1)
    print('Runtime grants applied to p05_app.')
