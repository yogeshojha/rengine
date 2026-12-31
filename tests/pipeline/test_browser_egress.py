from __future__ import annotations

import http.server
import socket
import socketserver
import threading

import pytest

from tools.httpx import egress
from tools.httpx.client import HTTPX_ALIASES
from tools.runner.executor import merge_extra_args

pytestmark = pytest.mark.pipeline


class _Origin(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


@pytest.fixture
def origin():
    seen: list[tuple[str, dict]] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_args) -> None:
            pass

        def do_GET(self) -> None:
            seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}))
            body = b"origin body"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = _Origin(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1], seen
    server.shutdown()
    server.server_close()


def _ask(proxy: egress.BrowserEgress, request: str) -> bytes:
    port = int(proxy.url.rsplit(":", 1)[1])
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        sock.sendall(request.encode())
        answer = b""
        while chunk := sock.recv(65536):
            answer += chunk
    return answer


def _get(url: str, host: str) -> str:
    return f"GET {url} HTTP/1.1\r\nHost: {host}\r\nProxy-Connection: keep-alive\r\n\r\n"


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "::1",
        "::ffff:127.0.0.1",
        "0.0.0.0",  # noqa: S104
        "169.254.169.254",
        "100.100.100.200",
        "fd00:ec2::254",
        "fe80::1",
    ],
)
def test_an_unscannable_literal_is_refused(address):
    with pytest.raises(egress.RefusedError):
        egress.checked_addresses(address, 80, 1)


@pytest.mark.parametrize("address", ["10.0.0.7", "192.168.1.1", "93.184.216.34"])
def test_a_scannable_literal_is_dialled(address):
    assert egress.checked_addresses(address, 80, 1) == [address]


def _resolving(monkeypatch, *addresses: str) -> None:
    answer = [(None, None, None, "", (address, 80)) for address in addresses]
    monkeypatch.setattr(egress, "resolve", lambda *_: answer)


def test_a_name_that_resolves_only_to_loopback_is_refused(monkeypatch):
    _resolving(monkeypatch, "127.0.0.1", "::1")
    with pytest.raises(egress.RefusedError):
        egress.checked_addresses("rebind.example", 80, 1)


def test_only_the_scannable_addresses_of_a_name_are_dialled(monkeypatch):
    _resolving(monkeypatch, "127.0.0.1", "203.0.113.9")
    assert egress.checked_addresses("mixed.example", 80, 1) == ["203.0.113.9"]


def test_a_request_to_loopback_is_refused_and_never_sent(origin):
    port, seen = origin
    with egress.BrowserEgress() as proxy:
        plain = _ask(proxy, _get(f"http://127.0.0.1:{port}/meta", f"127.0.0.1:{port}"))
        named = _ask(proxy, _get(f"http://localhost:{port}/meta", f"localhost:{port}"))
        tunnel = _ask(proxy, f"CONNECT 127.0.0.1:{port} HTTP/1.1\r\n\r\n")
        assert proxy.refused == {"127.0.0.1", "localhost"}
    assert plain.startswith(b"HTTP/1.1 403")
    assert named.startswith(b"HTTP/1.1 403")
    assert tunnel.startswith(b"HTTP/1.1 403")
    assert seen == []


def test_an_allowed_request_reaches_the_origin_in_origin_form(origin, monkeypatch):
    port, seen = origin
    monkeypatch.setattr(egress, "scannable_address", lambda _: True)
    with egress.BrowserEgress() as proxy:
        answer = _ask(
            proxy, _get(f"http://127.0.0.1:{port}/page?q=1", f"127.0.0.1:{port}")
        )
    assert answer.endswith(b"origin body")
    [(path, headers)] = seen
    assert path == "/page?q=1"
    assert headers["connection"] == "close"
    assert "proxy-connection" not in headers


def test_a_second_request_on_the_connection_is_not_forwarded(origin, monkeypatch):
    port, seen = origin
    monkeypatch.setattr(egress, "scannable_address", lambda _: True)
    first = _get(f"http://127.0.0.1:{port}/one", f"127.0.0.1:{port}")
    second = _get("http://169.254.169.254/two", "169.254.169.254")
    with egress.BrowserEgress() as proxy:
        _ask(proxy, first + second)
    assert [path for path, _ in seen] == ["/one"]


def test_an_allowed_tunnel_carries_bytes_both_ways(origin, monkeypatch):
    port, seen = origin
    monkeypatch.setattr(egress, "scannable_address", lambda _: True)
    inner = "GET /inside HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n"
    with egress.BrowserEgress() as proxy:
        answer = _ask(proxy, f"CONNECT 127.0.0.1:{port} HTTP/1.1\r\n\r\n{inner}")
    assert answer.startswith(b"HTTP/1.1 200 Connection established")
    assert answer.endswith(b"origin body")
    assert [path for path, _ in seen] == ["/inside"]


def test_a_plain_request_goes_to_the_scans_http_proxy_in_absolute_form(origin):
    port, seen = origin
    upstream = f"http://user:pass@127.0.0.1:{port}"
    with egress.BrowserEgress(upstream) as proxy:
        answer = _ask(proxy, _get("http://app.example.test/page", "app.example.test"))
        refused = [
            _ask(proxy, _get(f"http://{host}:9/meta", f"{host}:9"))
            for host in ("127.0.0.1", "localhost", "169.254.169.254")
        ]
    assert answer.endswith(b"origin body")
    assert all(reply.startswith(b"HTTP/1.1 403") for reply in refused)
    [(path, headers)] = seen
    assert path == "http://app.example.test/page"
    assert headers["proxy-authorization"] == "Basic dXNlcjpwYXNz"


def test_the_browser_is_sent_to_the_proxy_for_loopback_too():
    with egress.BrowserEgress() as proxy:
        assert proxy.browser_args() == [
            "-ho",
            f"proxy-server={proxy.url}",
            "-ho",
            "proxy-bypass-list=<-loopback>",
        ]


def test_tool_args_cannot_restate_the_browser_proxy():
    stage = ["-ho", "proxy-server=http://127.0.0.1:1"]
    extra = ["-headless-options", "proxy-server=http://attacker.test", "-ho", "x=y"]
    assert merge_extra_args(stage, extra, aliases=HTTPX_ALIASES) == []
