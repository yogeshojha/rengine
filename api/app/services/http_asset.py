from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.scan_surface import ScanSurfaceService
from shared.models.http_asset import (
    HttpAsset,
    HttpAssetDetail,
    HttpAssetRead,
    HygieneVerdict,
)
from shared.models.scan import Scan
from shared.models.scan_surface import AssetSurface
from shared.services import web_hygiene
from shared.services.scan_resolve import mask_header_values, redact_message
from shared.services.secret_values import (
    by_host,
    on_hosts,
    values_for,
    withheld_leaves,
    withheld_text,
)


class HttpAssetService:
    def __init__(self, session: AsyncSession):
        self.session = session

    def _to_read(self, asset: HttpAsset) -> HttpAssetRead:
        return HttpAssetRead(
            id=asset.id,
            scan_id=asset.scan_id,
            target_id=asset.target_id,
            url=asset.url,
            final_url=asset.final_url,
            host=asset.host,
            port=asset.port,
            scheme=asset.scheme,
            method=asset.method,
            path=asset.path,
            status_code=asset.status_code,
            chain_status_codes=list(asset.chain_status_codes or []),
            title=asset.title,
            webserver=asset.webserver,
            content_type=asset.content_type,
            content_length=asset.content_length,
            location=asset.location,
            response_time=asset.response_time,
            words=asset.words,
            lines=asset.lines,
            tech=list(asset.tech or []),
            cpe=list(asset.cpe or []),
            favicon_hash=asset.favicon_hash,
            content_hash=asset.content_hash,
            header_hash=asset.header_hash,
            jarm=asset.jarm,
            supports_http2=asset.supports_http2,
            supports_pipeline=asset.supports_pipeline,
            ip=asset.ip,
            a_records=list(asset.a_records or []),
            aaaa_records=list(asset.aaaa_records or []),
            cname=asset.cname,
            asn=asset.asn,
            asn_org=asset.asn_org,
            is_cdn=asset.is_cdn,
            cdn_name=asset.cdn_name,
            cdn_type=asset.cdn_type,
            waf=asset.waf,
            tls_version=asset.tls_version,
            tls_cipher=asset.tls_cipher,
            tls_subject_cn=asset.tls_subject_cn,
            tls_sans=list(asset.tls_sans or []),
            tls_issuer=asset.tls_issuer,
            tls_issuer_org=asset.tls_issuer_org,
            tls_serial=asset.tls_serial,
            tls_fingerprint=asset.tls_fingerprint,
            tls_not_before=asset.tls_not_before,
            tls_not_after=asset.tls_not_after,
            tls_expired=asset.tls_expired,
            tls_self_signed=asset.tls_self_signed,
            screenshot_path=asset.screenshot_path,
            body_preview=asset.body_preview,
            hygiene_issues=list(asset.hygiene_issues or []),
            hygiene_checked=list(asset.hygiene_checked or []),
            ai_checked=asset.ai_checked,
            ai_service=asset.ai_service,
            ai_category=asset.ai_category,
            ai_endpoint=asset.ai_endpoint,
            ai_models=list(asset.ai_models or []),
            discovered_at=asset.discovered_at,
        )

    def _to_detail(
        self,
        asset: HttpAsset,
        surface: AssetSurface | None = None,
        sent: list[str] | None = None,
    ) -> HttpAssetDetail:
        verdicts = web_hygiene.evaluate_asset(asset).verdicts
        return HttpAssetDetail(
            surface=surface,
            **self._to_read(asset).model_dump(),
            tls_subject_dn=asset.tls_subject_dn,
            tls_issuer_cn=asset.tls_issuer_cn,
            raw_request=redact_message(
                mask_header_values(asset.raw_request, sent or [])
            ),
            raw_response_header=asset.raw_response_header,
            response_body=asset.response_body,
            response_headers=dict(asset.response_headers or {}),
            hygiene=[
                HygieneVerdict(key=str(v.key), failed=v.failed, evidence=v.evidence)
                for v in verdicts
            ],
        )

    async def get(
        self, asset_id: UUID, project_id: UUID, *, withheld: bool = False
    ) -> HttpAssetDetail | None:
        query = select(HttpAsset).where(
            HttpAsset.id == asset_id, HttpAsset.project_id == project_id
        )
        result = await self.session.execute(query)
        asset = result.scalar_one_or_none()
        if asset is None:
            return None
        surface = await ScanSurfaceService(self.session).for_asset(
            asset.scan_id, asset.id
        )
        config = await self.session.scalar(
            select(Scan.execution_config).where(Scan.id == asset.scan_id)
        )
        sent = list((config or {}).get("headers") or {})
        detail = self._to_detail(asset, surface, sent)
        if withheld:
            await self._withhold(detail, asset)
        return detail

    async def _withhold(self, detail: HttpAssetDetail, asset: HttpAsset) -> None:
        """Mask every secret value the response carries."""
        rows = await self.session.execute(
            on_hosts(lambda column: column == asset.scan_id, [asset.host])
        )
        values = values_for(by_host(rows.all()), asset.host)
        detail.raw_request = withheld_text(detail.raw_request, values)
        detail.raw_response_header = withheld_text(detail.raw_response_header, values)
        detail.response_body = withheld_text(detail.response_body, values)
        detail.body_preview = withheld_text(detail.body_preview, values)
        detail.response_headers = withheld_leaves(detail.response_headers, values)
        for verdict in detail.hygiene:
            verdict.evidence = withheld_text(verdict.evidence, values)
        detail.values_masked = True
