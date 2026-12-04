"""Capabilities and token identity of a paired chat."""

from __future__ import annotations

from typing import TYPE_CHECKING

from channels.models import ChannelChat
from mcp.capabilities import ALWAYS_GRANTED, within_ceiling
from mcp.context import TokenIdentity
from shared.definitions.features import Feature
from shared.models.user import User
from shared.services.features import effective, instance_mode, refusal
from shared.services.project_access import ProjectSet, may_open

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


def effective_capabilities(
    chat: ChannelChat, user: User | None, ceiling: dict[str, bool]
) -> list[str]:
    granted = within_ceiling(list(chat.capabilities or []), ceiling)
    if user is None or not user.totp_enabled:
        return [c for c in granted if c in ALWAYS_GRANTED]
    return granted


def selected_project(chat: ChannelChat, access: ProjectSet):
    """The chat's project while the paired account opens it."""
    return chat.project_id if may_open(access, chat.project_id) else None


def identity_for(
    chat: ChannelChat,
    user: User,
    ceiling: dict[str, bool],
    access: ProjectSet,
    mode: str | None = None,
) -> TokenIdentity:
    return TokenIdentity(
        id=chat.id,
        name=f"{chat.channel}:{chat.display or chat.external_id}",
        project_id=selected_project(chat, access),
        capabilities=frozenset(effective_capabilities(chat, user, ceiling)),
        issued_by=user.id,
        projects=access,
        features=frozenset(f.value for f in effective(user, mode)),
    )


async def remote_control_refusal(session: AsyncSession, user: User) -> str | None:
    """Why a chat may not be paired to the account, or None."""
    mode = await instance_mode(session)
    return refusal(user, Feature.REMOTE_CONTROL, mode, user.username)
