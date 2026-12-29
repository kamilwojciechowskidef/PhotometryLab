"""Read-only acceptance of the loopback demonstration without user authentication.

Does not enable Funnel, build images, change services or require account secrets.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
TARGET = 'http://127.0.0.1:8501'
APP = 'photometrylab-app-1'
STEP = 'configuration'


def command(args):
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def validate_container(row):
    """Validate the existing deployment boundary, without disclosing its env."""
    config = row['HostConfig']
    published = {key: value for key, value in config['PortBindings'].items() if value}
    if published != {'8501/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '8501'}]}:
        raise ValueError('The application must publish only 127.0.0.1:8501.')
    if row['State'].get('Health', {}).get('Status') != 'healthy':
        raise ValueError('The application must be healthy.')
    env = dict(entry.split('=', 1) for entry in row['Config']['Env'])
    if env.get('PHOTOLAB_DEMO_MODE') != '1':
        raise ValueError('Demo mode must remain enabled.')
    if not config['ReadonlyRootfs'] or any(mount['RW'] for mount in row['Mounts']):
        raise ValueError('The root filesystem and persistent mounts must remain read-only.')
    if (config['NanoCpus'], config['Memory'], config['PidsLimit']) != (8_000_000_000, 12 * 1024**3, 256):
        raise ValueError('The accepted CPU, memory and PID limits must be preserved.')
    if 'ALL' not in config.get('CapDrop', []) or not any(
            value.startswith('no-new-privileges') for value in config.get('SecurityOpt', [])):
        raise ValueError('Container privilege restrictions must be preserved.')


def database_role_check():
    # Same read-only checks as deploy/entrypoint.py; the URI stays inside Docker.
    code = '''import json,psycopg
from pathlib import Path
with psycopg.connect(Path('/run/secrets/database_url').read_text().strip(),connect_timeout=10,
                     options='-c default_transaction_read_only=on') as connection:
 with connection.cursor() as cursor:
  cursor.execute('SHOW transaction_read_only');readonly=cursor.fetchone()[0]=='on'
  cursor.execute('SELECT rolsuper,rolcreatedb,rolcreaterole FROM pg_roles WHERE rolname=current_user')
  unprivileged=not any(cursor.fetchone())
  cursor.execute("SELECT 1 FROM pg_tables WHERE schemaname='photolab' AND has_table_privilege(current_user,quote_ident(schemaname)||'.'||quote_ident(tablename),'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER') LIMIT 1")
  no_table_writes=cursor.fetchone() is None
  cursor.execute("SELECT 1 FROM pg_namespace WHERE nspname NOT LIKE 'pg_%' AND has_schema_privilege(current_user,oid,'CREATE') LIMIT 1")
  no_create=cursor.fetchone() is None
  cursor.execute("SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE p.prosecdef AND n.nspname NOT IN ('pg_catalog','information_schema') AND has_function_privilege(current_user,p.oid,'EXECUTE') LIMIT 1")
  no_security_definer=cursor.fetchone() is None
print(json.dumps(dict(readonly=readonly,unprivileged=unprivileged,no_table_writes=no_table_writes,no_create=no_create,no_security_definer=no_security_definer)))
'''
    checks = json.loads(command(['docker', 'exec', APP, 'python', '-c', code]))
    if not checks or not all(checks.values()):
        raise ValueError('The existing PostgreSQL role must remain read-only and unprivileged.')
    return checks


def check_runtime():
    row = json.loads(command(['docker', 'inspect', APP]))[0]
    validate_container(row)
    if command(['docker', 'ps', '-a', '--filter', 'name=^photometrylab-auth-gateway-1$',
                '--format', '{{.Names}}']).strip():
        raise ValueError('The retired Caddy container must be removed.')
    for path in ('/', '/_stcore/health'):
        with urllib.request.urlopen(TARGET + path, timeout=30) as response:
            if response.status != 200 or response.headers.get('WWW-Authenticate'):
                raise ValueError('The application must be accessible without authentication.')
    return {'status': 'PASS', 'authentication': 'none', 'target': TARGET,
            'loopback_only': True, 'demo_mode': True, 'readonly_filesystem_and_mounts': True,
            'resource_limits_preserved': True, 'caddy_removed': True,
            'database_role': database_role_check()}


def smoke(catalogue_search=False):
    global STEP
    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(ROOT))
    from photolab.demo import make_ies, make_ldt

    result = {'sessions': [], 'isolation': False, 'catalogue_search_requested': catalogue_search}
    browser_errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        contexts, pages, exports = [], [], []
        try:
            def export(page, labels):
                button = next((page.get_by_role('button', name=label, exact=True)
                               for label in labels if page.get_by_role('button', name=label, exact=True).count()), None)
                if button is None:
                    raise ValueError('An expected export is unavailable.')
                with page.expect_download() as downloaded:
                    button.click()
                item = downloaded.value
                data = Path(item.path()).read_bytes()
                with urllib.request.urlopen(item.url, timeout=30) as response:
                    assert response.status == 200 and response.read() == data
                return data

            for index in range(2):
                STEP = f'session_{index}_open'
                context = browser.new_context(accept_downloads=True)
                contexts.append(context)
                page = context.new_page()
                pages.append(page)
                metric = {'files': 2 if index == 0 else 1, 'websocket_frames': 0}

                def websocket(ws, row=metric):
                    def received(_):
                        row['websocket_frames'] += 1
                    ws.on('framereceived', received)

                page.on('websocket', websocket)
                page.on('pageerror', lambda error: browser_errors.append(type(error).__name__))
                assert page.goto(TARGET).status == 200
                page.get_by_role('heading', name='1. Catalogue and file selection', exact=True).wait_for(timeout=90000)
                files = [{'name': f'no-auth-session-{index}.ies', 'mimeType': 'application/octet-stream',
                          'buffer': make_ies(f'No auth {index}', 'oval' if index == 0 else 'narrow')}]
                if index == 0:
                    files.append({'name': 'no-auth-session-0.ldt', 'mimeType': 'application/octet-stream',
                                  'buffer': make_ldt('No auth LDT', 'wide')})
                page.locator('input[type=file]').set_input_files(files)
                STEP = f'session_{index}_upload'
                page.get_by_role('button', name='Download quality report CSV', exact=True).wait_for(timeout=90000)
                checkbox = page.get_by_role('checkbox', name='Load ML predictions and representatives', exact=True)
                checkbox.scroll_into_view_if_needed()
                checkbox.focus()
                checkbox.press('Space')
                STEP = f'session_{index}_ml'
                page.get_by_role('button', name='Download ML results CSV', exact=True).wait_for(timeout=180000)
                quality = export(page, ['Download quality report CSV'])
                ml = export(page, ['Download ML results CSV'])
                assert f'no-auth-session-{index}.ies'.encode() in quality + ml
                exports.append((quality, ml))
                if index == 0:
                    STEP = 'local_ranking_export'
                    ranking = export(page, ['Download local comparison CSV', 'Download ranking CSV'])
                    assert b'no-auth-session-0.ldt' in ranking
                    metric['local_ranking_export'] = True
                    if catalogue_search:
                        STEP = 'catalogue_ranking'
                        page.get_by_role('button', name='Search indexed catalogue', exact=True).click()
                        download = page.get_by_role('button', name='Download catalogue search CSV', exact=True).or_(
                            page.get_by_role('button', name='Download indexed catalogue CSV', exact=True))
                        download.wait_for(timeout=180000)
                        assert len(export(page, ['Download catalogue search CSV', 'Download indexed catalogue CSV'])) > 100
                        metric['catalogue_ranking_export'] = True
                assert page.get_by_role('heading', name='Measured cluster representatives', exact=True).count() == 1
                assert metric['websocket_frames'] > 0 and not page.get_by_test_id('stException').count()
                result['sessions'].append(metric)
            for index, page in enumerate(pages):
                STEP = f'session_{index}_isolation'
                current = (export(page, ['Download quality report CSV']), export(page, ['Download ML results CSV']))
                assert current == exports[index]
                assert f'no-auth-session-{1-index}.'.encode() not in b''.join(current)
            assert not browser_errors
            result.update(isolation=True, browser_errors=0, anonymous_export_download=True)
        finally:
            for context in contexts:
                context.close()
            browser.close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'deploy/private/no-auth-local-report.json')
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--catalogue-search', action='store_true', help='One explicit indexed search during the smoke test')
    args = parser.parse_args()
    try:
        report = check_runtime()
        if args.smoke:
            report['smoke'] = smoke(args.catalogue_search)
    except Exception as error:
        report = {'status': 'FAIL', 'error_type': type(error).__name__, 'step': STEP}
        diagnostic = args.output.with_suffix('.error.txt')
        diagnostic.parent.mkdir(parents=True, exist_ok=True)
        diagnostic.write_text(str(error), encoding='utf-8')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    return 0 if report['status'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
