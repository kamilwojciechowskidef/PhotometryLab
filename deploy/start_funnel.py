"""Validate the direct no-auth Funnel plan; publish only with explicit --activate."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.check_funnel_security import TARGET, check_runtime, command


def plan(*, activate=False, run=command, check=check_runtime):
    report = check()
    if report.get('status') != 'PASS' or report.get('authentication') != 'none' or report.get('target') != TARGET:
        raise ValueError('The direct no-auth application acceptance must pass.')
    existing = json.loads(run(['tailscale', 'serve', 'status', '--json']))
    if any(existing.get(key) for key in ('TCP', 'Web', 'AllowFunnel', 'Foreground')):
        raise ValueError('Existing Serve/Funnel routes require review; no routes were changed.')
    activation = ['tailscale', 'funnel', '--bg', '--https=443', TARGET]
    if activate:
        run(activation)
    return {'status': 'PASS', 'authentication': 'none', 'target': TARGET,
            'activated': activate, 'activation_command': activation,
            'public_access': 'Anyone on the Internet can use the application after activation.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--activate', action='store_true', help='Publish the application publicly without authentication')
    args = parser.parse_args()
    try:
        print(json.dumps(plan(activate=args.activate), indent=2))
        return 0
    except Exception as error:
        print(json.dumps({'status': 'FAIL', 'error_type': type(error).__name__,
                          'activation_requested': args.activate,
                          'activated': None if args.activate else False}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
