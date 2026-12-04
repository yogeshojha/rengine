from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser, request_mode
from app.api.features import FeatureGate, require_features
from app.core.database import get_session
from app.services.instance_settings import InstanceSettingsService
from shared.definitions.features import SPECS, Feature
from shared.definitions.mode_features import (
    CAP_BOUNTY_PROGRAMS,
    CAP_PROGRAM_WATCHES,
    has_capability,
)

_REFUSAL = {
    CAP_BOUNTY_PROGRAMS: "Bug bounty programs require bug bounty mode.",
    CAP_PROGRAM_WATCHES: "Program watches require bug bounty mode.",
}


def _mode_refusal(capability: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN, detail=_REFUSAL[capability]
    )


async def require_capability(session: AsyncSession, cap: str) -> None:
    if not await InstanceSettingsService(session).has_capability(cap):
        raise _mode_refusal(cap)


class ModeFeatureGate(FeatureGate):
    """The mode's refusal for a feature it does not offer, then the feature gate."""

    async def __call__(
        self,
        request: Request,
        user: CurrentUser,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> None:
        mode = await request_mode(request, session)
        for feature in self.features:
            capability = SPECS[feature].capability
            if capability is not None and not has_capability(mode, capability):
                raise _mode_refusal(capability)
        await require_features(request, session, user, *self.features)


BountyHub = Annotated[None, Depends(ModeFeatureGate(Feature.BOUNTY_HUB))]
