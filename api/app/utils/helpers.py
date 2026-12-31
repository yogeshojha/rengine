from sqlalchemy import text
from sqlmodel import select

from app.config import DEFAULT_ADMIN_PASSWORD, settings
from app.core.database import async_db_session
from app.core.security import hash_password
from app.utils.validation import MIN_PASSWORD_LENGTH
from shared.definitions.features import DEFAULT_FEATURES, stored
from shared.logging import get_logger
from shared.models.user import User
from shared.services import locks

logger = get_logger(__name__)

ADMIN_SEED_REFUSED = (
    "ADMIN_PASSWORD must be set to at least {length} characters, not the default, "
    "before the first start."
)


def check_admin_password() -> None:
    """Refuse to seed the first admin with the default or a short password."""
    password = settings.ADMIN_PASSWORD
    if settings.DEBUG:
        return
    if password == DEFAULT_ADMIN_PASSWORD or len(password) < MIN_PASSWORD_LENGTH:
        raise RuntimeError(ADMIN_SEED_REFUSED.format(length=MIN_PASSWORD_LENGTH))


async def create_initial_admin() -> None:
    async with async_db_session() as session:
        async with locks.unbounded_async(session):
            await session.execute(
                text("SELECT pg_advisory_xact_lock(:k)"), {"k": locks.ADMIN_SEED}
            )
        result = await session.execute(select(User).limit(1))
        if result.scalar_one_or_none() is not None:
            return
        check_admin_password()
        session.add(
            User(
                email=settings.ADMIN_EMAIL,
                username=settings.ADMIN_USERNAME,
                hashed_password=hash_password(settings.ADMIN_PASSWORD),
                is_superuser=True,
                features=stored(DEFAULT_FEATURES),
            )
        )
        await session.commit()
        logger.info(f"Initial admin created: {settings.ADMIN_USERNAME}")
