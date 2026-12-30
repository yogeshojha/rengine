from __future__ import annotations

import ipaddress
import socket
import socketserver
import threading
from types import SimpleNamespace

import pytest

from tools.httpx import egress as checks
from tools.nuclei import egress
from tools.nuclei.client import NucleiClient, NucleiOptions

pytestmark = pytest.mark.pipeline


class _Echo(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


@pytest.fixture
def origin():
    seen: list[bytes] = []

    class Handler(socketserver.BaseRequestHandler):
        def handle(self) -> None:
            data = self.request.recv(1024)
            seen.append(data)
            self.request.sendall(b"origin:" + data)

    server = _Echo(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1], seen
    server.shutdown()
    server.server_close()


def _address(host: str) -> bytes:
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        name = host.encode()
        return bytes([3, len(name)]) + name
    return bytes([1 if literal.version == 4 else 4]) + literal.packed


def _connect(proxy: egress.ScanEgress, host: str, port: int, payload: bytes = b""):
    """The reply code of one CONNECT, and what came back for the payload."""
    listener = int(proxy.url.rsplit(":", 1)[1])
    with socket.create_connection(("127.0.0.1", listener), timeout=5) as sock:
        sock.sendall(b"\x05\x01\x00")
        assert sock.recv(2) == b"\x05\x00"
        sock.sendall(b"\x05\x01\x00" + _address(host) + port.to_bytes(2, "big"))
        code = sock.recv(10)[1]
        if code or not payload:
            return code, b""
        sock.sendall(payload)
        return code, sock.recv(1024)


def _allow_loopback(monkeypatch) -> None:
    monkeypatch.setattr(checks, "_allowed", lambda _address: True)


@pytest.mark.parametrize(
    "host", ["127.0.0.1", "::1", "localhost", "169.254.169.254", "::ffff:127.0.0.1"]
)
def test_a_connection_to_an_unscannable_address_is_refused(origin, host):
    port, seen = origin
    with egress.ScanEgress() as proxy:
        code, _ = _connect(proxy, host, port, b"ping")
        assert proxy.refused == {host}
    assert code == 2
    assert seen == []


def test_an_allowed_connection_carries_bytes_both_ways(origin, monkeypatch):
    _allow_loopback(monkeypatch)
    port, seen = origin
    with egress.ScanEgress() as proxy:
        code, answer = _connect(proxy, "127.0.0.1", port, b"ping")
        assert proxy.refused == set()
    assert code == 0
    assert answer == b"origin:ping"
    assert seen == [b"ping"]


def test_a_closed_port_is_reported_unreachable(monkeypatch):
    _allow_loopback(monkeypatch)
    with socket.socket() as spare:
        spare.bind(("127.0.0.1", 0))
        port = spare.getsockname()[1]
    with egress.ScanEgress(timeout=2) as proxy:
        code, _ = _connect(proxy, "127.0.0.1", port)
    assert code == 4


def test_a_literal_is_checked_before_the_scans_proxy(origin):
    port, seen = origin
    with egress.ScanEgress() as upstream, egress.ScanEgress(upstream.url) as proxy:
        code, _ = _connect(proxy, "127.0.0.1", port, b"ping")
        assert proxy.refused == {"127.0.0.1"}
        assert upstream.refused == set()
    assert code == 2
    assert seen == []


def test_a_name_goes_to_the_scans_proxy_unresolved(origin, monkeypatch):
    port, _seen = origin
    asked: list[str] = []

    def answer(host, *_):
        asked.append(host)
        return [(None, None, None, "", ("127.0.0.1", port))]

    with egress.ScanEgress() as upstream, egress.ScanEgress(upstream.url) as proxy:
        _allow_loopback(monkeypatch)
        monkeypatch.setattr(checks, "resolve", answer)
        code, reply = _connect(proxy, "target.example", port, b"ping")
    assert code == 0
    assert reply == b"origin:ping"
    assert asked == ["target.example"]


def _client(**over) -> SimpleNamespace:
    options = NucleiOptions(templates_file="templates.txt", **over)
    return SimpleNamespace(options=options)


@pytest.mark.parametrize(
    ("over", "filtered"),
    [
        ({}, True),
        ({"proxy_url": "socks5://10.0.0.9:1080"}, True),
        ({"proxy_url": "http://10.0.0.9:8080"}, False),
        ({"extra_args": ["-p", "http://10.0.0.9:8080"]}, False),
        ({"extra_args": ["-proxy=http://10.0.0.9:8080"]}, False),
        ({"extra_args": ["-rate-limit", "5"]}, True),
    ],
)
def test_the_filter_runs_unless_an_http_proxy_carries_the_run(over, filtered):
    assert NucleiClient._filtered(_client(**over)) is filtered


def test_the_run_is_sent_to_the_filter():
    with egress.ScanEgress() as proxy:
        args = NucleiClient.args(_client(proxy_url="socks5://10.0.0.9:1080"), proxy)
        assert args[args.index("-proxy") + 1] == proxy.url
        assert args.count("-proxy") == 1
        assert "-headless-options" not in args


def test_the_headless_browser_is_sent_to_the_filter_for_loopback_too():
    with egress.ScanEgress() as proxy:
        args = NucleiClient.args(_client(headless=True), proxy)
        options = [
            args[index + 1]
            for index, flag in enumerate(args)
            if flag == "-headless-options"
        ]
        assert options == [
            f"proxy-server={proxy.url}",
            "proxy-bypass-list=<-loopback>",
        ]


def test_the_recorded_command_names_the_scans_own_proxy():
    args = NucleiClient.args(_client(proxy_url="http://10.0.0.9:8080"))
    assert args[args.index("-proxy") + 1] == "http://10.0.0.9:8080"
    assert "-proxy" not in NucleiClient.args(_client())
