"""Small dependency-free HTTP service for the Enterprise Bot take-home."""

from __future__ import annotations

import json
import os
import socket
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_DIR = "/etc/app-config"


def runtime_value(name: str, default: str) -> str:
    """Read a projected ConfigMap value when present, otherwise use the environment."""
    config_dir = Path(os.environ.get("CONFIG_DIR", DEFAULT_CONFIG_DIR))
    config_file = config_dir / name
    try:
        value = config_file.read_text(encoding="utf-8").strip()
        if value:
            return value
    except (FileNotFoundError, IsADirectoryError, PermissionError, OSError):
        pass
    return os.environ.get(name, default)


def root_payload() -> dict[str, str]:
    return {
        "app": runtime_value("APP_NAME", "enterprisebot-service"),
        "version": runtime_value("VERSION", "1.0.0"),
        "pod": socket.gethostname(),
    }


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "EnterpriseBotService/1.0"

    def _json_response(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        path = self.path.split("?", 1)[0]
        if path == "/":
            self._json_response(HTTPStatus.OK, root_payload())
        elif path == "/healthz":
            self._json_response(HTTPStatus.OK, {"status": "ok"})
        else:
            self._json_response(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def log_message(self, fmt: str, *args: object) -> None:
        # Preserve standard request logging without leaking headers or environment values.
        super().log_message(fmt, *args)


def create_server(host: str = "0.0.0.0", port: int = 8080) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), RequestHandler)


def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    server = create_server(port=port)
    print(f"service listening on 0.0.0.0:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
