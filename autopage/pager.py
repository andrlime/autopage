from __future__ import annotations

import logging
import urllib.parse
import urllib.request


class Pager:
    _URL = "https://www.pagem.com/api/v2/page/send"
    _logger = logging.getLogger(__name__)

    def __init__(self, api_key: str, page_id: str, message: str) -> None:
        self._api_key = api_key
        self._page_id = page_id
        self._message = message

    def send(self) -> bool:
        data = urllib.parse.urlencode({"id": self._page_id, "message": self._message}).encode()
        req = urllib.request.Request(
            self._URL,
            data=data,
            headers={"authentication": self._api_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                ok = 200 <= resp.status < 300
                self._logger.info("pagem response status=%d ok=%s", resp.status, ok)
                return ok
        except Exception as exc:
            self._logger.error("pagem request failed: %s", exc)
            return False
