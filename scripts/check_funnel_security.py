"""Local authentication tests; does not install or activate Tailscale Funnel."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright
from photolab.demo import make_ies


def request_status(url, headers=None, data=None):
    req = urllib.request.Request(url, headers=headers or {}, data=data)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.status
    except urllib.error.HTTPError as error:
        error.close()
        return error.code


def basic(account, wrong=False):
    text = account['username'] + ':' + account['password'] + ('wrong' if wrong else '')
    return 'Basic ' + base64.b64encode(text.encode()).decode('ascii')


def main(args):
    origin = urllib.parse.urlsplit(args.url)
    if origin.scheme != 'http' or origin.hostname != '127.0.0.1' or origin.port != 8080:
        raise ValueError('This test is deliberately limited to the local authenticated gateway')
    accounts = json.loads(args.credentials.read_text(encoding='utf-8'))
    if len(accounts) != 2 or accounts[0]['username'] == accounts[1]['username']:
        raise ValueError('Two independent account fixtures are required')
    paths = ['/', '/_stcore/health', '/_stcore/stream', '/_stcore/upload_file/test/test',
             '/_stcore/download/test', '/media/test.jpg', '/static/test.js', '/../_stcore/health']
    for path in paths:
        assert request_status(args.url + path) == 401, path
    assert request_status(args.url + '/', {'Authorization': basic(accounts[0], wrong=True)}) == 401
    assert request_status(args.url + '/', {'Tailscale-User-Login': accounts[0]['username']}) == 401
    assert request_status(args.url + '/_stcore/upload_file/test/test', data=b'invalid') == 401
    websocket_headers = {'Connection': 'Upgrade', 'Upgrade': 'websocket',
                         'Sec-WebSocket-Version': '13',
                         'Sec-WebSocket-Key': base64.b64encode(b'0123456789abcdef').decode()}
    assert request_status(args.url + '/_stcore/stream', websocket_headers) == 401
    websocket_headers['Authorization'] = basic(accounts[0], wrong=True)
    assert request_status(args.url + '/_stcore/stream', websocket_headers) == 401
    assert request_status(args.url + '/_stcore/health', {'Authorization': basic(accounts[0])}) == 200

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        contexts = []
        websocket_frames = [0, 0]
        for i, account in enumerate(accounts):
            context = browser.new_context(http_credentials=account, accept_downloads=True)
            contexts.append(context)
            page = context.new_page()
            def on_websocket(ws, position=i):
                def frame(_):
                    websocket_frames[position] += 1
                ws.on('framereceived', frame)
            page.on('websocket', on_websocket)
            page.goto(args.url)
            page.get_by_role('heading', name='1. Catalogue and file selection', exact=True).wait_for(timeout=120000)
            filename = f'private-session-{i}.ies'
            page.locator('input[type=file]').set_input_files(
                {'name': filename, 'mimeType': 'application/octet-stream', 'buffer': make_ies(filename, 'oval')})
            button = page.get_by_role('button', name='Download quality report CSV', exact=True)
            button.wait_for(timeout=120000)
            with page.expect_download() as downloading:
                button.click()
            download = downloading.value
            data = Path(download.path()).read_text(encoding='utf-8-sig')
            assert filename in data and f'private-session-{1-i}.ies' not in data
            assert request_status(download.url) == 401
            assert not page.locator('[data-testid="stException"]').count()
        assert all(websocket_frames), 'Authorized WebSocket never delivered application data'
        for context in contexts:
            context.close()
        browser.close()

    root = Path(__file__).resolve().parents[1]
    report = {'result': 'PASS', 'test_only': not args.real_accounts,
              'anonymous_paths': len(paths), 'invalid_password_denied': True,
              'spoofed_identity_denied': True, 'anonymous_post_denied': True,
              'anonymous_and_invalid_websocket_denied': True, 'authorized_websockets': True,
              'anonymous_real_download_denied': True, 'two_account_session_isolation': True,
              'config_sha256': hashlib.sha256((root/'deploy/Caddyfile.funnel').read_bytes()).hexdigest(),
              'users_file': str(args.users.resolve()),
              'users_sha256': hashlib.sha256(args.users.read_bytes()).hexdigest()}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if not key.endswith('_file')}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8080')
    parser.add_argument('--credentials', type=Path, required=True, help='Private JSON array of two username/password objects')
    parser.add_argument('--users', type=Path, required=True, help='Exact users secret mounted by the gateway')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--real-accounts', action='store_true', help='Operator asserts these are the final reviewed accounts, not fixtures')
    main(parser.parse_args())
