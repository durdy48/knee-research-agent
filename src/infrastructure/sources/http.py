"""Minimal HTTP GET for source adapters (stdlib only, no new dependency).

Sends a generic client name — never personal data (the queries are English Topic Queries,
never anything from the Patient Profile). Retries transient failures with a short backoff.

If this Python was built without a working ``ssl`` module (e.g. a pyenv build whose
OpenSSL was removed by a Homebrew upgrade), HTTPS falls back to the system ``curl``.
"""
from __future__ import annotations

import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Dict

try:  # noqa: SIM105
    import ssl  # noqa: F401

    HAS_SSL = True
except ImportError:  # pragma: no cover - depends on the interpreter build
    HAS_SSL = False

USER_AGENT = "kra-literature-collector/0.1"

# A fetcher takes (url, params) and returns the response body as text. Adapters accept one
# by injection so tests never touch the network.
Fetcher = Callable[[str, Dict[str, str]], str]


def _curl_get(full_url: str, timeout: float) -> str:
    curl = shutil.which("curl")
    if not curl:
        raise RuntimeError("this Python has no ssl module and curl is not available")
    proc = subprocess.run(
        [curl, "-sS", "--fail", "--max-time", str(int(timeout)), "-A", USER_AGENT, full_url],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"curl exit {proc.returncode}: {proc.stderr.strip()}")
    return proc.stdout


def http_get(url: str, params: Dict[str, str], *, timeout: float = 30.0, retries: int = 2) -> str:
    full = f"{url}?{urllib.parse.urlencode(params)}" if params else url
    last: Exception = RuntimeError("no attempt made")
    for attempt in range(retries + 1):
        try:
            if not HAS_SSL and full.startswith("https://"):
                return _curl_get(full, timeout)
            req = urllib.request.Request(full, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https hosts)
                return resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, TimeoutError, RuntimeError) as e:
            last = e
        if attempt < retries:
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed: {last}")
