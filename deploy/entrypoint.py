"""Load a Docker secret and fail closed before serving the demonstration."""
import os
from pathlib import Path
import sys

sys.path.insert(0, '/app')
import psycopg

url = Path('/run/secrets/database_url').read_text(encoding='utf-8').strip()
with psycopg.connect(url, connect_timeout=10,
                     options='-c default_transaction_read_only=on') as connection:
    with connection.cursor() as cursor:
        cursor.execute("SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname=current_user")
        if any(cursor.fetchone()):
            raise RuntimeError('Demonstration requires an unprivileged PostgreSQL role')
        cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname='photolab' AND "
                       "(has_table_privilege(current_user, quote_ident(schemaname)||'.'||quote_ident(tablename), 'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER'))")
        if cursor.fetchone():
            raise RuntimeError('Demonstration role has write privileges')
        cursor.execute("SELECT 1 FROM pg_namespace WHERE nspname NOT LIKE 'pg_%' "
                       "AND has_schema_privilege(current_user, oid, 'CREATE') LIMIT 1")
        if cursor.fetchone():
            raise RuntimeError('Demonstration role can create schema objects')
        cursor.execute("SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace "
                       "WHERE p.prosecdef AND n.nspname NOT IN ('pg_catalog','information_schema') "
                       "AND has_function_privilege(current_user,p.oid,'EXECUTE') LIMIT 1")
        if cursor.fetchone():
            raise RuntimeError('Demonstration role can execute an unaudited SECURITY DEFINER function')
for variable, filename in (
    ('PHOTOLAB_FOURIER_INDEX_DIR', 'manifest.json'),
    ('PHOTOLAB_FOURIER_MODEL_DIR', 'pca-32.npz'),
    ('PHOTOLAB_ML_MODEL_DIR', 'clustering.json'),
    ('PHOTOLAB_ML_RESULTS_DIR', 'representatives.json'),
):
    root = os.environ.get(variable, '')
    if not root or not (Path(root) / filename).is_file():
        raise RuntimeError(f'Missing configured artifact: {variable}')
os.environ['DATABASE_URL'] = url
os.environ['PGOPTIONS'] = '-c default_transaction_read_only=on'
os.environ['PHOTOLAB_DEMO_MODE'] = '1'
os.environ.pop('PHOTOLAB_NUMERIC_INDEX', None)
os.execvp(sys.executable, [sys.executable, '-m', 'streamlit', 'run', 'app.py',
    '--server.address=0.0.0.0', '--server.port=8501', '--server.headless=true',
    '--server.fileWatcherType=none', '--server.maxUploadSize=5',
    '--browser.gatherUsageStats=false', '--server.enableXsrfProtection=true',
    '--client.showErrorDetails=none'])
