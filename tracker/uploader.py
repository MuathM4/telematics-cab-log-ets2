from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, Tuple


def _load_root_env() -> Dict[str, str]:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    values: Dict[str, str] = {}
    if not env_path.is_file():
        return values
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def upload_trip(
    report: dict,
    api_base_url: str = "",
    api_key: str = "",
    timeout: float = 8.0,
) -> Tuple[bool, str]:
    file_env = _load_root_env()
    base = (
        api_base_url
        or os.environ.get("CAB_LOG_API_URL")
        or file_env.get("CAB_LOG_API_URL")
        or "http://127.0.0.1:3001"
    ).rstrip("/")
    key = api_key or os.environ.get("CAB_LOG_API_KEY") or file_env.get("CAB_LOG_API_KEY") or ""

    parsed = urllib.parse.urlparse(base)
    if parsed.scheme not in ("http", "https"):
        return False, "Invalid API URL scheme."

    url = f"{base}/api/trips"
    payload = json.dumps(report).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if key:
        headers["x-api-key"] = key

    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            trip_id = body.get("trip", {}).get("id", "")
            return True, trip_id
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        return False, f"HTTP {exc.code}: {detail}"
    except Exception as exc:
        return False, str(exc)
