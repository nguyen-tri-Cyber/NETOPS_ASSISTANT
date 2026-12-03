"""HTTP services need not implement HEAD to be healthy."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from services.monitoring.probe import _http_or_tls


@pytest.mark.parametrize('status', [200, 503])
def test_http_probe_reads_get_status(status):
    methods = []

    class Handler(BaseHTTPRequestHandler):
        def do_HEAD(self):
            methods.append('HEAD')
            self.send_response(405)
            self.end_headers()

        def do_GET(self):
            methods.append('GET')
            self.send_response(status)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = _http_or_tls('localhost', '127.0.0.1', server.server_port, '/health', 2, 'http')
        assert result.http_status == status
        assert result.ok is (status == 200)
        assert methods == ['HEAD', 'GET']
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
