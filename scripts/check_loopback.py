"""Exercise the local HTTP server with a temporary port and an approved test image."""

import argparse
import json
from http.client import HTTPConnection
from http.server import HTTPServer
from pathlib import Path
from threading import Thread

from lse.safevision import SafeVision

try:
    from .local_api import handler, load_model
except ImportError:
    from local_api import handler, load_model


def check(model, image):
    net = load_model(model)
    route_path = "/v4/analyze" if isinstance(net, SafeVision) else "/v3/analyze"
    server = HTTPServer(("127.0.0.1", 0), handler(net))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        codes = {}

        def request(name, expected, body, route=route_path, **headers):
            client = HTTPConnection("127.0.0.1", server.server_port, timeout=8)
            try:
                client.request(
                    "POST",
                    route,
                    body,
                    {"Content-Type": "application/octet-stream", **headers},
                )
                r = client.getresponse()
                result = json.loads(r.read())
                assert (
                    r.status == expected and r.getheader("Cache-Control") == "no-store"
                )
                codes[name] = r.status
                return result
            finally:
                client.close()

        assert request("image", 200, image.read_bytes()) == json.loads(
            json.dumps(net.analyze(image))
        )
        request("invalid", 400, b"bad")
        request("empty", 413, b"")
        request("origin", 403, b"x", Origin="https://example.invalid")
        request("host", 403, b"x", Host="example.invalid")
        request("route", 404, b"x", route="/")
        request("content_type", 415, b"x", **{"Content-Type": "text/html"})
        return codes
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("image", type=Path)
    print(json.dumps(check(**vars(parser.parse_args())), indent=2))
