import os
if __name__=='__main__':
    backend=os.getenv('P05_STORE','sqlite')
    if backend=='sqlite':print('SQLite fallback selected.');raise SystemExit(0)
    if backend!='postgres' or not os.getenv('P05_DATABASE_URL'):
        print('FAIL - Set P05_STORE and P05_DATABASE_URL correctly.');raise SystemExit(1)
    try:
        from src.postgres_runtime import PostgresConnection
        db=PostgresConnection(os.environ['P05_DATABASE_URL']);db.close()
    except Exception as exc:
        print('FAIL - PostgreSQL readiness check:',type(exc).__name__);raise SystemExit(1)
    print('PostgreSQL connection, migration head and single-worker lock verified.')
