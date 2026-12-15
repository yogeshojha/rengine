"""Refresh and re-index the vulnerability check library."""

from celery import shared_task

from app.database import get_sync_session
from shared.logging import get_logger
from shared.services.vuln_templates import (
    TemplateOrigin,
    custom_root,
    index_directory,
    reindex_official,
    sync_official,
)

logger = get_logger(__name__)


@shared_task(name="app.tasks.vuln_templates.sync")
def sync() -> dict:
    with get_sync_session() as session:
        official = sync_official(session)
        custom = 0
        root = custom_root()
        if root.exists():
            custom = index_directory(session, root, TemplateOrigin.CUSTOM.value)
    if official is None:
        logger.info("check library load already running", custom=custom)
        return {"skipped": "already_running", "custom": custom}
    logger.info("check library synced", official=official, custom=custom)
    return {"official": official, "custom": custom}


@shared_task(name="app.tasks.vuln_templates.reindex")
def reindex() -> dict:
    """Re-read the library on disk after its row shape changed."""
    with get_sync_session() as session:
        official = reindex_official(session)
        if official == 0:
            official = sync_official(session)
    if official is None:
        logger.info("check library load already running")
        return {"skipped": "already_running"}
    logger.info("check library reindexed", official=official)
    return {"official": official}
