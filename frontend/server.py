import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


FRONTEND_ROOT = Path(__file__).resolve().parent


class FrontendRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, directory=str(FRONTEND_ROOT), **kwargs)

    def do_GET(self) -> None:  # noqa: N802
        if urlsplit(self.path).path == "/js/runtime-config.js":
            self._send_runtime_config()
            return
        super().do_GET()

    def _send_runtime_config(self) -> None:
        backend_base_url = os.environ.get("BACKEND_BASE_URL")
        if not backend_base_url:
            self.send_error(500, "BACKEND_BASE_URL is required")
            return

        config = json.dumps({"backendBaseUrl": backend_base_url.rstrip("/")})
        body = f"window.__CHAT_APP_CONFIG__ = Object.freeze({config});\n".encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/javascript; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", 3000), FrontendRequestHandler)
    print("Frontend available at http://localhost:3000")
    server.serve_forever()


if __name__ == "__main__":
    main()
