#!/usr/bin/env python3
"""
BoardStudy Shared WordPress / WooCommerce / FileBird HTTP Client.

Centralizes:
- Canonical environment variable resolution (WP_USER / WP_APP_PASSWORD / WC_CK / WC_CS / WP_SITE_URL)
- Scoped IPv6 preference for boardstudy.in (without monkeypatching global socket.getaddrinfo)
- Retry with exponential backoff on transient 429 / 5xx / network errors
- Explicit urllib.parse usage & proper multipart/JSON/binary helpers
- FileBird folder assignment helper
"""

from __future__ import annotations

import base64
import http.client
import json
import os
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_SITE_URL = "https://boardstudy.in"
DEFAULT_USER_AGENT = "BoardStudyCLI/2.0"


def load_dotenv(path: Optional[str] = None) -> None:
    """Minimal .env loader (no extra dependency) that never overrides existing env vars."""
    if path is None:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        path = os.path.join(root, ".env")
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val


def get_site_url(site_url: Optional[str] = None) -> str:
    return (site_url or os.environ.get("WP_SITE_URL") or DEFAULT_SITE_URL).rstrip("/")


def get_wp_credentials(
    username: Optional[str] = None,
    app_password: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """Canonical credential resolver (with legacy alias fallbacks)."""
    user = (
        username
        or os.environ.get("WP_USER")
        or os.environ.get("WP_USERNAME")
        or os.environ.get("WORDPRESS_USER")
    )
    pwd = (
        app_password
        or os.environ.get("WP_APP_PASSWORD")
        or os.environ.get("WORDPRESS_APP_PASSWORD")
    )
    return user, pwd


def get_wc_credentials(
    consumer_key: Optional[str] = None,
    consumer_secret: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    ck = consumer_key or os.environ.get("WC_CK") or os.environ.get("WOOCOMMERCE_KEY")
    cs = consumer_secret or os.environ.get("WC_CS") or os.environ.get("WOOCOMMERCE_SECRET")
    return ck, cs


def build_basic_auth_header(user: str, secret: str) -> str:
    token = base64.b64encode(f"{user}:{secret}".encode("utf-8")).decode("ascii")
    return f"Basic {token}"


def _should_prefer_ipv6(host: Optional[str]) -> bool:
    if not host:
        return False
    h = host.lower()
    return h == "boardstudy.in" or h.endswith(".boardstudy.in")


class _ScopedIPv6HTTPSConnection(http.client.HTTPSConnection):
    """HTTPSConnection that prefers IPv6 only for boardstudy.in hosts (avoids IPv4 resets)."""

    def connect(self) -> None:
        if not _should_prefer_ipv6(self.host):
            return super().connect()

        last_err: Optional[OSError] = None
        for family in (socket.AF_INET6, socket.AF_INET):
            try:
                infos = socket.getaddrinfo(self.host, self.port, family, socket.SOCK_STREAM)
            except socket.gaierror as e:
                last_err = e
                continue
            for af, socktype, proto, _canonname, sa in infos:
                sock: Optional[socket.socket] = None
                try:
                    sock = socket.socket(af, socktype, proto)
                    if self.timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:  # type: ignore[attr-defined]
                        sock.settimeout(self.timeout)
                    sock.connect(sa)
                    self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
                    return
                except OSError as e:
                    last_err = e
                    if sock is not None:
                        sock.close()
        if last_err is not None:
            raise last_err
        return super().connect()


class _ScopedIPv6HTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(_ScopedIPv6HTTPSConnection, req, context=self._context)


def build_opener() -> urllib.request.OpenerDirector:
    ctx = ssl.create_default_context()
    return urllib.request.build_opener(_ScopedIPv6HTTPSHandler(context=ctx))


def http_json(
    url: str,
    method: str = "GET",
    params: Optional[Dict[str, Any]] = None,
    payload: Optional[Any] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: int = 20,
    retries: int = 3,
    backoff: float = 1.0,
) -> Tuple[Any, Dict[str, str]]:
    """Makes an HTTP request returning (parsed_json, response_headers) with retry/backoff."""
    if params:
        query = urllib.parse.urlencode(params, doseq=True)
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}{query}"

    req_headers = {
        "User-Agent": DEFAULT_USER_AGENT,
        "Accept": "application/json",
    }
    if headers:
        req_headers.update(headers)

    data: Optional[bytes] = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")

    opener = build_opener()
    last_exc: Optional[Exception] = None

    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method.upper())
        try:
            with opener.open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                parsed = json.loads(raw) if raw.strip() else {}
                return parsed, dict(resp.headers)
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(backoff * (2 ** attempt))
                last_exc = RuntimeError(f"HTTP {e.code} Error for {url}: {err_body}")
                continue
            raise RuntimeError(f"HTTP {e.code} Error for {url}: {err_body}") from e
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(backoff * (2 ** attempt))
                last_exc = e
                continue
            raise RuntimeError(f"Network error querying {url}: {e}") from e

    raise RuntimeError(f"Request failed after {retries} attempts for {url}: {last_exc}")


def http_upload_binary(
    url: str,
    file_bytes: bytes,
    filename: str,
    content_type: str,
    auth_header: str,
    timeout: int = 45,
    retries: int = 3,
    backoff: float = 1.0,
) -> Dict[str, Any]:
    """Uploads raw binary bytes to WordPress media endpoint with retry/backoff."""
    req_headers = {
        "Authorization": auth_header,
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Content-Type": content_type,
        "User-Agent": DEFAULT_USER_AGENT,
        "Accept": "application/json",
    }
    opener = build_opener()
    last_exc: Optional[Exception] = None

    for attempt in range(retries):
        req = urllib.request.Request(url, data=file_bytes, headers=req_headers, method="POST")
        try:
            with opener.open(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(backoff * (2 ** attempt))
                last_exc = RuntimeError(f"REST Upload failed (HTTP {e.code}): {err_body}")
                continue
            raise RuntimeError(f"REST Upload failed (HTTP {e.code}): {err_body}") from e
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(backoff * (2 ** attempt))
                last_exc = e
                continue
            raise RuntimeError(f"REST Upload network error: {e}") from e

    raise RuntimeError(f"Upload failed after {retries} attempts for {filename}: {last_exc}")


def assign_filebird_folder(
    folder_id: int,
    attachment_ids: List[int],
    site_url: Optional[str] = None,
    username: Optional[str] = None,
    app_password: Optional[str] = None,
) -> Dict[str, Any]:
    """Assigns one or more WordPress attachment IDs to a FileBird virtual folder."""
    if not attachment_ids:
        return {"skipped": True, "reason": "no_attachment_ids"}
    user, pwd = get_wp_credentials(username, app_password)
    if not (user and pwd):
        raise RuntimeError("FileBird folder assignment requires WP_USER and WP_APP_PASSWORD.")
    url = f"{get_site_url(site_url)}/wp-json/filebird/v1/set-attachment-folder"
    headers = {"Authorization": build_basic_auth_header(user, pwd)}
    data, _ = http_json(
        url,
        method="POST",
        payload={"folder": int(folder_id), "ids": [int(i) for i in attachment_ids]},
        headers=headers,
    )
    return data if isinstance(data, dict) else {"result": data}
