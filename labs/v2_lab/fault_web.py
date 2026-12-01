"""Real lab HTTP service with controlled 503, delay and connection drops."""
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from labs.v2_lab.control import current


class Handler(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.respond()

    def do_GET(self):
        self.respond()

    def respond(self):
        mode = current().get("web", "ok")
        if mode == "latency":
            time.sleep(2)
        if mode == "drop":
            self.connection.close()
            return
        self.send_response(503 if mode == "503" else 200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(b"NETOPS V2 LAB")

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", int(os.getenv("LAB_PORT", "8080"))), Handler).serve_forever()
