"""Public HTTPS targets follow DNS while remaining isolated from private networks."""
import ipaddress
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from services.monitoring.probe import ProbeResult, probe


def target(host='project.example', kind='https', scope='public_web'):
    return SimpleNamespace(host=host, service_type=kind, authorized=True, enabled=True,
                           port=443, path='/', timeout_seconds=2, target_scope=scope)


@pytest.mark.anyio
@pytest.mark.parametrize('address', ['93.184.215.14', '2606:4700::1111'])
async def test_explicit_https_hostname_tracks_public_dns(monkeypatch, address):
    monkeypatch.delenv('MONITOR_ALLOWED_HOSTS', raising=False)
    monkeypatch.setenv('ALLOWED_NETWORKS', '127.0.0.1/32')
    monkeypatch.setattr('services.monitoring.probe.resolve_host_addresses',
                        lambda host: [ipaddress.ip_address(address)])
    connect = Mock(return_value=ProbeResult(True, http_status=200))
    monkeypatch.setattr('services.monitoring.probe._http_or_tls', connect)
    result = await probe(target())
    assert result.ok
    assert connect.call_args.args[:2] == ('project.example', address)


@pytest.mark.anyio
@pytest.mark.parametrize('address', ['127.0.0.1', '10.0.0.1', '169.254.169.254',
                                    '::1', '::ffff:127.0.0.1', '224.0.0.1', 'ff02::1',
                                    '0.0.0.0', '100.64.0.1', '192.0.2.1', 'fec0::1', 'fc00::1'])
async def test_public_hostname_rejects_mixed_or_private_dns(monkeypatch, address):
    # A public-host rule must reject private DNS even if a LAN CIDR is also configured.
    monkeypatch.setenv('ALLOWED_NETWORKS', '127.0.0.1/32,10.0.0.0/8')
    monkeypatch.setattr('services.monitoring.probe.resolve_host_addresses', lambda host: [
        ipaddress.ip_address('93.184.215.14'), ipaddress.ip_address(address)])
    connect = Mock(side_effect=AssertionError('Must not connect'))
    monkeypatch.setattr('services.monitoring.probe._http_or_tls', connect)
    result = await probe(target())
    assert result.error_code == 'TARGET_REJECTED'
    connect.assert_not_called()


@pytest.mark.anyio
@pytest.mark.parametrize('scope,kind', [('network', 'https'),
    ('public_web', 'tcp'), ('public_web', 'icmp'), ('public_web', 'dns')])
async def test_public_permission_does_not_expand_network_or_other_protocols(monkeypatch, scope, kind):
    monkeypatch.setenv('ALLOWED_NETWORKS', '127.0.0.1/32')
    monkeypatch.setattr('services.monitoring.probe.resolve_host_addresses',
                        lambda host: [ipaddress.ip_address('93.184.215.14')])
    result = await probe(target(kind=kind, scope=scope))
    assert result.error_code == 'TARGET_REJECTED'


@pytest.mark.anyio
async def test_tls_hostname_permission_keeps_certificate_validation(monkeypatch):
    import ssl
    monkeypatch.setenv('ALLOWED_NETWORKS', '127.0.0.1/32')
    monkeypatch.setattr('services.monitoring.probe.resolve_host_addresses',
                        lambda host: [ipaddress.ip_address('93.184.215.14')])
    monkeypatch.setattr('services.monitoring.probe._http_or_tls',
                        Mock(side_effect=ssl.SSLCertVerificationError('invalid certificate')))
    assert (await probe(target(kind='tls'))).error_code == 'TLS_CERT_INVALID'


@pytest.mark.anyio
async def test_public_target_resolves_again_and_pins_each_new_dns_answer(monkeypatch):
    answers = iter(['93.184.215.14', '93.184.215.15'])
    monkeypatch.setattr('services.monitoring.probe.resolve_host_addresses',
                        lambda host: [ipaddress.ip_address(next(answers))])
    connect = Mock(return_value=ProbeResult(True, http_status=200))
    monkeypatch.setattr('services.monitoring.probe._http_or_tls', connect)
    assert (await probe(target())).ok
    assert (await probe(target())).ok
    assert [call.args[1] for call in connect.call_args_list] == ['93.184.215.14', '93.184.215.15']
