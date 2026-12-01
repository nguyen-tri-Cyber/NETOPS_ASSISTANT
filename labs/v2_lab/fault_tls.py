"""Isolated TLS target with switchable valid/expired lab certificates."""
import os
import socketserver
import ssl
from pathlib import Path

from labs.v2_lab.control import current


CERTS = Path(os.environ.get("LAB_CERTS_DIR", "/labcerts"))


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        expired = current().get("tls", "ok") == "expired"
        prefix = "expired_server" if expired else "server"
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(str(CERTS / f"{prefix}.crt"), str(CERTS / f"{prefix}.key"))
        try:
            with context.wrap_socket(self.request, server_side=True) as conn:
                conn.settimeout(2)
                conn.recv(1)
        except (OSError, ssl.SSLError):
            pass


if __name__ == "__main__":
    with socketserver.ThreadingTCPServer(("0.0.0.0", 8443), Handler) as server:
        server.serve_forever()
