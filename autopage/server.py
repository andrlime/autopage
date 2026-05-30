from __future__ import annotations

import logging
import logging.handlers
import time
import urllib.parse
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import ClassVar
from zoneinfo import ZoneInfo

from .config import Config
from .pager import Pager


class PageHandler(BaseHTTPRequestHandler):
    cfg: ClassVar[Config]
    _rate_buckets: ClassVar[dict[str, deque[float]]] = {}
    _logger: ClassVar[logging.Logger] = logging.getLogger(__name__)

    def do_GET(self) -> None:
        if urllib.parse.urlparse(self.path).path != "/":
            self.send_response(404)
            self.end_headers()
            return

        ip = self.client_address[0]
        status, html = self._render(ip)
        self._logger.info("GET / from %s → %d", ip, status)

        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)

    def log_message(self, fmt: str, *args: object) -> None:
        self._logger.debug(fmt, *args)

    def _check_rate(self, ip: str) -> bool:
        now = time.monotonic()
        bucket = self._rate_buckets.setdefault(ip, deque())
        while bucket and now - bucket[0] > self.cfg.rate_window:
            bucket.popleft()
        if len(bucket) >= self.cfg.rate_max:
            return False
        bucket.append(now)
        return True

    def _render(self, ip: str) -> tuple[int, bytes]:
        tz = ZoneInfo(self.cfg.tz_name)
        now_str = datetime.now(tz).strftime("%a %b %d, %I:%M %p CT")

        if not self._check_rate(ip):
            return 429, self._page("hold on", "#f87171", now_str)

        if not self.cfg.test_mode and not self.cfg.is_in_window():
            return 200, self._page("not sent", "#fbbf24", now_str)

        ok = Pager(self.cfg.api_key, self.cfg.page_id, self.cfg.message).send()
        if ok:
            return 200, self._page("sent", "#4ade80", now_str)
        return 502, self._page("failed", "#f87171", now_str)

    @staticmethod
    def _page(label: str, accent: str, ts: str) -> bytes:
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{label}</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ font-family: system-ui, sans-serif; background: #111;
           display: flex; justify-content: center; align-items: center;
           min-height: 100vh; text-align: center; }}
    h1 {{ font-size: 5rem; font-weight: 800; color: {accent}; }}
    p {{ margin-top: 1.5rem; font-size: 1rem; color: #444; }}
  </style>
</head>
<body>
  <div>
    <h1>{label}</h1>
    <p>{ts}</p>
  </div>
</body>
</html>""".encode()


class Server:
    _CONFIG_PATH = Path(__file__).parent.parent / "config.toml"
    _ENV_PATH = Path(__file__).parent.parent / ".env"

    def __init__(self) -> None:
        self._cfg = Config.load(self._CONFIG_PATH, self._ENV_PATH)

    def run(self) -> None:
        self._setup_logging(self._cfg.log_file)
        logger = logging.getLogger(__name__)
        logger.info("starting autopage on port %d (test_mode=%s)", self._cfg.port, self._cfg.test_mode)

        PageHandler.cfg = self._cfg
        httpd = HTTPServer(("", self._cfg.port), PageHandler)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            logger.info("shutting down")

    @staticmethod
    def _setup_logging(log_file: str) -> None:
        root = logging.getLogger()
        root.setLevel(logging.INFO)
        handler = logging.handlers.RotatingFileHandler(log_file, maxBytes=10_000_000, backupCount=3)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
        root.addHandler(logging.StreamHandler())


def main() -> None:
    Server().run()


if __name__ == "__main__":
    main()
