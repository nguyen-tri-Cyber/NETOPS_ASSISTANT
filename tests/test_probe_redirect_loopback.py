"""Ordinary HTTP redirects confined to synthetic IPv4 and IPv6 listeners."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import socket
from threading import Thread
from types import SimpleNamespace

import pytest

from services.monitoring.probe import probe


@contextmanager
def listener(address, handler):
    class Server(HTTPServer):
        address_family = socket.AF_INET6 if ":" in address else socket.AF_INET

    try:
        server = Server((address, 0), handler)
    except OSError as exc:
        if ":" in address:
            pytest.skip(f"IPv6 loopback is unavailable: {exc}")
        raise
    with server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join()


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("address", ["127.0.0.1", "::1"])
async def test_probe_reports_http_redirect_without_visiting_location(monkeypatch, address):
    received = []
    monkeypatch.setenv("ALLOWED_NETWORKS", "127.0.0.1/32,::1/128")

    class Destination(BaseHTTPRequestHandler):
        def do_HEAD(self):
            received.append(self.path)
            self.send_response(200)
            self.end_headers()

    class Redirect(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.send_response(308)
            self.send_header("Location", location)
            self.end_headers()

    with listener(address, Destination) as destination:
        host = f"[{address}]" if ":" in address else address
        location = f"http://{host}:{destination}/another-resource"
        with listener(address, Redirect) as source:
            result = await probe(SimpleNamespace(
                host=address, port=source, path="/", service_type="http", target_scope="network",
                timeout_seconds=2, authorized=True, enabled=True,
            ))
    assert result.ok and result.http_status == 308
    assert received == []
