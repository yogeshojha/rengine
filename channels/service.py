"""Channel settings, pairing requests, paired chats and commands."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from types import ModuleType

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from channels import commands, pairing, settings, status, stepup
from channels.base import DriverError
from channels.identity import effective_capabilities, remote_control_refusal
from channels.models import (
    BotInfo,
    ChannelChat,
    ChannelChatRead,
    ChannelChatUpdate,
    ChannelCommandRead,
    ChannelConfig,
    ChannelSettingsUpdate,
    ChannelStatus,
    ListenerStatus,
    PairingApprove,
    PairingRequestRead,
)
from channels.render import line
from channels.telegram import driver as telegram_driver
from mcp import telemetry
from mcp.capabilities import CAPABILITY_LABELS, normalize, within_ceiling
from mcp.models import McpCallRead
from mcp.service import capability_catalog
from shared.definitions.channels import (
    CHANNEL_LABELS,
    CHANNEL_NOTIFICATIONS,
    CHANNEL_ORDER,
    CHANNEL_PROVIDERS,
    MAX_CHATS,
    MAX_DISPLAY,
    ChannelKind,
    ChatState,
)
from shared.definitions.features import Feature
from shared.logging import get_logger
from shared.models.api_key import APIKey
from shared.models.notification_channel import NotificationChannel
from shared.models.project import Project
from shared.models.user import User
from shared.services.features import holds, instance_mode
from shared.services.project_access import may_open, member_projects
from shared.utils.crypto import encrypt_secret, try_decrypt
from shared.utils.datetime import utc_now

logger = get_logger(__name__)

DRIVERS: dict[str, ModuleType] = {ChannelKind.TELEGRAM.value: telegram_driver}
PAIRED_MESSAGE = "Paired. Send /help for the command list."
REVOKED_MESSAGE = "Chat access revoked."
NOT_A_MEMBER = (
    "The account is not a member of the project. Add it under Settings, Users, "
    "Project access."
)


class ChannelConfigError(ValueError):
    """The requested change is not allowed."""


class ChannelNotFoundError(LookupError):
    """No channel of that name."""


def _granted(wanted: list[str], ceiling: dict[str, bool]) -> list[str]:
    """The requested capabilities, refused by name when above the ceiling."""
    asked = normalize(wanted)
    granted = within_ceiling(asked, ceiling)
    refused = [c for c in asked if c not in granted]
    if refused:
        names = ", ".join(CAPABILITY_LABELS[c] for c in refused)
        msg = f"{names} is off in the channel ceiling. Raise the ceiling first."
        raise ChannelConfigError(msg)
    return granted


def _config(row: NotificationChannel) -> dict:
    try:
        loaded = json.loads(try_decrypt(row.config_encrypted) or "{}")
    except (ValueError, TypeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class ChannelService:
    def __init__(self, session, channel: str):
        if channel not in CHANNEL_ORDER:
            msg = f"No channel called {channel!r}."
            raise ChannelNotFoundError(msg)
        self.session = session
        self.channel = channel
        self.label = CHANNEL_LABELS[channel]
        self.driver = DRIVERS[channel]

    # ---------- config ----------

    async def row(self) -> ChannelConfig:
        found = await self.session.get(ChannelConfig, self.channel)
        if found is not None:
            return found
        found = ChannelConfig(channel=self.channel)
        self.session.add(found)
        try:
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            found = await self.session.get(ChannelConfig, self.channel)
        return found

    async def status(self) -> ChannelStatus:
        row = await self.row()
        cfg = settings.read(row)
        secret = await self._token()
        heartbeat = await status.read(self.channel) or {}
        chats = (
            (
                await self.session.execute(
                    select(ChannelChat).where(ChannelChat.channel == self.channel)
                )
            )
            .scalars()
            .all()
        )
        return ChannelStatus(
            channel=self.channel,
            label=self.label,
            configured=secret is not None,
            enabled=cfg.enabled,
            started_at=cfg.started_at,
            secret_masked=settings.mask_secret(secret),
            bot=cfg.bot,
            listener=ListenerStatus(
                reporting=bool(heartbeat),
                running=bool(heartbeat.get("running")),
                last_error=heartbeat.get("last_error"),
            ),
            rate_limit_per_minute=cfg.rate_limit_per_minute,
            ceiling=cfg.ceiling,
            capabilities=capability_catalog(),
            chats_total=len(chats),
            chats_active=sum(1 for c in chats if c.state == ChatState.ACTIVE.value),
            shared_notifications=await self._shared_notifications(),
        )

    async def update(
        self, data: ChannelSettingsUpdate, user_id: uuid.UUID
    ) -> ChannelStatus:
        row = await self.row()
        cfg = settings.read(row)

        if data.rate_limit_per_minute is not None:
            cfg.rate_limit_per_minute = data.rate_limit_per_minute
        if data.ceiling is not None:
            cfg.ceiling = data.ceiling.as_dict()

        if data.enabled is not None and data.enabled != cfg.enabled:
            if data.enabled:
                secret = await self._token()
                if secret is None:
                    msg = f"Add a {self.label} API key before starting the listener."
                    raise ChannelConfigError(msg)
                cfg.bot = await self._verify(secret)
                cfg.started_at = utc_now()
            else:
                cfg.started_at = None
            cfg.enabled = data.enabled

        settings.write(row, cfg)
        row.updated_by = user_id
        self.session.add(row)
        await self.session.commit()

        if data.ceiling is not None:
            await self._reconcile_chats(cfg.ceiling)
        return await self.status()

    async def connect(self, token: str, user_id: uuid.UUID) -> ChannelStatus:
        token = token.strip()
        if not self.driver.valid_token(token):
            raise ChannelConfigError(self.driver.TOKEN_INVALID)
        info = await self._verify(token)
        await self._store_token(token)
        await self._adopt(info)
        row = await self.row()
        cfg = settings.read(row)
        cfg.bot = info
        cfg.enabled = True
        cfg.started_at = utc_now()
        settings.write(row, cfg)
        row.updated_by = user_id
        self.session.add(row)
        await self.session.commit()
        return await self.status()

    async def disconnect(
        self, user_id: uuid.UUID | None, *, keep_key: bool = False
    ) -> ChannelStatus:
        row = await self.row()
        cfg = settings.read(row)
        cfg.enabled = False
        cfg.started_at = None
        cfg.bot = None
        settings.write(row, cfg)
        row.updated_by = user_id
        self.session.add(row)
        await self.session.commit()
        await self._forget_chats()
        if not keep_key:
            key = await self._key_row()
            if key is not None:
                await self.session.delete(key)
                await self.session.commit()
        return await self.status()

    async def rebind(self) -> None:
        """Re-read the bot after its API key changed."""
        secret = await self._token()
        if secret is None:
            return
        row = await self.row()
        cfg = settings.read(row)
        try:
            info = await self._verify(secret)
        except ChannelConfigError:
            cfg.enabled = False
            cfg.started_at = None
            cfg.bot = None
        else:
            await self._adopt(info)
            cfg.bot = info
        settings.write(row, cfg)
        self.session.add(row)
        await self.session.commit()

    async def _adopt(self, info: BotInfo) -> None:
        current = settings.read(await self.row()).bot
        if current is not None and current.id != info.id:
            await self._forget_chats()

    async def _forget_chats(self) -> None:
        rows = (
            (
                await self.session.execute(
                    select(ChannelChat).where(ChannelChat.channel == self.channel)
                )
            )
            .scalars()
            .all()
        )
        for chat in rows:
            await stepup.clear_grace(self.channel, chat.external_id)
            await self.session.delete(chat)
        await self.session.commit()
        await pairing.clear(self.channel)

    async def _key_row(self) -> APIKey | None:
        provider = CHANNEL_PROVIDERS[self.channel]
        return (
            await self.session.execute(
                select(APIKey).where(APIKey.provider == provider)
            )
        ).scalar_one_or_none()

    async def _store_token(self, token: str) -> None:
        key = await self._key_row()
        if key is None:
            key = APIKey(provider=CHANNEL_PROVIDERS[self.channel], key_value="")
        key.key_value = encrypt_secret(token)
        key.last_test_at = None
        key.last_test_ok = None
        key.last_test_message = None
        key.is_enabled = True
        key.updated_at = utc_now()
        self.session.add(key)
        await self.session.commit()

    async def _shared_notifications(self) -> int:
        provider = CHANNEL_NOTIFICATIONS.get(self.channel)
        if provider is None:
            return 0
        rows = (
            (
                await self.session.execute(
                    select(NotificationChannel).where(
                        NotificationChannel.provider == provider
                    )
                )
            )
            .scalars()
            .all()
        )
        return sum(1 for row in rows if not _config(row).get("bot_token"))

    async def _token(self) -> str | None:
        return await settings.bot_token(self.session, self.channel)

    async def _verify(self, secret: str) -> BotInfo:
        try:
            return await self.driver.verify(secret)
        except DriverError as exc:
            msg = f"{self.label} refused the bot token: {exc.description}."
            raise ChannelConfigError(msg) from exc

    async def _reconcile_chats(self, ceiling: dict[str, bool]) -> None:
        rows = (
            (
                await self.session.execute(
                    select(ChannelChat).where(ChannelChat.channel == self.channel)
                )
            )
            .scalars()
            .all()
        )
        changed = False
        for row in rows:
            trimmed = within_ceiling(list(row.capabilities or []), ceiling)
            if trimmed != list(row.capabilities or []):
                row.capabilities = trimmed
                self.session.add(row)
                changed = True
        if changed:
            await self.session.commit()

    # ---------- pairing ----------

    async def pending(self) -> list[PairingRequestRead]:
        out = []
        for entry in await pairing.pending(self.channel):
            requested = _parse(entry.get("requested_at"))
            expires = _parse(entry.get("expires_at"))
            if requested is None or expires is None:
                continue
            out.append(
                PairingRequestRead(
                    code=entry["code"],
                    external_id=entry["external_id"],
                    display=entry.get("display") or entry["external_id"],
                    username=entry.get("username"),
                    first_name=entry.get("first_name"),
                    requested_at=requested,
                    expires_at=expires,
                )
            )
        return out

    async def approve(
        self, code: str, data: PairingApprove, admin_id: uuid.UUID
    ) -> ChannelChatRead:
        user = await self.session.get(User, data.user_id)
        if user is None or not user.is_active:
            msg = "The account does not exist or is inactive."
            raise ChannelConfigError(msg)
        project = await self._opened_by(user, data.project_id)
        if refused := await remote_control_refusal(self.session, user):
            raise ChannelConfigError(refused)

        cfg = settings.read(await self.row())
        granted = _granted(data.capabilities, cfg.ceiling)

        active = await self._count_active()
        if active >= MAX_CHATS:
            msg = f"The channel has {MAX_CHATS} paired chats. Revoke one first."
            raise ChannelConfigError(msg)

        request = await pairing.take(self.channel, code)
        if request is None:
            msg = "The pairing code expired or was used."
            raise ChannelConfigError(msg)

        row = await self._chat_by_external(request["external_id"])
        if row is None:
            row = ChannelChat(channel=self.channel, external_id=request["external_id"])
        row.display = (request.get("display") or request["external_id"])[:MAX_DISPLAY]
        row.user_id = user.id
        row.project_id = project.id
        row.capabilities = granted
        row.state = ChatState.ACTIVE.value
        row.approved_by = admin_id
        row.approved_at = utc_now()
        row.revoked_at = None
        self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)

        await self._notify(row.external_id, PAIRED_MESSAGE)
        return await self._read(row)

    async def _opened_by(self, user: User, project_id: uuid.UUID) -> Project:
        project = await self.session.get(Project, project_id)
        if project is None or not project.is_active:
            msg = "The project does not exist."
            raise ChannelConfigError(msg)
        if not may_open(await member_projects(self.session, user), project.id):
            msg = NOT_A_MEMBER
            raise ChannelConfigError(msg)
        return project

    async def block(self, code: str, admin_id: uuid.UUID) -> None:
        request = await pairing.take(self.channel, code)
        if request is None:
            msg = "The pairing code expired or was used."
            raise ChannelConfigError(msg)
        row = await self._chat_by_external(request["external_id"])
        if row is None:
            row = ChannelChat(channel=self.channel, external_id=request["external_id"])
        row.display = (request.get("display") or request["external_id"])[:MAX_DISPLAY]
        row.state = ChatState.BLOCKED.value
        row.capabilities = []
        row.approved_by = admin_id
        row.revoked_at = utc_now()
        self.session.add(row)
        await self.session.commit()

    # ---------- chats ----------

    async def chats(self) -> list[ChannelChatRead]:
        rows = (
            (
                await self.session.execute(
                    select(ChannelChat)
                    .where(ChannelChat.channel == self.channel)
                    .order_by(ChannelChat.created_at)
                )
            )
            .scalars()
            .all()
        )
        return [await self._read(row) for row in rows]

    async def update_chat(
        self, chat_id: uuid.UUID, data: ChannelChatUpdate
    ) -> ChannelChatRead:
        row = await self._chat(chat_id)
        if row.state != ChatState.ACTIVE.value:
            msg = "Only an active chat can be changed."
            raise ChannelConfigError(msg)
        if data.project_id is not None:
            user = await self.session.get(User, row.user_id) if row.user_id else None
            if user is None:
                msg = "The account does not exist or is inactive."
                raise ChannelConfigError(msg)
            await self._opened_by(user, data.project_id)
            row.project_id = data.project_id
        if data.capabilities is not None:
            cfg = settings.read(await self.row())
            row.capabilities = _granted(data.capabilities, cfg.ceiling)
        self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)
        return await self._read(row)

    async def revoke_chat(self, chat_id: uuid.UUID) -> ChannelChatRead:
        row = await self._chat(chat_id)
        if row.state == ChatState.ACTIVE.value:
            row.state = ChatState.REVOKED.value
            row.revoked_at = utc_now()
            self.session.add(row)
            await self.session.commit()
            await self.session.refresh(row)
            await stepup.clear_grace(self.channel, row.external_id)
            await self._notify(row.external_id, REVOKED_MESSAGE)
        return await self._read(row)

    async def delete_chat(self, chat_id: uuid.UUID) -> None:
        row = await self._chat(chat_id)
        await stepup.clear_grace(self.channel, row.external_id)
        await pairing.forget(self.channel, row.external_id)
        await self.session.delete(row)
        await self.session.commit()

    async def _chat(self, chat_id: uuid.UUID) -> ChannelChat:
        row = await self.session.get(ChannelChat, chat_id)
        if row is None or row.channel != self.channel:
            msg = "The chat does not exist."
            raise ChannelConfigError(msg)
        return row

    async def _chat_by_external(self, external_id: str) -> ChannelChat | None:
        statement = select(ChannelChat).where(
            ChannelChat.channel == self.channel,
            ChannelChat.external_id == external_id,
        )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def _count_active(self) -> int:
        total = await self.session.scalar(
            select(func.count())
            .select_from(ChannelChat)
            .where(
                ChannelChat.channel == self.channel,
                ChannelChat.state == ChatState.ACTIVE.value,
            )
        )
        return int(total or 0)

    async def _read(self, row: ChannelChat) -> ChannelChatRead:
        user = await self.session.get(User, row.user_id) if row.user_id else None
        project = (
            await self.session.get(Project, row.project_id) if row.project_id else None
        )
        cfg = settings.read(await self.row())
        return ChannelChatRead(
            id=row.id,
            channel=row.channel,
            external_id=row.external_id,
            display=row.display,
            user_id=row.user_id,
            username=user.username if user else None,
            totp_enabled=bool(user.totp_enabled) if user else False,
            project_id=row.project_id,
            project_name=project.name if project else None,
            capabilities=list(row.capabilities or []),
            effective_capabilities=effective_capabilities(row, user, cfg.ceiling),
            remote_control=holds(
                user, Feature.REMOTE_CONTROL, await instance_mode(self.session)
            ),
            state=row.state,
            approved_at=row.approved_at,
            revoked_at=row.revoked_at,
            last_seen_at=row.last_seen_at,
            last_command=row.last_command,
            calls=row.calls or 0,
            created_at=row.created_at,
        )

    async def _notify(self, external_id: str, text: str) -> None:
        row = await self.row()
        cfg = settings.read(row)
        secret = await self._token()
        if not cfg.enabled or secret is None:
            return
        try:
            await self.driver.notify(secret, external_id, [line(text)])
        except Exception as exc:
            logger.warning("chat not notified", error=type(exc).__name__)

    # ---------- catalog ----------

    @staticmethod
    def commands() -> list[ChannelCommandRead]:
        out = []
        for spec in commands.catalog().values():
            out.append(
                ChannelCommandRead(
                    name=spec.name,
                    tool=spec.tool,
                    group=spec.group,
                    title=spec.title,
                    capability=spec.capability,
                    touches_target=spec.touches_target,
                    steps_up=spec.steps_up,
                    usage=spec.usage,
                    features=list(spec.features),
                )
            )
        return out

    async def calls(self, limit: int = 200) -> list[McpCallRead]:
        entries = await telemetry.recent(limit, client=self.channel)
        return [McpCallRead(**entry) for entry in entries]


__all__ = [
    "ChannelConfigError",
    "ChannelNotFoundError",
    "ChannelService",
]
