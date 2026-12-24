"""Loopback-only Vision inference. No filesystem paths, URL fetching or uploads to third parties."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from lse.images import LIMIT, decode_image
from lse.safevision import SCHEMA, SafeVision
from lse.vision import Vision


def load_model(path):
    if json.loads(path.read_bytes()).get("schema") == SCHEMA:
        return SafeVision(path)
    return Vision(path)


def handler(model):
    endpoint = "/v4/analyze" if isinstance(model, SafeVision) else "/v3/analyze"

    class Local(BaseHTTPRequestHandler):
        timeout = 15

        def log_message(self, *args):
            pass

        def respond(self, status, result):
            data = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if (
                self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}"
                or "Origin" in self.headers
                or "Transfer-Encoding" in self.headers
            ):
                return self.respond(403, {"error": "local clients only"})
            if self.path != endpoint:
                return self.respond(404, {"error": "invalid route"})
            if self.headers.get_content_type() not in (
                "image/png",
                "image/jpeg",
                "image/webp",
                "application/octet-stream",
            ):
                return self.respond(415, {"error": "expected image bytes"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= LIMIT:
                    return self.respond(413, {"error": "invalid size"})
                raw = self.rfile.read(length)
                if len(raw) != length:
                    raise ValueError("truncated")
                result = model.analyze_rgb(*decode_image(raw))
            except (ValueError, OSError):
                return self.respond(400, {"error": "invalid image"})
            self.respond(200, result)

    return Local


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("model", type=Path)
    cli.add_argument("--port", type=int, default=8765)
    args = cli.parse_args()
    with HTTPServer(
        ("127.0.0.1", args.port), handler(load_model(args.model))
    ) as server:
        server.serve_forever()
