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
os.environ['DATABASE_URL'] = url
os.environ['PGOPTIONS'] = '-c default_transaction_read_only=on'
os.environ['PHOTOLAB_DEMO_MODE'] = '1'
os.environ.pop('PHOTOLAB_NUMERIC_INDEX', None)
os.execvp(sys.executable, [sys.executable, '-m', 'streamlit', 'run', 'app.py',
    '--server.address=0.0.0.0', '--server.port=8501', '--server.headless=true',
    '--server.fileWatcherType=none', '--server.maxUploadSize=5',
    '--browser.gatherUsageStats=false', '--server.enableXsrfProtection=true'])
