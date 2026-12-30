"""A loopback proxy that refuses the screenshot browser's requests to unscannable addresses."""

from __future__ import annotations

import contextlib
import ipaddress
import select
import socket
import socketserver
import threading
from urllib.parse import urlsplit

from shared.logging import get_logger
from shared.utils.net import bracketed, split_host_port
from shared.utils.validation import scannable_address
from tools.banner.proxy import (
    HTTP_SCHEMES,
    ProxyError,
    open_proxy,
    open_tunnel,
    proxy_authorization,
    resolve,
    split_proxy,
)

logger = get_logger(__name__)

LOOPBACK = "127.0.0.1"
LOCALHOST = "localhost"
# Chrome sends loopback and link-local requests direct unless this is listed
NO_IMPLICIT_BYPASS = "<-loopback>"

_MAX_HEAD = 65536
_CHUNK = 65536
_IDLE_SECONDS = 120
_HEAD_END = b"\r\n\r\n"
_HOP_HEADERS = frozenset({"proxy-connection", "proxy-authorization", "connection"})
_ESTABLISHED = b"HTTP/1.1 200 Connection established\r\n\r\n"


class RefusedError(Exception):
    """The destination is an address a scan is not aimed at."""


def _reply(status: str) -> bytes:
    return (
        f"HTTP/1.1 {status}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode()
    )


def _literal(host: str):
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return None
    return getattr(address, "ipv4_mapped", None) or address


def _local_name(host: str) -> bool:
    name = host.rstrip(".").lower()
    return name == LOCALHOST or name.endswith(f".{LOCALHOST}")


def _allowed(address: str) -> bool:
    literal = _literal(address)
    return literal is not None and scannable_address(str(literal))


def checked_addresses(host: str, port: int, timeout: float) -> list[str]:
    """The scannable addresses of a host. Refused when it has addresses and none is."""
    literal = _literal(host)
    if literal is not None:
        found = [str(literal)]
    else:
        found = list(dict.fromkeys(info[4][0] for info in resolve(host, port, timeout)))
    kept = [address for address in found if _allowed(address)]
    if found and not kept:
        raise RefusedError(host)
    return kept


def refuse_local(host: str, port: int, timeout: float) -> None:
    """Refuse an address literal or a localhost name a scan is not aimed at."""
    if _literal(host) is not None or _local_name(host):
        checked_addresses(host, port, timeout)


def open_checked(
    host: str, port: int, upstream: str | None, timeout: float
) -> socket.socket:
    """A connection to a checked address, direct or through the scan's proxy."""
    if upstream:
        refuse_local(host, port, timeout)
        return open_tunnel(upstream, bracketed(host), port, timeout)
    refused: OSError | None = None
    for address in checked_addresses(host, port, timeout):
        try:
            return socket.create_connection((address, port), timeout)
        except OSError as exc:
            refused = exc
    raise refused or OSError(host)


class _Request:
    def __init__(self, head: bytes, rest: bytes) -> None:
        lines = head.decode("latin-1").split("\r\n")
        self.method, self.target, self.version = [*lines[0].split(" ", 2), "", ""][:3]
        self.headers = [line for line in lines[1:] if line]
        self.rest = rest
        self.tunnel = self.method.upper() == "CONNECT"
        if self.tunnel:
            host, port = split_host_port(self.target)
            self.host, self.port, self.path = host, int(port or 443), ""
            return
        parts = urlsplit(self.target)
        if parts.scheme.lower() != "http" or not parts.hostname:
            raise ValueError(self.target)
        self.host, self.port = parts.hostname, parts.port or 80
        self.path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")

    def body_length(self) -> int:
        for line in self.headers:
            name, _, value = line.partition(":")
            if name.strip().lower() == "content-length" and value.strip().isdigit():
                return int(value.strip())
        return 0

    def forwarded(self, *, absolute: bool, authorization: str | None) -> bytes:
        """One request, closed after its response."""
        kept = [
            line
            for line in self.headers
            if line.partition(":")[0].strip().lower() not in _HOP_HEADERS
        ]
        if authorization:
            kept.append(f"Proxy-Authorization: {authorization}")
        kept.append("Connection: close")
        target = self.target if absolute else self.path
        return "\r\n".join(
            [f"{self.method} {target} {self.version}", *kept, "", ""]
        ).encode("latin-1")


def _read_head(sock: socket.socket) -> tuple[bytes, bytes]:
    buffer = b""
    while _HEAD_END not in buffer:
        chunk = sock.recv(_CHUNK)
        if not chunk or len(buffer) + len(chunk) > _MAX_HEAD:
            raise ValueError
        buffer += chunk
    head, _, rest = buffer.partition(_HEAD_END)
    return head, rest


def relay(client: socket.socket, remote: socket.socket, *, both: bool) -> None:
    pairs = {remote: client}
    if both:
        pairs[client] = remote
    while True:
        ready, _, _ = select.select(list(pairs), [], [], _IDLE_SECONDS)
        if not ready:
            return
        for source in ready:
            data = source.recv(_CHUNK)
            if not data:
                return
            pairs[source].sendall(data)


class _Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        proxy: BrowserEgress = self.server.owner
        client: socket.socket = self.request
        client.settimeout(proxy.timeout)
        try:
            request = _Request(*_read_head(client))
        except (ValueError, OSError):
            return
        try:
            remote = proxy.dial(request)
        except RefusedError:
            proxy.note_refused(request.host)
            self._answer(client, "403 Forbidden")
            return
        except (OSError, ProxyError, TimeoutError, UnicodeError):
            self._answer(client, "502 Bad Gateway")
            return
        with contextlib.closing(remote), contextlib.suppress(OSError):
            client.settimeout(None)
            remote.settimeout(None)
            if request.tunnel:
                client.sendall(_ESTABLISHED)
                remote.sendall(request.rest)
                relay(client, remote, both=True)
                return
            remote.sendall(proxy.rewritten(request))
            self._send_body(client, remote, request)
            relay(client, remote, both=False)

    @staticmethod
    def _answer(client: socket.socket, status: str) -> None:
        with contextlib.suppress(OSError):
            client.sendall(_reply(status))

    @staticmethod
    def _send_body(client: socket.socket, remote: socket.socket, request) -> None:
        left = request.body_length()
        first = request.rest[:left]
        remote.sendall(first)
        left -= len(first)
        while left > 0:
            data = client.recv(min(_CHUNK, left))
            if not data:
                return
            remote.sendall(data)
            left -= len(data)


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 256


class BrowserEgress:
    """Serve the browser's requests on loopback for the life of one capture."""

    def __init__(self, upstream: str | None = None, timeout: float = 20.0) -> None:
        self.upstream = upstream or None
        self.timeout = timeout
        self.refused: set[str] = set()
        self._lock = threading.Lock()
        self._server: _Server | None = None

    @property
    def url(self) -> str:
        return f"http://{LOOPBACK}:{self._server.server_address[1]}"

    def browser_args(self) -> list[str]:
        """The httpx headless options that send every browser request here."""
        return [
            "-ho",
            f"proxy-server={self.url}",
            "-ho",
            f"proxy-bypass-list={NO_IMPLICIT_BYPASS}",
        ]

    def __enter__(self) -> BrowserEgress:
        self._server = _Server((LOOPBACK, 0), _Handler)
        self._server.owner = self
        threading.Thread(
            target=self._server.serve_forever, name="browser-egress", daemon=True
        ).start()
        return self

    def __exit__(self, *_exc) -> None:
        self._server.shutdown()
        self._server.server_close()
        if self.refused:
            logger.warning(
                "browser requests to unscannable addresses refused",
                hosts=len(self.refused),
            )

    def note_refused(self, host: str) -> None:
        with self._lock:
            self.refused.add(host)

    def _through_http_proxy(self) -> bool:
        if not self.upstream:
            return False
        return (split_proxy(self.upstream).scheme or "").lower() in HTTP_SCHEMES

    def dial(self, request: _Request) -> socket.socket:
        """A socket for the request, to a checked address or through the scan's proxy."""
        if request.tunnel or not self._through_http_proxy():
            return open_checked(request.host, request.port, self.upstream, self.timeout)
        refuse_local(request.host, request.port, self.timeout)
        return open_proxy(self.upstream, self.timeout)

    def rewritten(self, request: _Request) -> bytes:
        if not self._through_http_proxy():
            return request.forwarded(absolute=False, authorization=None)
        return request.forwarded(
            absolute=True, authorization=proxy_authorization(self.upstream)
        )
