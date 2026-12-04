from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from shared.definitions.scan_surface import ROOT_TIERS, SurfaceClass, SurfaceState, Tier
from shared.definitions.vulnerabilities import CoverageStatus, Protocol, Scanner
from shared.services.issue_tracking.retest import (
    Check,
    Item,
    Selection,
    Surface,
    retested,
)

pytestmark = pytest.mark.pipeline

SCAN = uuid.uuid4()
HOST = "app.example.com"
ORIGIN = "origin.example.com"
DONE = CoverageStatus.COMPLETED.value
CUT = "budget"
ALL_ROOT = dict.fromkeys(ROOT_TIERS, DONE)


def _check(
    template_id: str = "x",
    *,
    protocol: str = Protocol.HTTP.value,
    tags: list | None = None,
    simple: bool | None = None,
    paths: list | None = None,
    oast: bool = False,
) -> Check:
    return Check(template_id, protocol, simple, paths, tags or [], 1, oast)


def _item(
    class_: str = SurfaceClass.ROOT.value,
    *,
    host: str = HOST,
    port: int | None = 443,
    state: str = SurfaceState.SCANNED.value,
    done: dict | None = None,
    tags: list | None = None,
    asset: uuid.UUID | None = None,
    representative: uuid.UUID | None = None,
    value: str | None = None,
) -> Item:
    return Item(
        SCAN,
        class_,
        host,
        port,
        state,
        ALL_ROOT if done is None else done,
        tags or [],
        asset,
        representative,
        value,
    )


def _surface(*items: Item, matched: set | None = None) -> Surface:
    surface = Surface(matched=matched or set())
    for item in items:
        if item.representative_id is None and item.asset_id is not None:
            surface.origins[item.asset_id] = item
        if item.host == HOST:
            surface.items.setdefault((item.class_, item.host), []).append(item)
    return surface


def _finding(
    template_id: str = "x", *, port: int | None = 443, tags=None, url: str | None = None
):
    return SimpleNamespace(
        scanner=Scanner.NUCLEI.value,
        host=HOST,
        port=port,
        template_id=template_id,
        tags=tags or [],
        url=url or f"https://{HOST}",
    )


def _selection(*checks: Check, blind_sweep: bool = True, bases=()) -> Selection:
    return Selection.of(checks, blind_sweep=blind_sweep, bases=bases)


# ---------- cluster members ----------


def _member(origin_state: str, origin_done: dict | None = None) -> tuple[Item, Item]:
    rep = uuid.uuid4()
    origin = _item(host=ORIGIN, state=origin_state, done=origin_done, asset=rep)
    member = _item(
        state=SurfaceState.COVERED.value,
        done={Tier.ONE_REQUEST.value: DONE},
        asset=uuid.uuid4(),
        representative=rep,
    )
    return origin, member


def test_a_member_is_tested_through_a_scanned_origin_that_did_not_match():
    origin, member = _member(SurfaceState.SCANNED.value)
    assert retested(_finding(), _surface(origin, member), _selection(_check()))


def test_a_member_is_not_tested_when_its_origin_matched_and_the_replay_never_ran():
    origin, member = _member(SurfaceState.SCANNED.value)
    surface = _surface(origin, member, matched={(ORIGIN, "x")})
    assert not retested(_finding(), surface, _selection(_check()))


def test_a_member_is_not_tested_behind_a_partial_origin():
    origin, member = _member(SurfaceState.PARTIAL.value)
    assert not retested(_finding(), _surface(origin, member), _selection(_check()))


def test_a_member_whose_origin_was_not_planned_is_not_tested():
    _, member = _member(SurfaceState.SCANNED.value)
    assert not retested(_finding(), _surface(member), _selection(_check()))


# ---------- item class ----------


def test_a_scanned_service_does_not_stand_in_for_a_partial_root():
    root = _item(state=SurfaceState.PARTIAL.value)
    service = _item(SurfaceClass.SERVICE.value, done={Tier.SERVICES.value: DONE})
    assert not retested(_finding(), _surface(root, service), _selection(_check()))


def test_a_tls_check_is_judged_on_the_service_item():
    tls = _check(protocol=Protocol.SSL.value)
    root = _item(state=SurfaceState.PARTIAL.value)
    service = _item(SurfaceClass.SERVICE.value, done={Tier.SERVICES.value: DONE})
    assert retested(_finding(), _surface(root, service), _selection(tls))
    assert not retested(_finding(), _surface(root), _selection(tls))
    assert not retested(_finding(port=None), _surface(service), _selection(tls))


def _request(value: str, done: str = DONE) -> Item:
    return _item(SurfaceClass.REQUEST.value, done={Tier.DAST.value: done}, value=value)


def test_a_fuzzing_finding_is_judged_on_its_own_request_item():
    selection = _selection(_check())
    finding = _finding(tags=["dast"], url=f"https://{HOST}/search?q=1")
    same = _request(f"https://{HOST}:443/search?q=other")
    assert retested(finding, _surface(_item(), same), selection)
    assert not retested(finding, _surface(_item()), selection)
    cut = _request(f"https://{HOST}/search?q=1", done=CUT)
    assert not retested(finding, _surface(_item(), cut), selection)


def test_a_fuzzing_finding_is_not_tested_through_another_request_on_its_host():
    finding = _finding(tags=["dast"], url=f"https://{HOST}/search?q=1")
    other = _request(f"https://{HOST}/login?user=a")
    assert not retested(finding, _surface(_item(), other), _selection(_check()))


# ---------- directory exposure checks ----------

BASE_URL = f"https://{HOST}/dir/"


def _exposure() -> Check:
    return _check(tags=["exposure"], paths=["{{BaseURL}}/.git/config"])


def _base(value: str = BASE_URL, done: str = DONE) -> Item:
    return _item(SurfaceClass.BASE.value, done={Tier.BASES.value: done}, value=value)


def test_a_directory_finding_is_not_tested_by_a_completed_root():
    finding = _finding(url=BASE_URL)
    selection = _selection(_exposure(), bases=[_exposure()])
    assert not retested(finding, _surface(_item()), selection)


def test_a_directory_finding_is_judged_on_its_base_item():
    finding = _finding(url=BASE_URL)
    selection = _selection(bases=[_exposure()])
    assert retested(
        finding, _surface(_item(), _base(f"https://{HOST}:443/dir/")), selection
    )
    assert not retested(finding, _surface(_item(), _base(done=CUT)), selection)
    other = _base(f"https://{HOST}/other/")
    assert not retested(finding, _surface(_item(), other), selection)


def test_a_directory_finding_needs_the_check_in_the_directory_selection():
    finding = _finding(url=BASE_URL)
    root_only = _selection(_exposure())
    assert not retested(finding, _surface(_item(), _base()), root_only)
    unscoped = _selection(bases=[_check(tags=["exposure"], paths=["{{BaseURL}}"])])
    assert not retested(finding, _surface(_item(), _base()), unscoped)


# ---------- callback checks on request and directory items ----------


def _lane_item(
    class_: str,
    value: str,
    own: str,
    oast: str,
    state: str = SurfaceState.SCANNED.value,
) -> Item:
    tier = Tier.DAST.value if class_ == SurfaceClass.REQUEST.value else Tier.BASES.value
    done = {tier: own, Tier.OAST.value: oast}
    return _item(class_, state=state, done=done, value=value)


@pytest.mark.parametrize("oast", [f"{CUT}@2026-11-01", "partial@2026-11-01", "failed"])
def test_a_callback_fuzzing_check_needs_the_out_of_band_tier(oast):
    url = f"https://{HOST}/search?q=1"
    finding = _finding(tags=["dast"], url=url)
    selection = _selection(_check(oast=True))
    cut = _lane_item(SurfaceClass.REQUEST.value, url, DONE, oast)
    assert not retested(finding, _surface(_item(), cut), selection)
    done = _lane_item(SurfaceClass.REQUEST.value, url, DONE, DONE)
    assert retested(finding, _surface(_item(), done), selection)


def test_a_request_the_plain_fuzzing_tier_left_partial_is_not_retested():
    url = f"https://{HOST}/search?q=1"
    finding = _finding(tags=["dast"], url=url)
    partial = SurfaceState.PARTIAL.value
    item = _lane_item(SurfaceClass.REQUEST.value, url, CUT, DONE, state=partial)
    surface = _surface(_item(), item)
    assert not retested(finding, surface, _selection(_check(oast=True)))
    assert not retested(finding, surface, _selection(_check()))


def test_a_request_only_callback_checks_carried_is_retested_on_the_callback_tier():
    url = f"https://{HOST}/search?q=1"
    finding = _finding(tags=["dast"], url=url)
    item = _item(SurfaceClass.REQUEST.value, done={Tier.OAST.value: DONE}, value=url)
    assert retested(finding, _surface(_item(), item), _selection(_check(oast=True)))
    assert not retested(finding, _surface(_item(), item), _selection(_check()))


@pytest.mark.parametrize("oast", [f"{CUT}@2026-11-01", "partial@2026-11-01", "failed"])
def test_a_callback_directory_check_needs_the_out_of_band_tier(oast):
    finding = _finding(url=BASE_URL)
    called = _check(tags=["exposure"], paths=["{{BaseURL}}/.git/config"], oast=True)
    selection = _selection(bases=[called])
    cut = _lane_item(SurfaceClass.BASE.value, BASE_URL, DONE, oast)
    assert not retested(finding, _surface(_item(), cut), selection)
    done = _lane_item(SurfaceClass.BASE.value, BASE_URL, DONE, DONE)
    assert retested(finding, _surface(_item(), done), selection)


def test_a_root_on_another_port_does_not_count():
    assert not retested(
        _finding(port=8443), _surface(_item(port=443)), _selection(_check())
    )


# ---------- the check's tier ----------


def test_a_blind_check_is_not_tested_when_the_deep_sweep_was_cut():
    root = _item(done={**ALL_ROOT, Tier.DEEP.value: f"{CUT}@2026-11-01"})
    assert not retested(_finding(), _surface(root), _selection(_check()))


def test_a_blind_check_is_not_tested_with_the_blind_sweep_off():
    root = _item(done={**ALL_ROOT, Tier.DEEP.value: DONE})
    selection = _selection(_check(), blind_sweep=False)
    assert not retested(_finding(), _surface(root), selection)


def test_a_check_for_detected_software_needs_only_the_matched_tier():
    wordpress = _check(tags=["cve", "wordpress"])
    root = _item(
        done={**ALL_ROOT, Tier.DEEP.value: CUT}, tags=["wordpress"], asset=uuid.uuid4()
    )
    assert retested(
        _finding(), _surface(root), _selection(wordpress, blind_sweep=False)
    )
    cut = root._replace(tiers_done={Tier.MATCHED.value: CUT})
    assert not retested(_finding(), _surface(cut), _selection(wordpress))


def test_a_universal_check_needs_the_universal_tier():
    exposure = _check(tags=["exposure"])
    root = _item(done={**ALL_ROOT, Tier.UNIVERSAL.value: CUT})
    assert not retested(_finding(), _surface(root), _selection(exposure))
    assert retested(_finding(), _surface(_item()), _selection(exposure))


def test_a_single_request_check_needs_the_one_request_tier():
    simple = _check(tags=["exposure"], simple=True, paths=["/"])
    root = _item(done={**ALL_ROOT, Tier.ONE_REQUEST.value: CUT})
    assert not retested(_finding(), _surface(root), _selection(simple))


def test_a_callback_check_needs_the_out_of_band_tier():
    callback = _check(tags=["exposure"], oast=True)
    root = _item(done={**ALL_ROOT, Tier.OAST.value: CUT})
    assert not retested(_finding(), _surface(root), _selection(callback))


def test_an_unselected_check_or_another_scanner_is_not_tested():
    surface = _surface(_item())
    assert not retested(_finding("y"), surface, _selection(_check()))
    other = _finding()
    other.scanner = Scanner.DALFOX.value
    assert not retested(other, surface, _selection(_check()))
