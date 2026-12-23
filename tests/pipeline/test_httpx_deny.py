from __future__ import annotations

import contextlib
import ipaddress
from types import SimpleNamespace

import pytest

from shared.utils.validation import METADATA_ADDRESSES, UNSCANNABLE_NETWORKS
from tools.httpx import client as httpx_client
from tools.httpx.client import DENY_FLAG

pytestmark = pytest.mark.pipeline

# read off `httpx -h` in the worker image on 2026-12-23, v1.12.0
MEASURED = "-deny"

_REFUSED = ["127.0.0.1", "169.254.169.254", "::1", "fe80::1", *METADATA_ADDRESSES]
_ALLOWED = ["10.0.0.5", "172.18.0.2", "192.168.1.10", "100.100.100.1", "8.8.8.8"]


class _Runner:
    def __init__(self, *_args, **_kwargs):
        self.args: list[str] = []

    @contextlib.contextmanager
    def stream_json(self, **kwargs):
        self.args = kwargs["args"]
        yield SimpleNamespace(records=iter(()), return_code=0)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(httpx_client, "CLIToolRunner", _Runner)
    return httpx_client.HttpxClient()


def _denied(args: list[str]) -> list:
    value = args[args.index(DENY_FLAG) + 1]
    return [ipaddress.ip_network(n) for n in value.split(",")]


def _covers(networks: list, address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return any(ip in n for n in networks if n.version == ip.version)


def test_the_client_emits_the_flag_httpx_defines():
    assert DENY_FLAG == MEASURED


def test_a_probe_refuses_every_unscannable_network(client):
    with client.stream_probe(["example.com"]):
        pass
    assert _denied(client._runner.args) == [
        ipaddress.ip_network(n) for n in UNSCANNABLE_NETWORKS
    ]


def test_a_capture_refuses_the_same_networks(client):
    assert _denied(client._capture_args()) == [
        ipaddress.ip_network(n) for n in UNSCANNABLE_NETWORKS
    ]


@pytest.mark.parametrize("address", _REFUSED)
def test_loopback_link_local_and_metadata_addresses_are_denied(client, address):
    assert _covers(_denied(client._capture_args()), address)


@pytest.mark.parametrize("address", _ALLOWED)
def test_private_and_public_addresses_are_dialled(client, address):
    assert not _covers(_denied(client._capture_args()), address)
