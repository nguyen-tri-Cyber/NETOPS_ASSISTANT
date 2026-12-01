"""Minimal A-record DNS lab server for lab.test, with NXDOMAIN/timeout faults."""
import socketserver
from labs.v2_lab.control import current


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        packet, sock = self.request
        if len(packet) < 17:
            return
        mode = current().get("dns", "ok")
        if mode == "timeout":
            return
        pos = 12
        while pos < len(packet) and packet[pos] != 0:
            size = packet[pos]
            if size > 63 or pos + size >= len(packet):
                return
            pos += size + 1
        if pos + 5 > len(packet):
            return
        question = packet[12:pos + 5]
        name = b"".join(packet[12:pos + 1].split(b"\x00"))
        nxdomain = mode == "nxdomain"
        header = packet[:2] + (b"\x81\x83" if nxdomain else b"\x81\x80") + b"\x00\x01" + (b"\x00\x00" if nxdomain else b"\x00\x01") + b"\x00\x00\x00\x00"
        answer = b"" if nxdomain else b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x05\x00\x04\x7f\x00\x00\x01"
        sock.sendto(header + question + answer, self.client_address)


if __name__ == "__main__":
    with socketserver.ThreadingUDPServer(("0.0.0.0", 5353), Handler) as server:
        server.serve_forever()
