"""The caller's features, judged once per request."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    MODE_STATE,
    CurrentUser,
    StreamUser,
    key_owner,
    request_mode,
)
from app.core.database import async_db_session, get_session
from shared.definitions.features import Feature, in_order, not_granted
from shared.models.user import User
from shared.services.features import effective


def judged(request: Request, user: User) -> User:
    """The account whose features apply: the key owner for an access key."""
    return key_owner(request) or user


async def held_features(
    request: Request, session: AsyncSession, user: User
) -> frozenset[Feature]:
    return effective(judged(request, user), await request_mode(request, session))


def refused(feature: Feature) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN, detail=not_granted(feature)
    )


def require_held(held: frozenset[Feature], *features: Feature) -> None:
    for feature in features:
        if feature not in held:
            raise refused(feature)


async def require_features(
    request: Request, session: AsyncSession, user: User, *features: Feature
) -> None:
    require_held(await held_features(request, session, user), *features)


def effective_list(held: frozenset[Feature]) -> list[str]:
    return [f.value for f in in_order(held)]


class FeatureGate:
    """A dependency that refuses a caller without every one of its features."""

    def __new__(cls, *_features: Feature, stream: bool = False):
        if stream and cls is FeatureGate:
            cls = StreamFeatureGate  # noqa: PLW0642
        return super().__new__(cls)

    def __init__(self, *features: Feature, stream: bool = False):
        if not features:
            msg = "FeatureGate needs a feature."
            raise ValueError(msg)
        self.features: tuple[Feature, ...] = tuple(Feature(f) for f in features)
        self.stream = stream

    def __repr__(self) -> str:
        return f"FeatureGate({', '.join(f.value for f in self.features)})"

    async def __call__(
        self,
        request: Request,
        user: CurrentUser,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> None:
        await require_features(request, session, user, *self.features)


class StreamFeatureGate(FeatureGate):
    async def __call__(self, request: Request, user: StreamUser) -> None:
        if not hasattr(request.state, MODE_STATE):
            async with async_db_session() as session:
                await request_mode(request, session)
        held = effective(user, getattr(request.state, MODE_STATE))
        require_held(held, *self.features)


# ---------- route gates ----------

Scanning = Annotated[None, Depends(FeatureGate(Feature.SCANS))]
ScanSetup = Annotated[None, Depends(FeatureGate(Feature.SCAN_SETUP))]
TripwireEditing = Annotated[None, Depends(FeatureGate(Feature.TRIPWIRES))]
TargetEditing = Annotated[None, Depends(FeatureGate(Feature.TARGETS))]
