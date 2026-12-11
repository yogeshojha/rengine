"""Triage and Deletion gates, and the secret value mask, for result routes."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser
from app.api.features import FeatureGate, held_features, refused
from app.core.database import get_session
from shared.definitions.features import SECRETS_MASKED, Feature
from shared.services.asset_query.withheld import values_withheld

TRIAGE = FeatureGate(Feature.TRIAGE)
DELETION = FeatureGate(Feature.DELETE)

Triage = Annotated[None, Depends(TRIAGE)]
Deletion = Annotated[None, Depends(DELETION)]


async def secrets_masked(_user: CurrentUser) -> bool:
    """True when the caller does not hold Secret values."""
    return values_withheld()


SecretsMasked = Annotated[bool, Depends(secrets_masked)]


async def may_delete(
    request: Request,
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> bool:
    return Feature.DELETE in await held_features(request, session, user)


MayDelete = Annotated[bool, Depends(may_delete)]


def masked_refusal() -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=SECRETS_MASKED)


def deletion_refused() -> HTTPException:
    return refused(Feature.DELETE)
