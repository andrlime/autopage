from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import ClassVar
from zoneinfo import ZoneInfo


@dataclass
class Config:
    port: int
    rate_window: int  # seconds
    rate_max: int  # max requests per rate_window per IP
    tz_name: str
    schedule_window: str  # e.g. "Fri 19:00-21:00"
    message: str
    log_file: str
    api_key: str
    page_id: str
    test_mode: bool
    mock_time: str | None  # e.g. "Fri 19:30"; overrides real clock for schedule checks

    _DAY_NAMES: ClassVar[dict[str, int]] = {
        "mon": 0,
        "tue": 1,
        "wed": 2,
        "thu": 3,
        "fri": 4,
        "sat": 5,
        "sun": 6,
    }

    @staticmethod
    def _parse_env(path: Path) -> dict[str, str]:
        env: dict[str, str] = {}
        if not path.exists():
            return env
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, _, val = line.partition("=")
            env[key.strip()] = val.strip()
        return env

    @staticmethod
    def _parse_day_time(s: str) -> tuple[int, int, int]:
        """Parse "Fri 19:30" → (weekday_int, hour, minute)."""
        day_str, time_str = s.split(" ", 1)
        h, m = (int(x) for x in time_str.split(":"))
        return Config._DAY_NAMES[day_str.lower()], h, m

    @classmethod
    def load(cls, toml_path: Path, env_path: Path) -> Config:
        with open(toml_path, "rb") as f:
            raw = tomllib.load(f)

        env = cls._parse_env(env_path)

        api_key = env.get("PAGEM_API_KEY", "")
        page_id = env.get("PAGEM_PAGE_ID", "")
        test_mode = env.get("TEST_MODE", "").strip() == "1"

        if not api_key or not page_id:
            raise ValueError("PAGEM_API_KEY and PAGEM_PAGE_ID must be set in .env")

        mock_time = raw.get("mock", {}).get("time") or None

        return cls(
            port=raw["server"]["port"],
            rate_window=raw["server"]["rate_window"],
            rate_max=raw["server"]["rate_max"],
            tz_name=raw["schedule"]["timezone"],
            schedule_window=raw["schedule"]["window"],
            message=raw["pager"]["message"],
            log_file=raw["logging"]["file"],
            api_key=api_key,
            page_id=page_id,
            test_mode=test_mode,
            mock_time=mock_time,
        )

    def is_in_window(self) -> bool:
        day_str, time_range = self.schedule_window.split(" ", 1)
        start_str, end_str = time_range.split("-", 1)

        target_weekday = self._DAY_NAMES[day_str.lower()]
        start_h, start_m = (int(x) for x in start_str.split(":"))
        end_h, end_m = (int(x) for x in end_str.split(":"))

        if self.mock_time:
            now_weekday, now_h, now_m = self._parse_day_time(self.mock_time)
        else:
            now = datetime.now(ZoneInfo(self.tz_name))
            now_weekday, now_h, now_m = now.weekday(), now.hour, now.minute

        if now_weekday != target_weekday:
            return False

        start_mins = start_h * 60 + start_m
        end_mins = end_h * 60 + end_m
        now_mins = now_h * 60 + now_m
        return start_mins <= now_mins < end_mins
