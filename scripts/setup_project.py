"""Guided, non-destructive setup for a dedicated local development instance."""
import argparse
import getpass
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from scripts.launch_application import ensure_docker, ensure_ollama, save_database_password

ROOT = Path(__file__).resolve().parents[1]
CONTAINER = 'p05-postgres'


def run(*args, env=None, capture=False):
    result = subprocess.run(args, env=env, check=True, text=True, capture_output=capture)
    return result.stdout if capture else result.returncode


def sql(statement, database='postgres'):
    return run('docker', 'exec', CONTAINER, 'psql', '-X', '-v', 'ON_ERROR_STOP=1',
               '-U', 'postgres', '-d', database, '-Atc', statement, capture=True).strip()


def ask(message):
    return input(message + ' [y/N]: ').strip().lower() == 'y'


def password(label):
    value = getpass.getpass(label + ': ')
    if not value.strip():
        raise RuntimeError('A non-empty password is required.')
    return value


def db_url(role, pwd, database):
    return URL.create('postgresql+psycopg', username=role, password=pwd,
                      host='127.0.0.1', port=5433, database=database).render_as_string(hide_password=False)


def module(name, *args, env=None):
    run(sys.executable, '-m', name, *args, env=env)


def configure_credentials():
    ensure_docker()
    app = password('Existing p05_app password')
    runtime = dict(os.environ, P05_DATABASE_URL=db_url('p05_app', app, 'p05_db'), P05_STORE='postgres', P05_RETRIEVAL_BACKEND='postgres')
    module('scripts.check_store', env=runtime)
    save_database_password(app)
    print('SUCCESS - Validated application credentials saved locally. No password prompt at launch.')


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser()
    parser.add_argument('--credentials-only', action='store_true', help='Validate and save existing application credentials without rerunning setup')
    if parser.parse_args().credentials_only:
        configure_credentials()
        return
    # Never replace a container or volume. Only create on an unambiguous fresh installation.
    names = run('docker', 'ps', '-a', '--format', '{{.Names}}', capture=True).splitlines()
    if CONTAINER not in names:
        volumes = run('docker', 'volume', 'ls', '--format', '{{.Name}}', capture=True).splitlines()
        if 'p05_pgdata' in volumes:
            raise RuntimeError('Existing p05_pgdata volume without expected container. Recover the container manually; do not delete the volume.')
        if not ask('Create the dedicated PostgreSQL 18 + pgvector container on 127.0.0.1:5433?'):
            raise RuntimeError('Database creation declined.')
        env = dict(os.environ, POSTGRES_PASSWORD=password('New container administrator password'))
        run('docker', 'pull', 'pgvector/pgvector:pg18')
        run('docker', 'run', '-d', '--name', CONTAINER, '-e', 'POSTGRES_PASSWORD', '-p', '127.0.0.1:5433:5432', '-v', 'p05_pgdata:/var/lib/postgresql', 'pgvector/pgvector:pg18', env=env)
        del env
    ensure_docker()
    ports = run('docker', 'port', CONTAINER, '5432/tcp', capture=True).strip().splitlines()
    if ports != ['127.0.0.1:5433']:
        raise RuntimeError('Unexpected database port binding; expected only 127.0.0.1:5433.')
    roles = set(sql("SELECT rolname FROM pg_roles WHERE rolname IN ('p05_migrator','p05_app')").splitlines())
    exists = sql("SELECT 1 FROM pg_database WHERE datname='p05_db'") == '1'
    if not roles and not exists:
        print('Initial provisioning: choose separate passwords for p05_migrator and p05_app when prompted.')
        run('docker', 'cp', 'db/provision.psql', CONTAINER + ':/tmp/p05-provision.psql')
        run('docker', 'exec', '-it', CONTAINER, 'psql', '-X', '-U', 'postgres', '-d', 'postgres', '-f', '/tmp/p05-provision.psql')
    elif roles != {'p05_migrator', 'p05_app'} or not exists:
        raise RuntimeError('Partial database provisioning detected. Inspect existing roles and database manually; no passwords were reset.')
    else:
        print('Existing database and roles retained; passwords will not be reset.')
    migrator = password('Existing p05_migrator password')
    app = password('Existing p05_app password')
    env = dict(os.environ, P05_DATABASE_URL=db_url('p05_migrator', migrator, 'p05_db'))
    module('alembic', 'upgrade', 'head', env=env)
    module('scripts.grant_runtime', env=env)
    module('scripts.seed_runbooks', env=env)
    runtime = dict(os.environ, P05_DATABASE_URL=db_url('p05_app', app, 'p05_db'), P05_STORE='postgres', P05_RETRIEVAL_BACKEND='postgres')
    module('scripts.check_store', env=runtime)
    engine = create_engine(runtime['P05_DATABASE_URL'])
    try:
        with engine.connect() as conn:
            count = conn.execute(text('select count(*) from runbooks where embedding is not null')).scalar_one()
            if count < 20:
                raise RuntimeError('Expected at least 20 seeded runbook vectors.')
            print(f'Runbook vectors verified: {count}')
    finally:
        engine.dispose()
    test = dict(os.environ, P05_STORE='sqlite', P05_RETRIEVAL_BACKEND='memory', P05_REASONING_PROVIDER='mock', P05_ALLOW_LOCAL_LLM='0', P05_DIAGNOSTIC_TRANSPORT='direct', P05_MODEL_ORIGIN='supplied')
    for key in ('P05_DATABASE_URL','P05_TEST_POSTGRES_URL','P05_SQLITE_PATH'):
        test.pop(key, None)
    if ask('Create or reuse the separate p05_test_db for PostgreSQL regression tests?'):
        if not sql("SELECT 1 FROM pg_database WHERE datname='p05_test_db'"):
            sql('CREATE DATABASE p05_test_db OWNER p05_migrator')
        sql('CREATE EXTENSION IF NOT EXISTS vector', 'p05_test_db')
        test_url = db_url('p05_migrator', migrator, 'p05_test_db')
        module('alembic', 'upgrade', 'head', env=dict(env, P05_DATABASE_URL=test_url))
        test['P05_TEST_POSTGRES_URL'] = test_url
    else:
        print('SKIPPED: optional PostgreSQL integration tests.')
    if ask('Start and verify optional isolated Redis laboratory service?'):
        redis_env = dict(os.environ, P05_LAB_DB_PASSWORD=secrets.token_urlsafe(24))
        run('docker', 'compose', '-p', 'p05lab', 'up', '-d', 'redis', env=redis_env)
        for _ in range(30):
            result = subprocess.run(['docker','compose','-p','p05lab','exec','-T','redis','redis-cli','ping'], env=redis_env, capture_output=True, text=True)
            if result.returncode == 0 and result.stdout.strip() == 'PONG':
                print('Redis PONG verified.'); break
            time.sleep(1)
        else: raise RuntimeError('Redis readiness failed.')
    else:
        print('SKIPPED: optional Redis laboratory service (not required by presentation runtime).')
    # Ollama must be running for the CLI pull; Windows installer starts it by default.
    try:
        ensure_ollama()
    except RuntimeError as exc:
        if 'ollama pull' not in str(exc).lower(): raise
        run('ollama', 'pull', 'qwen2.5:1.5b')
        ensure_ollama()
    module('scripts.test_model', '--origin', 'supplied', env=test)
    module('pytest', '-q', '-rs', env=test)
    if ask('Run actual local Ollama seven-scenario verification (CPU inference)?'):
        module('scripts.local_llm_verify', env=test)
    else:
        print('SKIPPED: actual local LLM verification; run from the training/test menu later.')
    save_database_password(app)
    print('Setup complete. Validated application credentials saved in .launch.local.json; keep it private. Project_RUN.cmd needs no password prompt.')


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('Setup cancelled. Existing data retained.'); sys.exit(1)
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print('Setup failed:', str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__); sys.exit(1)
    except Exception as exc:
        print('Setup failed:', type(exc).__name__, '- check database credentials and configuration.'); sys.exit(1)
