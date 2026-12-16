import json
import logging
import os
import re
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path


logger = logging.getLogger(__name__)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CACHE_ROOT = DATA_DIR / "cache"
DEFAULT_CACHE_TTL_HOURS = 6.0


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def normalize_symbol(symbol):
    normalized = str(symbol).strip().upper()
    if not normalized:
        raise ValueError("股票代码不能为空。")
    return re.sub(r"[^A-Z0-9._-]", "_", normalized)


def cache_path(category, symbol):
    return CACHE_ROOT / category / f"{normalize_symbol(symbol)}.json"


def read_cache(category, symbol):
    path = cache_path(category, symbol)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        logger.warning("无法读取缓存 %s：%s", path, error)
        return None
    if not isinstance(payload, dict):
        logger.warning("缓存格式无效：%s", path)
        return None
    return payload


def write_cache(category, symbol, payload):
    path = cache_path(category, symbol)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.stem}.",
            suffix=".tmp",
            delete=False,
        ) as file:
            temporary_path = Path(file.name)
            json.dump(payload, file, ensure_ascii=False, indent=2)
            file.write("\n")
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
    return path


def parse_iso_time(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.now().astimezone().tzinfo)
    return parsed


def cache_ttl_hours(category):
    specific_name = f"SENTINEL_{category.upper()}_CACHE_TTL_HOURS"
    value = os.environ.get(
        specific_name,
        os.environ.get("SENTINEL_CACHE_TTL_HOURS", DEFAULT_CACHE_TTL_HOURS),
    )
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        logger.warning("缓存 TTL 配置无效，使用默认值 6 小时：%s", value)
        return DEFAULT_CACHE_TTL_HOURS


def is_cache_fresh(payload, timestamp_field, ttl_hours=None, same_day=False):
    if not payload:
        return False
    cached_time = parse_iso_time(payload.get(timestamp_field))
    if cached_time is None:
        return False
    now = datetime.now().astimezone()
    age_seconds = (now - cached_time.astimezone(now.tzinfo)).total_seconds()
    if age_seconds < -300:
        return False
    ttl = cache_ttl_hours("cache") if ttl_hours is None else max(0, ttl_hours)
    if age_seconds > ttl * 3600:
        return False
    return not same_day or cached_time.astimezone(now.tzinfo).date() == now.date()


class SymbolThrottler:
    def __init__(self, interval_seconds):
        self.interval_seconds = max(0.0, float(interval_seconds))
        self._guard = threading.Lock()
        self._locks = {}
        self._last_requests = {}

    def acquire(self, symbol):
        key = normalize_symbol(symbol)
        with self._guard:
            lock = self._locks.setdefault(key, threading.Lock())
        with lock:
            now = time.monotonic()
            last_request = self._last_requests.get(key)
            if (
                last_request is not None
                and now - last_request < self.interval_seconds
            ):
                return False
            self._last_requests[key] = now
            return True

    def reset(self, symbol=None):
        with self._guard:
            if symbol is None:
                self._last_requests.clear()
            else:
                self._last_requests.pop(normalize_symbol(symbol), None)
