from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy.dialects import postgresql

from shared.definitions.ports import ScanPolicy, ScanPolicyReason
from shared.enums.subdomain import SubdomainSource
from shared.enums.target import TargetType
from shared.services.scope_filter import addresses_excluded
from shared.utils.net import split_host_port
from stages.host_discovery import stage as host_discovery
from stages.host_discovery.stage import HostDiscoveryStage
from stages.http_probe.config import MAX_PORTS_PER_HOST
from stages.http_probe.stage import HttpProbeStage, _Catchall, _Targets
from stages.port_scan.stage import PortScanStage
from stages.subdomain.noise import unobserved

pytestmark = pytest.mark.pipeline

_WILDCARD_IP = "192.0.2.10"


class _Session:
    def __init__(self, rows=()):
        self.rows = list(rows)
        self.statements: list = []

    def execute(self, statement):
        self.statements.append(statement)
        return SimpleNamespace(
            all=lambda: self.rows,
            scalars=lambda: SimpleNamespace(all=lambda: self.rows),
            scalar_one=lambda: 0,
            rowcount=0,
        )


def _probe(target_type: str, rows, *, excluded_ips=(), port_map=None, seeds=()):
    stage = HttpProbeStage.__new__(HttpProbeStage)
    stage.ctx = SimpleNamespace(
        scan_id=uuid.uuid4(),
        target_type=target_type,
        target_value="example.com",
        resolved=SimpleNamespace(
            excluded_ips=list(excluded_ips), stages={}, seed_assets=list(seeds)
        ),
    )
    stage.session = _Session(rows)
    stage._port_map = lambda: dict(port_map or {})
    return stage


def _hosts(queue: list[str]) -> set[str]:
    return {split_host_port(item)[0] for item in queue}


def _name(name, sources, ips=(_WILDCARD_IP,), *, wildcard=True, active=True):
    return (name, wildcard, active, list(ips), list(sources))


def test_names_on_the_wildcard_address_are_probed_and_unobserved_ones_held():
    rows = [
        _name("example.com", [SubdomainSource.TARGET.value]),
        _name("www.example.com", [SubdomainSource.TLS_CERT.value]),
        _name("shop.example.com", [SubdomainSource.SUBFINDER.value]),
        _name("dev.example.com", [SubdomainSource.BRUTEFORCE.value]),
    ]
    plan = _probe(TargetType.DOMAIN.value, rows)._build_targets()
    assert _hosts(plan.queue) == {
        "example.com",
        "www.example.com",
        "shop.example.com",
        "dev.example.com",
    }
    assert plan.held == {"shop.example.com", "dev.example.com"}
    assert plan.held_ports


def _record(host: str, port: int, title: str, body: str) -> dict:
    return {
        "input": f"{host}:{port}",
        "url": f"https://{host}",
        "port": str(port),
        "scheme": "https",
        "status_code": 200,
        "title": title,
        "hash": {"body_sha256": body},
    }


def _answer(host: str, title: str, body: str) -> dict:
    return {
        "host": host,
        "url": f"https://{host}",
        "scheme": "https",
        "port": 443,
        "status_code": 200,
        "title": title,
        "content_hash": body,
    }


def test_a_held_name_answering_like_the_canary_is_dropped():
    stage = _probe(TargetType.DOMAIN.value, [])
    plan = _Targets(held={"shop.example.com", "old.example.com"}, held_ports={443})
    probed: list[list[str]] = []

    def probe(pairs):
        probed.append(pairs)
        canary = split_host_port(pairs[0])[0]
        return [_record(canary, 443, "Parked", "aa")]

    catchall = stage._catchall(plan, probe)
    assert [split_host_port(p)[1] for p in probed[0]] == ["443"]
    assert catchall.matches(_answer("old.example.com", "Parked", "aa"))
    assert not catchall.matches(_answer("shop.example.com", "Shop", "bb"))
    assert not catchall.matches(_answer("www.example.com", "Parked", "aa"))
    assert catchall.dropped == {"https://old.example.com"}


def test_a_held_name_is_kept_when_the_canary_does_not_answer():
    catchall = _Catchall(names={"shop.example.com"}, answers={})
    assert not catchall.matches(_answer("shop.example.com", "Parked", "aa"))


def test_no_canary_is_probed_without_held_names():
    def probe(_pairs):
        raise AssertionError

    stage = _probe(TargetType.DOMAIN.value, [])
    assert stage._catchall(_Targets(), probe).answers == {}


def test_a_name_off_the_wildcard_address_is_probed_from_any_source():
    rows = [_name("dev.example.com", [SubdomainSource.SUBFINDER.value], wildcard=False)]
    plan = _probe(TargetType.DOMAIN.value, rows)._build_targets()
    assert _hosts(plan.queue) == {"dev.example.com"}


def test_a_name_resolving_only_into_excluded_addresses_is_not_probed():
    rows = [
        _name("www.example.com", ["subfinder"], ["203.0.113.5"], wildcard=False),
        _name(
            "api.example.com",
            ["subfinder"],
            ["203.0.113.6", "198.51.100.1"],
            wildcard=False,
        ),
    ]
    plan = _probe(
        TargetType.DOMAIN.value, rows, excluded_ips=["203.0.113.0/24"]
    )._build_targets()
    assert _hosts(plan.queue) == {"api.example.com"}


def test_dead_and_excluded_addresses_are_not_probed():
    rows = [
        ("10.0.0.1", True),
        ("10.0.0.2", False),
        ("10.0.0.3", None),
        ("10.9.0.4", True),
    ]
    plan = _probe(
        TargetType.IP_RANGE.value, rows, excluded_ips=["10.9.0.0/16"]
    )._build_targets()
    assert _hosts(plan.queue) == {"10.0.0.1", "10.0.0.3"}


def test_a_url_seed_on_an_address_is_probed_for_a_domain_target():
    stage = _probe(
        TargetType.DOMAIN.value,
        [],
        excluded_ips=["198.51.100.7"],
        seeds=[
            {"kind": "url", "value": "https://203.0.113.5:8443"},
            {"kind": "url", "value": "http://203.0.113.6"},
            {"kind": "url", "value": "https://198.51.100.7"},
            {"kind": "url", "value": "https://app.example.com:8443"},
            {"kind": "address", "value": "203.0.113.9"},
        ],
    )
    assert sorted(stage._build_targets().queue) == [
        "203.0.113.5:8443",
        "203.0.113.6:80",
    ]


def test_ports_over_the_per_host_limit_are_counted():
    extra = set(range(30000, 30040))
    plan = _probe(
        TargetType.IP.value, [("10.0.0.1", True)], port_map={"10.0.0.1": extra}
    )._build_targets()
    assert len(plan.queue) == MAX_PORTS_PER_HOST
    assert plan.ports_cut == len(extra) + 2 - MAX_PORTS_PER_HOST
    assert plan.hosts_cut == 1


def test_addresses_excluded_needs_every_address_inside():
    assert addresses_excluded(["10.0.0.1"], ["10.0.0.0/8"])
    assert not addresses_excluded(["10.0.0.1", "8.8.8.8"], ["10.0.0.0/8"])
    assert not addresses_excluded([], ["10.0.0.0/8"])
    assert not addresses_excluded(["10.0.0.1"], [])


def test_only_aggregators_and_guesses_are_unobserved():
    assert unobserved([SubdomainSource.SUBFINDER.value, "permutation"])
    assert not unobserved([SubdomainSource.SUBFINDER.value, "ctfr"])
    assert not unobserved([SubdomainSource.IMPORTED.value])


def _port_scan(
    target_type: str, value: str, session=None, *, excluded_ips=()
) -> PortScanStage:
    stage = PortScanStage.__new__(PortScanStage)
    stage.ctx = SimpleNamespace(
        scan_id=uuid.uuid4(),
        target_type=target_type,
        target_value=value,
        resolved=SimpleNamespace(excluded_ips=list(excluded_ips)),
    )
    stage.session = session or _Session()
    stage.__dict__["cfg"] = SimpleNamespace(max_addresses=10)
    return stage


@pytest.mark.parametrize(
    ("target_type", "value", "named"),
    [
        (TargetType.URL.value, "https://10.0.0.5:8443/app", True),
        (TargetType.URL.value, "https://8.8.8.8/", False),
        (TargetType.URL.value, "https://intranet.example.com/", False),
        (TargetType.IP.value, "10.0.0.5", True),
        (TargetType.IP_RANGE.value, "192.168.0.0/24", True),
        (TargetType.DOMAIN.value, "example.com", False),
    ],
)
def test_a_named_private_seed(target_type, value, named):
    assert _port_scan(target_type, value)._named_private_seed() is named


def _sql(statement) -> str:
    return str(statement.compile(dialect=postgresql.dialect()))


def test_dead_addresses_stay_out_of_the_address_budget():
    session = _Session()
    stage = _port_scan(TargetType.IP_RANGE.value, "10.20.0.0/16", session)
    stage._addresses()
    stage._mark_unreachable()
    selected, marked = (_sql(s) for s in session.statements)
    assert "is_alive IS NOT false" in selected
    assert "CAST(ip_addresses.ip AS INET)" in selected
    assert "LIMIT" not in selected
    assert "is_alive IS false" in marked


def _address(ip: str):
    return SimpleNamespace(
        ip=ip, is_alive=None, cdn_type=None, scan_policy=None, scan_policy_reason=None
    )


def test_excluded_and_private_addresses_spend_no_address_budget():
    session = SimpleNamespace(add=lambda _row: None)
    stage = _port_scan(
        TargetType.IP_RANGE.value,
        "8.8.8.0/24",
        session,
        excluded_ips=["8.8.8.0/28"],
    )
    rows = [_address(f"8.8.8.{n}") for n in range(16)]
    rows += [_address("10.0.0.1")]
    rows += [_address(f"8.8.8.{n}") for n in (100, 101, 102)]
    cfg = SimpleNamespace(
        max_addresses=2,
        skip_private=True,
        cdn_policy=ScanPolicy.WEB.value,
        scan_cloud=True,
    )
    plan, over = stage._plan(rows, cfg)
    assert over == 1
    scope = ScanPolicyReason.SCOPE.value
    assert sum(d.reason == scope for d in plan.values()) == 16
    assert plan["10.0.0.1"].reason == ScanPolicyReason.PRIVATE.value
    full = [ip for ip, d in plan.items() if d.policy == ScanPolicy.FULL.value]
    assert full == ["8.8.8.100", "8.8.8.101"]


@pytest.mark.parametrize(
    "ip", ["127.0.0.1", "169.254.169.254", "::1", "100.100.100.200", "fd00:ec2::254"]
)
@pytest.mark.parametrize("skip_private", [True, False])
def test_an_unscannable_address_is_skipped_whatever_the_setting(ip, skip_private):
    stage = _port_scan(
        TargetType.URL.value,
        f"http://{f'[{ip}]' if ':' in ip else ip}/",
        SimpleNamespace(add=lambda _row: None),
    )
    cfg = SimpleNamespace(
        max_addresses=10,
        skip_private=skip_private,
        cdn_policy=ScanPolicy.WEB.value,
        scan_cloud=True,
    )
    plan, _over = stage._plan([_address(ip), _address("10.0.0.1")], cfg)
    assert plan[ip].policy == ScanPolicy.SKIP.value
    assert plan[ip].reason == ScanPolicyReason.PRIVATE.value
    assert plan["10.0.0.1"].policy == ScanPolicy.FULL.value


class _Naabu:
    def __init__(self, *, proxy_warning=None, **_kwargs):
        self.proxy_warning = proxy_warning

    def scan(self, _ips, _flags):
        return [{"ip": "203.0.113.1"}]


def _sweep(monkeypatch, proxy_warning):
    rows = [
        SimpleNamespace(ip="203.0.113.1", is_alive=None),
        SimpleNamespace(ip="203.0.113.2", is_alive=None),
    ]
    monkeypatch.setattr(
        host_discovery,
        "NaabuClient",
        lambda **kw: _Naabu(proxy_warning=proxy_warning, **kw),
    )
    stage = HostDiscoveryStage.__new__(HostDiscoveryStage)
    stage.ctx = SimpleNamespace(
        scan_id=uuid.uuid4(),
        recorder=None,
        resolved=SimpleNamespace(excluded_ips=[], tool_args=lambda _tool: []),
    )
    stage.session = SimpleNamespace(
        execute=lambda _q: SimpleNamespace(
            scalars=lambda: SimpleNamespace(all=lambda: rows)
        ),
        add=lambda _row: None,
        commit=lambda: None,
    )
    stage.__dict__["transport"] = SimpleNamespace(
        rate=10, threads=10, timeout=5, retries=1
    )
    stage._check_abort = lambda: None
    stage.emit_progress = lambda _msg: None
    stage.net_options = lambda: SimpleNamespace(proxy_url="http://proxy:8080")
    result = stage.run()
    return {row.ip: row.is_alive for row in rows}, result


def test_a_sweep_through_the_proxy_marks_silent_addresses_dead(monkeypatch):
    alive, result = _sweep(monkeypatch, None)
    assert alive == {"203.0.113.1": True, "203.0.113.2": False}
    assert not result.partial


def test_a_sweep_without_the_proxy_leaves_silent_addresses_unknown(monkeypatch):
    alive, result = _sweep(monkeypatch, "naabu takes a socks5 proxy.")
    assert alive == {"203.0.113.1": True, "203.0.113.2": None}
    assert result.partial
