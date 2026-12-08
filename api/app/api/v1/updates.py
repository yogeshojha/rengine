from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentSuperuser
from app.core.database import get_session
from app.services.updates import UpdateService
from shared.models.release import UpdateRead

router = APIRouter(prefix="/updates", tags=["updates"])


def get_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> UpdateService:
    return UpdateService(session)


@router.get(
    "", summary="Releases newer than the installed one", response_model=UpdateRead
)
async def read_updates(
    _current_user: CurrentSuperuser,
    service: Annotated[UpdateService, Depends(get_service)],
) -> UpdateRead:
    """The stored releases above the installed version, with the update command."""
    return await service.read()


@router.post("/check", summary="Check for new releases", response_model=UpdateRead)
async def check_updates(
    _current_user: CurrentSuperuser,
    service: Annotated[UpdateService, Depends(get_service)],
) -> UpdateRead:
    """Read the published releases from GitHub now."""
    return await service.check()
