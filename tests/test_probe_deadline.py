import asyncio
import ipaddress
import socketserver
import threading
import time
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from services.monitoring.probe import _http_or_tls, probe


@contextmanager
def slow_http(handler):
    class Server(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            try:
                request = self.request.recv(4096)
                handler(self.request, request)
            except OSError:
                pass

    with Server(('127.0.0.1', 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        thread.start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()
            thread.join()


def target(port, timeout):
    return SimpleNamespace(host='127.0.0.1', port=port, path='/', service_type='http',
                           timeout_seconds=timeout, authorized=True, enabled=True)


def test_drip_fed_status_cannot_extend_total_timeout():
    def drip(sock, request):
        for byte in b'HTTP/1.1 200 OK\r\n':
            sock.sendall(bytes([byte]))
            time.sleep(0.025)

    with slow_http(drip) as port:
        result = asyncio.run(probe(target(port, 0.15)))
    assert not result.ok
    assert result.error_code == 'TIMEOUT'


def test_dns_and_http_share_the_same_budget(monkeypatch):
    def resolve(host):
        time.sleep(0.16)
        return [ipaddress.ip_address('127.0.0.1')]

    def reply(sock, request):
        time.sleep(0.16)
        sock.sendall(b'HTTP/1.1 200 OK\r\n')

    monkeypatch.setattr('services.monitoring.probe.resolve_host_addresses', resolve)
    with slow_http(reply) as port:
        result = asyncio.run(probe(target(port, 0.25)))
    assert not result.ok
    assert result.error_code == 'TIMEOUT'


def test_head_fallback_keeps_the_original_deadline():
    def reply(sock, request):
        time.sleep(0.16)
        status = b'405 Method Not Allowed' if request.startswith(b'HEAD ') else b'200 OK'
        sock.sendall(b'HTTP/1.1 ' + status + b'\r\n')

    with slow_http(reply) as port:
        result = asyncio.run(probe(target(port, 0.25)))
    assert not result.ok
    assert result.error_code == 'TIMEOUT'


def test_tls_setup_consumes_budget_and_closes_raw_socket(monkeypatch):
    clock = [0.0]
    class Socket:
        closed = False
        def settimeout(self, seconds):
            pass
        def close(self):
            self.closed = True
    raw = Socket()
    def context(**kwargs):
        clock[0] = 1.1
        return SimpleNamespace(wrap_socket=lambda *a, **k: pytest.fail('TLS continued after deadline'))
    monkeypatch.setattr('services.monitoring.probe.time.perf_counter', lambda: clock[0])
    monkeypatch.setattr('services.monitoring.probe.socket.create_connection', lambda *a, **k: raw)
    monkeypatch.setattr('services.monitoring.probe.ssl.create_default_context', context)
    with pytest.raises(TimeoutError):
        _http_or_tls('localhost', '127.0.0.1', 443, '/', 1, 'https')
    assert raw.closed
