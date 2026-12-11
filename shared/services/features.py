"""Every offered feature for an administrator, the granted set for a standard user."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import select

from shared.definitions.features import (
    ACCOUNT_INACTIVE,
    ACCOUNT_MISSING,
    NO_PROJECT_ACCESS,
    SELF,
    Feature,
    normalize,
    not_granted,
    offered,
    sentence,
)
from shared.models.instance_settings import InstanceSettings
from shared.models.user import User
from shared.services.project_access import may_open, member_projects_sync

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy.orm import Session


def effective(user: User | None, mode: str | None) -> frozenset[Feature]:
    if user is None or not user.is_active:
        return frozenset()
    offer = {spec.key for spec in offered(mode)}
    if user.is_superuser:
        return frozenset(offer)
    return frozenset(f for f in normalize(user.features) if f in offer)


def holds(user: User | None, feature: Feature, mode: str | None) -> bool:
    return feature in effective(user, mode)


def refusal(
    user: User | None, feature: Feature, mode: str | None, subject: str = SELF
) -> str | None:
    """Why the user may not use the feature, or None when it may."""
    if user is None:
        return sentence(ACCOUNT_MISSING, subject)
    if not user.is_active:
        return sentence(ACCOUNT_INACTIVE, subject)
    if holds(user, feature, mode):
        return None
    return not_granted(feature, subject)


def _mode():
    return select(InstanceSettings.mode).limit(1)


async def instance_mode(session: AsyncSession) -> str | None:
    return await session.scalar(_mode())


def instance_mode_sync(session: Session) -> str | None:
    return session.scalar(_mode())


async def refusal_for(
    session: AsyncSession,
    user_id: uuid.UUID | None,
    feature: Feature,
    subject: str = SELF,
) -> str | None:
    user = await session.get(User, user_id) if user_id is not None else None
    return refusal(user, feature, await instance_mode(session), subject)


def refusal_sync(
    session: Session,
    user_id: uuid.UUID | None,
    feature: Feature,
    subject: str = SELF,
) -> str | None:
    user = session.get(User, user_id) if user_id is not None else None
    return refusal(user, feature, instance_mode_sync(session), subject)


def launch_refusal_sync(
    session: Session,
    owner: uuid.UUID | None,
    project_id: uuid.UUID,
    subject: str,
    *,
    engine=None,
    context=None,
) -> str | None:
    """Why an automation may not start a scan as its owner, or None."""
    from shared.services.credential_access import (  # noqa: PLC0415
        launch_refusal,
        superuser_of_sync,
    )

    refused = refusal_sync(session, owner, Feature.SCANS, subject)
    if refused:
        return refused
    user = session.get(User, owner)
    if not may_open(member_projects_sync(session, user), project_id):
        return sentence(NO_PROJECT_ACCESS, subject)
    return launch_refusal(
        engine=engine,
        context=context,
        user_id=owner,
        superuser=superuser_of_sync(session, owner),
    )
