"""A loopback SOCKS5 proxy that refuses nuclei's connections to unscannable addresses."""

from __future__ import annotations

import contextlib
import ipaddress
import socket
import socketserver
import threading

from shared.logging import get_logger
from tools.banner.proxy import ProxyError
from tools.httpx.egress import (
    LOOPBACK,
    NO_IMPLICIT_BYPASS,
    RefusedError,
    open_checked,
    relay,
)

logger = get_logger(__name__)

SOCKS_SCHEME = "socks5"
HEADLESS_FLAG = "-headless-options"

_VERSION = 5
_NO_AUTH = 0
_CONNECT = 1
_IPV4, _NAME, _IPV6 = 1, 3, 4
_SUCCEEDED, _NOT_ALLOWED, _UNREACHABLE, _UNSUPPORTED = 0, 2, 4, 7


def _read(sock: socket.socket, count: int) -> bytes:
    buffer = b""
    while len(buffer) < count:
        chunk = sock.recv(count - len(buffer))
        if not chunk:
            raise ValueError
        buffer += chunk
    return buffer


def _reply(code: int) -> bytes:
    return bytes([_VERSION, code, 0, _IPV4, 0, 0, 0, 0, 0, 0])


def _answer(client: socket.socket, code: int) -> None:
    with contextlib.suppress(OSError):
        client.sendall(_reply(code))


def _destination(client: socket.socket) -> tuple[str, int]:
    """The host and port of one CONNECT request, after the handshake."""
    version, methods = _read(client, 2)
    if version != _VERSION:
        raise ValueError
    _read(client, methods)
    client.sendall(bytes([_VERSION, _NO_AUTH]))
    version, command, _, kind = _read(client, 4)
    if version != _VERSION:
        raise ValueError
    if kind == _IPV4:
        host = str(ipaddress.IPv4Address(_read(client, 4)))
    elif kind == _IPV6:
        host = str(ipaddress.IPv6Address(_read(client, 16)))
    elif kind == _NAME:
        host = _read(client, _read(client, 1)[0]).decode("idna")
    else:
        raise ValueError
    port = int.from_bytes(_read(client, 2), "big")
    if command != _CONNECT:
        _answer(client, _UNSUPPORTED)
        raise ValueError
    return host, port


class _Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        egress: ScanEgress = self.server.owner
        client: socket.socket = self.request
        client.settimeout(egress.timeout)
        try:
            host, port = _destination(client)
        except (ValueError, OSError):
            return
        try:
            remote = open_checked(host, port, egress.upstream, egress.timeout)
        except RefusedError:
            egress.note_refused(host)
            _answer(client, _NOT_ALLOWED)
            return
        except (OSError, ProxyError, TimeoutError, UnicodeError):
            _answer(client, _UNREACHABLE)
            return
        with contextlib.closing(remote), contextlib.suppress(OSError):
            client.sendall(_reply(_SUCCEEDED))
            client.settimeout(None)
            remote.settimeout(None)
            relay(client, remote, both=True)


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 1024


class ScanEgress:
    """Serve nuclei's connections on loopback for the life of one run."""

    def __init__(self, upstream: str | None = None, timeout: float = 10.0) -> None:
        self.upstream = upstream or None
        self.timeout = timeout
        self.refused: set[str] = set()
        self._lock = threading.Lock()
        self._server: _Server | None = None

    @property
    def url(self) -> str:
        return f"{SOCKS_SCHEME}://{LOOPBACK}:{self._server.server_address[1]}"

    def nuclei_args(self, *, headless: bool) -> list[str]:
        """The nuclei flags that send every connection here."""
        args = ["-proxy", self.url]
        if headless:
            args += [
                HEADLESS_FLAG,
                f"proxy-server={self.url}",
                HEADLESS_FLAG,
                f"proxy-bypass-list={NO_IMPLICIT_BYPASS}",
            ]
        return args

    def __enter__(self) -> ScanEgress:
        self._server = _Server((LOOPBACK, 0), _Handler)
        self._server.owner = self
        threading.Thread(
            target=self._server.serve_forever, name="scan-egress", daemon=True
        ).start()
        return self

    def __exit__(self, *_exc) -> None:
        self._server.shutdown()
        self._server.server_close()
        if self.refused:
            logger.warning(
                "nuclei connections to unscannable addresses refused",
                hosts=len(self.refused),
            )

    def note_refused(self, host: str) -> None:
        with self._lock:
            self.refused.add(host)
