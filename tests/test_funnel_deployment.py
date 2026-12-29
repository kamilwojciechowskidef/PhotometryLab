"""Deployment boundaries and a default plan that must never publish anything."""
from copy import deepcopy
import json

import pytest

from deploy.start_funnel import plan
from scripts.check_funnel_security import TARGET, validate_container


@pytest.fixture
def container():
    return {'Config': {'Env': ['PHOTOLAB_DEMO_MODE=1']},
            'State': {'Health': {'Status': 'healthy'}},
            'Mounts': [{'Destination': '/sources', 'RW': False}],
            'HostConfig': {'PortBindings': {'8501/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '8501'}]},
                           'ReadonlyRootfs': True, 'NanoCpus': 8_000_000_000,
                           'Memory': 12 * 1024**3, 'PidsLimit': 256,
                           'CapDrop': ['ALL'], 'SecurityOpt': ['no-new-privileges:true']}}


def test_current_demo_boundary_is_accepted_without_credentials(container):
    before = deepcopy(container)
    validate_container(container)
    assert container == before


@pytest.mark.parametrize('address', ['0.0.0.0', '::', '192.0.2.1'])
def test_public_or_lan_binding_is_rejected(container, address):
    container['HostConfig']['PortBindings']['8501/tcp'][0]['HostIp'] = address
    with pytest.raises(ValueError, match='127.0.0.1'):
        validate_container(container)


@pytest.mark.parametrize('failure', ['extra_port', 'demo', 'root', 'mount', 'cpu', 'memory', 'pids', 'caps', 'privileges', 'health'])
def test_relaxed_demo_boundary_is_rejected(container, failure):
    if failure == 'extra_port':
        container['HostConfig']['PortBindings']['9999/tcp'] = [{'HostIp': '127.0.0.1', 'HostPort': '9999'}]
    elif failure == 'demo':
        container['Config']['Env'] = []
    elif failure == 'root':
        container['HostConfig']['ReadonlyRootfs'] = False
    elif failure == 'mount':
        container['Mounts'][0]['RW'] = True
    elif failure in ('cpu', 'memory', 'pids'):
        container['HostConfig'][{'cpu': 'NanoCpus', 'memory': 'Memory', 'pids': 'PidsLimit'}[failure]] = 0
    elif failure == 'caps':
        container['HostConfig']['CapDrop'] = []
    elif failure == 'privileges':
        container['HostConfig']['SecurityOpt'] = []
    else:
        container['State']['Health']['Status'] = 'unhealthy'
    with pytest.raises(ValueError):
        validate_container(container)


def accepted():
    return {'status': 'PASS', 'authentication': 'none', 'target': TARGET}


def test_default_plan_reads_routes_and_never_activates():
    calls = []
    def run(args):
        calls.append(args)
        return '{}'
    result = plan(run=run, check=accepted)
    assert result['activated'] is False
    assert result['target'] == 'http://127.0.0.1:8501'
    assert calls == [['tailscale', 'serve', 'status', '--json']]


def test_explicit_activation_targets_only_the_loopback_app():
    calls = []
    def run(args):
        calls.append(args)
        return '{}'
    assert plan(activate=True, run=run, check=accepted)['activated']
    assert calls[-1] == ['tailscale', 'funnel', '--bg', '--https=443', 'http://127.0.0.1:8501']


@pytest.mark.parametrize('key', ['TCP', 'Web', 'AllowFunnel', 'Foreground'])
def test_existing_routes_are_never_overwritten(key):
    calls = []
    def run(args):
        calls.append(args)
        return json.dumps({key: {'existing': True}})
    with pytest.raises(ValueError, match='Existing Serve/Funnel'):
        plan(activate=True, run=run, check=accepted)
    assert len(calls) == 1 and calls[0][1] == 'serve'


@pytest.mark.parametrize('report', [{'status': 'FAIL'}, {'status': 'PASS', 'authentication': 'basic', 'target': TARGET},
                                 {'status': 'PASS', 'authentication': 'none', 'target': 'http://127.0.0.1:8080'}])
def test_failed_or_wrong_acceptance_cannot_publish(report):
    def forbidden(args):
        pytest.fail('A failed check must not call Tailscale')
    with pytest.raises(ValueError):
        plan(activate=True, run=forbidden, check=lambda: report)
