"""Create the project roles, apply original migrations, grant and seed."""
import os,subprocess,sys
import psycopg
from psycopg import sql
from sqlalchemy.engine import URL
def url(user,pw):return URL.create('postgresql+psycopg',username=user,password=pw,host=os.environ['DB_HOST'],database='p05_db',query={'sslmode':'require'}).render_as_string(hide_password=False)
def main():
    with psycopg.connect(host=os.environ['DB_HOST'],dbname='p05_db',user='p05admin',password=os.environ['DB_MASTER_PASSWORD'],sslmode='require',autocommit=True) as c:
        c.execute('CREATE EXTENSION IF NOT EXISTS vector')
        for role,key in [('p05_migrator','DB_MIGRATOR_PASSWORD'),('p05_app','DB_PASSWORD')]:
            if not c.execute('SELECT 1 FROM pg_roles WHERE rolname=%s',(role,)).fetchone():c.execute(sql.SQL('CREATE ROLE {} LOGIN').format(sql.Identifier(role)))
            # SQL literal composed safely, never printed.
            c.execute(sql.SQL('ALTER ROLE {} PASSWORD {}').format(sql.Identifier(role),sql.Literal(os.environ[key])))
        c.execute('GRANT CONNECT ON DATABASE p05_db TO p05_migrator,p05_app')
        c.execute('GRANT USAGE, CREATE ON SCHEMA public TO p05_migrator')
        c.execute('GRANT USAGE ON SCHEMA public TO p05_app')
    env={**os.environ,'P05_DATABASE_URL':url('p05_migrator',os.environ['DB_MIGRATOR_PASSWORD'])}
    for cmd in [(sys.executable,'-m','alembic','upgrade','head'),(sys.executable,'-m','scripts.grant_runtime'),(sys.executable,'-m','scripts.seed_runbooks')]:
        subprocess.run(cmd,env=env,check=True)
if __name__=='__main__':main()
