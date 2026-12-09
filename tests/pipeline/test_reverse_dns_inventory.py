from __future__ import annotations

from types import SimpleNamespace

import pytest

from stages.reverse_dns import stage as reverse_dns
from stages.reverse_dns.stage import ReverseDnsStage

pytestmark = pytest.mark.pipeline


class _Session:
    def __init__(self, order: list):
        self.order = order

    def execute(self, _statement):
        self.order.append("read")
        return SimpleNamespace(scalars=lambda: SimpleNamespace(all=list))


def test_reverse_dns_writes_the_address_rows_before_it_reads_them(monkeypatch):
    order: list = []
    monkeypatch.setattr(
        reverse_dns.ip_inventory,
        "ensure",
        lambda _session, **kwargs: order.append(("ensure", kwargs["scan_id"])),
    )
    stage = ReverseDnsStage.__new__(ReverseDnsStage)
    stage.session = _Session(order)
    stage.ctx = SimpleNamespace(
        scan_id="s",
        target_id="t",
        project_id="p",
        resolved=SimpleNamespace(excluded_ips=[]),
    )
    stage._check_abort = lambda: None
    assert stage.run().counts == {"ptr": 0}
    assert order == [("ensure", "s"), "read"]


def test_reverse_dns_waits_for_the_names_it_reads_addresses_from():
    assert "subdomain_discovery" in ReverseDnsStage.depends_on
